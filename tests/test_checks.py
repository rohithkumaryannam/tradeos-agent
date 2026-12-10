"""Strategy checks: health judged against the strategy's own backtest, and
live trades paired with a replay of the same days."""
import importlib
import threading
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from core import audit, backtest_lab, checks
from core.checks import Checks, assess, drawdowns, losing_streak, pair_trades
from core.settings import RiskConfig

RISK = {k: getattr(RiskConfig(), k) for k in ("stop_loss_pct", "take_profit_pct", "min_reward_risk",
                                              "max_stop_distance_pct", "max_leverage")}
COIN_FLIP = [(1.0, True), (-1.0, False)] * 20   # a backtest that wins half its trades, ±1R
NOW = datetime(2026, 12, 20, tzinfo=timezone.utc).timestamp()


def test_streak_and_drawdown():
    assert losing_streak([True, False, False]) == 2
    assert losing_streak([False, True]) == 0
    assert drawdowns([1, -1, -1, 2, -0.5]) == (0.5, 2.0)


def test_a_normal_run_is_left_alone():
    health = assess(COIN_FLIP, [(-1.0, False), (1.0, True)] * 5)
    assert health["status"] == "ok" and health["normal"]["streak"] >= 3


def test_a_losing_streak_its_backtest_almost_never_shows_is_flagged():
    health = assess(COIN_FLIP, [(-1.0, False)] * 12)
    assert health["status"] == "broken" and health["reason"].startswith("12 losses in a row")
    assert health["p_streak"] < checks.PAUSE_P


def test_a_strategy_with_too_few_backtest_trades_is_not_judged():
    assert assess(COIN_FLIP[:10], [(-1.0, False)] * 12)["status"] == "learning"


class FakeAgent:
    def __init__(self):
        self.trades, self.recent = [], []
        self.lock = threading.RLock()
        self.execution_enabled = True
        self.enabled, self.name, self.resolution = True, "trend_combo_4h", "4h"
        self.markets = {"BTCUSD": SimpleNamespace(open_trade=None)}
        self.risk = SimpleNamespace(equity=500.0)
        self.s = SimpleNamespace(journal_start="")

    def slots(self):
        return [{"tag": "trend_btc", "name": self.name, "symbols": ["BTCUSD"], "params": {},
                 "effective_params": {}, "enabled": self.enabled, "risk_pct": 1.0,
                 "resolution": self.resolution}]

    def risk_settings(self):
        return dict(RISK)

    def _feed(self, event, detail):
        self.recent.insert(0, {"event": event, "detail": detail})


def trade(day, win=False):
    return {"strategy": "trend_btc", "entry_ts": f"2026-12-{day:02d}T00:00:42+00:00",
            "exit_ts": f"2026-12-{day:02d}T08:00:00+00:00", "side": "long", "entry": 100.0,
            "exit": 101.0 if win else 99.0, "r": 1.0 if win else -1.0, "win": win}


def make(agent):
    replays, paused = [], []

    def replay(params):
        replays.append(params)
        if params["source"] is None:  # the year-long health baseline
            return {"trades": [{"r": r, "win": w, "reason": "SL"} for r, w in COIN_FLIP]}
        return {"trades": []}

    def pause(tag, reason):
        paused.append((tag, reason))
        agent.enabled = False

    return Checks(agent, pause, replay=replay), replays, paused


def test_a_broken_strategy_is_switched_off_once_and_restarts_when_switched_back_on():
    agent = FakeAgent()
    c, replays, paused = make(agent)
    c.tick(now=NOW)
    assert replays[0]["days"] == 365 and replays[0]["source"] is None    # baseline: real prices
    assert replays[1]["source"] == "testnet"                               # first weekly comparison
    assert c.summary()["slots"][0]["health"]["status"] == "ok"

    agent.trades += [trade(d) for d in range(1, 13)]
    c.tick(now=NOW + 60)
    assert [tag for tag, _ in paused] == ["trend_btc"]
    assert paused[0][1].startswith("12 losses in a row")
    c.tick(now=NOW + 120)
    assert len(paused) == 1 and len(replays) == 2

    agent.enabled = True  # the user switches it back on
    c.tick(now=NOW + 180)
    slot = c.summary()["slots"][0]
    assert slot["paused"] is None and slot["health"]["trades"] == 0
    assert any("back on" in f["detail"] for f in agent.recent)
    assert Checks(agent, None, replay=None).summary()["slots"][0]["since"] == slot["since"]  # saved


def test_a_standby_server_never_switches_anything_off():
    agent = FakeAgent()
    agent.execution_enabled = False
    c, _, paused = make(agent)
    agent.trades += [trade(d) for d in range(1, 13)]
    c.tick(now=NOW)
    health = c.summary()["slots"][0]["health"]
    assert health["status"] == "broken" and not paused and "standby" in health["note"]


