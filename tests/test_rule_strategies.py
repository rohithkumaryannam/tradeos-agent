"""The researched rule strategies (strategies/_rules.py and its users) and the
Paper Lab presets built from them (data/paper_presets.json)."""
import importlib
import json
import math
import random

import pytest

from core import backtest_lab, paper_lab
from core.agent import Agent, strategy_meta
from core.backtest import simulate
from core.delta_client import DeltaError
from core.paper_lab import PaperLab
from core.settings import RiskConfig, Settings
from strategies.base import Action

RULES = ("turtle_breakout", "ma_cross", "abs_momentum", "bollinger_breakout", "keltner_breakout",
         "chandelier_breakout", "crash_rebound", "cci_trend", "trix_trend", "heikin_ashi_trend",
         "elder_impulse", "aroon_trend", "hull_trend")
STEP = {"1h": 3600, "4h": 14400, "1d": 86400}
LIVE_RISK = {"max_stop_distance_pct": 50.0, "max_leverage": 1000, "max_daily_loss_pct": 99.0,
             "max_consecutive_losses": 100000}


def load(name, **params):
    return importlib.import_module(f"strategies.{name}").Strategy(**params)


def bars(closes, step=86400, start=86400 * 20000, spread=0.0):
    """Candles that open at the previous close; `spread` widens high/low by that fraction."""
    out = []
    for i, c in enumerate(closes):
        o = closes[i - 1] if i else c
        out.append({"time": start + step * i, "open": o, "high": max(o, c) * (1 + spread),
                    "low": min(o, c) * (1 - spread), "close": c, "volume": 100 + i % 7})
    return out


def walk(n, seed):
    """Trending and ranging stretches, so every rule gets to trade."""
    rnd, price, out = random.Random(seed), 100.0, []
    for i in range(n):
        drift = (0.004, -0.004, 0.0)[(i // 150) % 3]
        price *= math.exp(drift + rnd.gauss(0, 0.02))
        out.append(price)
    return out


# ── shared plumbing ──
@pytest.mark.parametrize("name", RULES)
def test_defaults_meta_and_bad_params(name):
    meta = strategy_meta(name)
    assert meta["description"] and meta["resolution"] in meta["resolutions"]
    assert set(meta["defaults"]) >= {"shorts", "stop_atr", "trail_atr", "atr_period"}
    assert load(name).required_candles >= 3
    with pytest.raises(ValueError):
        load(name, nonsense=1)
    with pytest.raises(ValueError):
        load(name, stop_atr=-1.0)
    # the engine's own plumbing params pass straight through
    assert load(name, _symbol="BTCUSD").params["_symbol"] == "BTCUSD"


@pytest.mark.parametrize("name", RULES)
def test_runs_through_the_engine_with_a_stop_on_every_trade(name, tmp_path):
    shorts = "shorts" in strategy_meta(name)["defaults"]
    params = backtest_lab.validate({"symbol": "BTCUSD", "strategy": name, "params": {"shorts": shorts}},
                                   risk=LIVE_RISK, default_risk_pct=1.0)
    resolution = params["resolution"]
    agent = Agent(Settings(mode="PAPER", symbols=["BTCUSD"], resolution=resolution, lookback=300,
                           strategy_name=name, strategy_params=params["params"],
                           risk=backtest_lab.risk_config(params), ai_narrate=False,
                           trade_log=str(tmp_path / "t.csv")),
                  client=backtest_lab._ReplayClient(0.001))
    candles = bars(walk(1200, hash(name) % 1000), STEP[resolution], spread=0.004)
    report = simulate(agent, candles, warmup=299, fee_bps=5, slippage_bps=2, bracket_owns_exit=True)
    assert agent.trades, f"{name} never traded"
    assert report["rejected_entries"] == 0
    assert all(t["sl"] is not None and t["tp"] is None for t in agent.trades)
    assert {t["side"] for t in agent.trades} <= ({"long", "short"} if shorts else {"long"})


def test_trailing_stop_never_loosens_and_trails_the_high():
    s = load("chandelier_breakout")
    candles = bars([100.0] * 60 + [100 + 2 * k for k in range(1, 21)] + [130.0] * 5, spread=0.01)
    pos = {"side": "long", "entry": 100.0, "risk_per_unit": 6.0, "signal_time": candles[59]["time"]}
    stops = [s.trailing_stop(candles[:k], pos) for k in range(61, len(candles) + 1)]
    assert stops[0] >= 94.0
    assert all(b >= a for a, b in zip(stops, stops[1:]))
    assert stops[-1] > 120  # 3 x ATR under the 140 high


# ── individual rules ──
def test_turtle_breaks_the_prior_high_and_trails_the_exit_channel():
    closes = [100.0] * 50 + [101.0, 99.0] * 5 + [110.0]
    candles = bars(closes, spread=0.01)
    sig = load("turtle_breakout").generate(candles, None)
    assert sig.action == Action.ENTER_LONG and sig.take_profit is None
    assert sig.stop_loss == pytest.approx(110 - sig.trail["risk_per_unit"])
    assert sig.valid_until == candles[-1]["time"] + 86400 + 15 * 60
    assert load("turtle_breakout").generate(candles, "long").action == Action.HOLD
    # the stop follows the lowest low of the last 10 candles once that is higher
    later = bars(closes + [115.0, 120.0, 125.0, 130.0, 135.0, 140.0, 145.0, 150.0, 155.0, 160.0, 165.0], spread=0.01)
    pos = {"side": "long", "entry": 110.0, "risk_per_unit": sig.trail["risk_per_unit"], "signal_time": candles[-1]["time"]}
    assert load("turtle_breakout").trailing_stop(later, pos) == pytest.approx(min(c["low"] for c in later[-10:]))
    # a breakdown is a short only when shorts are on
    down = bars([100.0] * 50 + [101.0, 99.0] * 5 + [90.0], spread=0.01)
    assert load("turtle_breakout").generate(down, None).action == Action.HOLD
    assert load("turtle_breakout", shorts=True).generate(down, None).action == Action.ENTER_SHORT


def test_ma_cross_holds_while_the_fast_average_leads():
    up = bars([100.0] * 120 + [100 + k for k in range(1, 30)])
    s = load("ma_cross")
    assert s.generate(up, None).action == Action.ENTER_LONG
    assert s.generate(up, "long").action == Action.HOLD
    down = bars([100.0] * 120 + [100 + k for k in range(1, 30)] + [130 - 3 * k for k in range(1, 30)])
    assert s.generate(down, "long").action == Action.EXIT and s.generate(down, "long").exit_with_bracket
    # fast = 1 is the price itself
    assert load("ma_cross", fast=1, slow=50).generate(bars([100.0] * 60 + [99.0]), None).action == Action.HOLD
    with pytest.raises(ValueError):
        load("ma_cross", fast=100, slow=50)


def test_crash_rebound_buys_the_drop_and_sells_after_the_hold():
    closes = [100.0] * 40 + [96.0, 92.0, 89.0]  # -11% over 5 candles
    s = load("crash_rebound")
    assert s.generate(bars(closes), None).action == Action.ENTER_LONG
    assert load("crash_rebound", shorts=True).generate(bars(closes), None).action == Action.ENTER_LONG
    held = closes + [90.0, 91.0, 92.0, 93.0]
    assert s.generate(bars(held), "long").action == Action.HOLD   # 4 candles since the signal
    assert s.generate(bars(held + [94.0, 95.0]), "long").action == Action.EXIT


# ── presets ──
PRESETS_DOC = json.loads(paper_lab.PRESETS.read_text())
PRESETS = PRESETS_DOC["presets"]


# each tier's bar: (profit factor, profit factor with doubled costs)
TIER_BARS = {"pf3": (3, 2), "pf2": (2, 1.5)}


def test_presets_are_valid_and_meet_the_published_bar():
    assert len(PRESETS) >= 10 and PRESETS_DOC["tested"] > len(PRESETS)
    assert len(PRESETS) <= paper_lab.MAX_TESTS, "the lab must have room for every preset"
    assert len({p["key"] for p in PRESETS}) == len(PRESETS)
    tiers = PRESETS_DOC["tiers"]
    assert [t["id"] for t in tiers] == list(TIER_BARS)
    # the first tier keeps the original bar; each tier's pace counts the tiers above it
    assert sum(p["tier"] == "pf3" for p in PRESETS) >= 30
    for k, t in enumerate(tiers):
        f = t["frequency"]
        assert f["setups"] == sum(p["tier"] in TIER_BARS and list(TIER_BARS).index(p["tier"]) <= k for p in PRESETS)
        assert f["from"] < f["to"] and f["trades"] > 0 and 0 < f["days_with_a_new_trade_pct"] <= 100
    assert tiers[1]["frequency"]["trades_per_day"] > tiers[0]["frequency"]["trades_per_day"]
    for p in PRESETS:
        bt, (bar, double_cost_bar) = p["backtest"], TIER_BARS[p["tier"]]
        assert bt["profit_factor"] >= bar and bt["trades"] >= 10, p["key"]
        assert bt["first_half_return_pct"] > 0 and bt["second_half_return_pct"] > 0, p["key"]
        assert bt["profit_factor_double_costs"] >= double_cost_bar, p["key"]
        assert p["source"] and len(p["label"]) <= 60
        params = backtest_lab.validate({**{k: p[k] for k in ("symbol", "strategy", "params", "resolution")},
                                        "label": p["label"]}, risk=LIVE_RISK, default_risk_pct=1.0)
        assert params["resolution"] == p["resolution"] and not params["full_balance"]


class Feed:
    def get_product(self, symbol):
        return {"contract_value": 0.001}

    def get_candles(self, *args):
        return []


def preset_requests(presets=PRESETS):
    return [backtest_lab.validate({**{k: p[k] for k in ("symbol", "strategy", "params", "resolution")},
                                   "label": p["label"]}, risk=LIVE_RISK, default_risk_pct=1.0)
            for p in presets]


def test_adding_presets_skips_running_ones_and_respects_the_limit(monkeypatch):
    lab = PaperLab(client=Feed())
    first = lab.add_presets(preset_requests(PRESETS[:3]))
    assert len(first["added"]) == 3 and first["already_running"] == 0
    assert [p["running"] for p in lab.presets()[:3]] == [True] * 3
    # a test made by hand with every default spelled out counts as the same setup
    p = PRESETS[3]
    full = {**strategy_meta(p["strategy"])["defaults"], **p["params"]}
    lab.create(backtest_lab.validate({"symbol": p["symbol"], "strategy": p["strategy"], "params": full,
                                      "resolution": p["resolution"]}, risk=LIVE_RISK, default_risk_pct=1.0))
    monkeypatch.setattr(paper_lab, "MAX_TESTS", 6)
    again = lab.add_presets(preset_requests())
    assert again["already_running"] == 4
    assert len(again["added"]) == 2 and again["no_room"] == len(PRESETS) - 6
    assert len(lab.tests) == 6


class FlakyFeed(Feed):
    """XRP's market data is down."""

    def __init__(self):
        self.asked = []

    def get_product(self, symbol):
        self.asked.append(symbol)
        if symbol == "XRPUSD":
            raise DeltaError("503 Service Temporarily Unavailable")
        return super().get_product(symbol)


def test_a_coin_whose_market_data_is_down_is_asked_once():
    feed = FlakyFeed()
    xrp = [p for p in PRESETS if p["symbol"] == "XRPUSD"][:3]
    other = next(p for p in PRESETS if p["symbol"] != "XRPUSD")
    result = PaperLab(client=feed).add_presets(preset_requests(xrp + [other]))
    assert [t["symbol"] for t in result["added"]] == [other["symbol"]]
    assert len(result["failed"]) == 3 and all("not answering" in f["error"] for f in result["failed"])
    assert feed.asked.count("XRPUSD") == 1


def test_presets_api(monkeypatch):
    from fastapi.testclient import TestClient
    server = importlib.import_module("server")
    monkeypatch.setattr(server, "AUTH_TOKEN", "")
    monkeypatch.setattr(server, "lab", PaperLab(client=Feed()))
    client = TestClient(server.app)
    listed = client.get("/api/paper-lab/presets").json()
    assert len(listed["presets"]) == len(PRESETS) and not any(p["running"] for p in listed["presets"])
    assert listed["tested"] == PRESETS_DOC["tested"] and listed["tiers"] == PRESETS_DOC["tiers"]
    one = client.post("/api/paper-lab/presets", json={"keys": [PRESETS[0]["key"]]}).json()
    assert [t["label"] for t in one["added"]] == [PRESETS[0]["label"]]
    assert one["added"][0]["risk_pct"] == 1.0
    # no tier named: the profit factor 3+ tier only
    first = client.post("/api/paper-lab/presets").json()
    pf3 = sum(p["tier"] == "pf3" for p in PRESETS)
    assert PRESETS[0]["tier"] == "pf3" and len(first["added"]) == pf3 - 1 and first["already_running"] == 1
    assert not any(p["running"] for p in client.get("/api/paper-lab/presets").json()["presets"] if p["tier"] == "pf2")
    faster = client.post("/api/paper-lab/presets", json={"tier": "pf2"}).json()
    assert len(faster["added"]) == len(PRESETS) - pf3 and faster["already_running"] == 0
    for bad in ({"keys": ["nope"]}, {"tier": "nope"}, {"keys": "x"}):
        assert client.post("/api/paper-lab/presets", json=bad).status_code == 400
    assert client.post("/api/paper-lab/presets", json=["x"]).status_code == 400
    assert all(p["running"] for p in client.get("/api/paper-lab/presets").json()["presets"])
    assert len(client.get("/api/paper-lab").json()["tests"]) == len(PRESETS)