def test_new_settings_start_a_new_record_and_a_new_baseline():
    agent = FakeAgent()
    agent.s.journal_start = "2026-12-05T00:00:00+00:00"
    c, replays, _ = make(agent)
    agent.trades += [trade(d, win=d % 2 == 0) for d in range(1, 13)]
    c.tick(now=NOW)
    assert c.summary()["slots"][0]["health"]["trades"] == 8   # only since the journal start

    agent.name, agent.resolution = "donchian_breakout", "15m"
    c.tick(now=NOW + 60)
    slot = c.summary()["slots"][0]
    assert slot["since"] == checks._iso(NOW + 60) and slot["health"]["trades"] == 0
    assert replays[-1]["strategy"] == "donchian_breakout" and replays[-1]["days"] == 365


def test_live_trades_are_paired_with_the_replay():
    replay = [
        {"entry_ts": "2026-12-02T00:00:00+00:00", "exit_ts": "2026-12-03T16:00:00+00:00", "side": "short",
         "entry": 73.00, "exit": 69.70, "r": 0.80, "reason": "SL"},
        {"entry_ts": "2026-12-05T08:00:00+00:00", "exit_ts": "2026-12-06T00:00:00+00:00", "side": "long",
         "entry": 100.0, "exit": 98.0, "r": -1.0, "reason": "SL"},
        {"entry_ts": "2026-12-09T04:00:00+00:00", "exit_ts": "2026-12-10T00:00:00+00:00", "side": "short",
         "entry": 50.0, "exit": 49.0, "r": 0.5, "reason": "backtest"},   # still open when the data ended
    ]
    live = [
        {"entry_ts": "2026-12-02T00:00:42+00:00", "exit_ts": "2026-12-03T16:02:28+00:00", "side": "short",
         "entry": 72.927, "exit": 69.63, "r": 0.78, "reason": "SL"},
        {"entry_ts": "2026-12-07T12:00:30+00:00", "exit_ts": "2026-12-07T20:00:00+00:00", "side": "long",
         "entry": 101.0, "exit": 102.0, "r": 0.5, "reason": "SL"},
        {"entry_ts": "2026-12-09T04:00:40+00:00", "exit_ts": None, "side": "short", "entry": 50.05},
    ]
    out = pair_trades(live, replay, 4 * 3600)
    assert [row["status"] for row in out["rows"]] == ["matched", "missed", "extra", "matched"]
    short = out["rows"][0]
    assert short["entry_bps"] == pytest.approx(10.0)    # sold 0.10% lower than the replay: worse
    assert short["exit_bps"] == pytest.approx(-10.0)    # bought back 0.10% lower: better
    assert short["r_gap"] == pytest.approx(-0.02)
    assert out["rows"][3]["backtest"]["reason"] == "open" and out["rows"][3]["exit_bps"] is None
    s = out["summary"]
    assert (s["live"], s["backtest"], s["matched"], s["missed"], s["extra"]) == (3, 3, 2, 1, 1)
    assert "did not take 1 trade the backtest took" in out["verdict"]
    assert out["verdict"].endswith("On average, exits filled 0.10% better than the backtest.")


def test_replays_can_use_the_testnet_prices_the_demo_bot_saw(monkeypatch, tmp_path):
    from core.delta_client import BASE_URL, DeltaClient
    seen = []

    def candles(self, symbol, resolution, start, end):
        seen.append(self.base_url)
        return [{"time": t, "open": 1, "high": 1, "low": 1, "close": 1, "volume": 1}
                for t in range(start + (-start) % 14400, end, 14400)]

    monkeypatch.setattr(DeltaClient, "get_candles", candles)
    monkeypatch.setattr(backtest_lab, "CACHE", tmp_path)
    series, _, _ = backtest_lab._load_candles("BTCUSD", "4h", 20, 60, lambda msg: None, "testnet")
    assert len(series) >= 110 and set(seen) == {BASE_URL}
    assert (tmp_path / "BTCUSD-4h-testnet.json").exists()


def test_api_and_the_switch_off_is_saved_and_audited(monkeypatch):
    server = importlib.import_module("server")
    monkeypatch.setattr(server, "AUTH_TOKEN", "")
    client = TestClient(server.app)
    assert "trend_combo_btc" in {s["tag"] for s in client.get("/api/checks").json()["slots"]}
    assert client.post("/api/checks/compare", json={"days": 30}).json() == {"queued": True, "days": 30}
    assert client.post("/api/checks/compare", json={"days": 3}).status_code == 400
    assert client.get("/checks").status_code == 200

    server._health_pause("trend_combo_sol", "12 losses in a row after 12 trades.")
    try:
        assert next(s for s in server.agent.slots() if s["tag"] == "trend_combo_sol")["enabled"] is False
        assert audit.recent(5)[0]["actor"] == "health check"
        assert "health check switched trend_combo_sol off" in server.agent.recent[0]["detail"]
    finally:
        server.agent.update_sub("trend_combo_sol", enabled=True)  # the server module is shared
