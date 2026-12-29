"""Paper Lab: several strategies trade paper accounts beside the live bot,
survive restarts, and can never reach the live account or its database."""
import importlib
import time

import pytest
from fastapi.testclient import TestClient

from core import backtest_lab, db, paper_lab
from core.delta_client import DeltaError
from core.paper_lab import LabClient, PaperLab
from core.settings import RiskConfig
from strategies.base import Action, BaseStrategy, Signal

STEP = 900
RISK = {k: getattr(RiskConfig(), k) for k in ("stop_loss_pct", "take_profit_pct", "min_reward_risk",
                                              "max_stop_distance_pct", "max_leverage")}


class Feed:
    """Candles ending with the one forming now."""
    def __init__(self):
        now = int(time.time()) // STEP * STEP
        self.bars = [self.bar(now - STEP * (320 - i), 100) for i in range(321)]

    @staticmethod
    def bar(t, price, high=None, low=None):
        return {"time": t, "open": price, "high": high or price, "low": low or price,
                "close": price, "volume": 1}

    def get_product(self, symbol):
        return {"contract_value": 0.001}

    def get_candles(self, *args):
        return [dict(b) for b in self.bars]


def advance(lab, *bars):
    """Let one candle per given bar pass, with the clock moving along."""
    feed = lab.client
    start = feed.bars[-1]["time"]
    feed.bars += [dict(b, time=start + STEP * (i + 1)) for i, b in enumerate(bars)]
    for test in lab.tests.values():
        test.clock = test.risk.clock = lambda: time.time() + STEP * len(bars)


class Scripted(BaseStrategy):
    signal = Signal(Action.HOLD, "no setup")

    def generate(self, candles, side):
        return Signal(Action.HOLD, "in position") if side else type(self).signal


class Trailing(Scripted):
    def trailing_stop(self, candles, position):
        return max(float(c["high"]) for c in candles) - 5


@pytest.fixture
def make(monkeypatch):
    def build(strategy=Scripted, signal=None, **extra):
        cls = type("S", (strategy,), {"signal": signal or Signal(Action.ENTER_LONG, "go", stop_loss=95, take_profit=110)})
        for target in ("core.agent.load_strategy", "core.paper_lab.load_strategy"):
            monkeypatch.setattr(target, lambda name, params: cls())
        lab = PaperLab(client=Feed())
        params = backtest_lab.validate(
            {"symbol": "BTCUSD", "strategy": "donchian_breakout", "resolution": "15m", "fee_bps": 5, "slippage_bps": 2, **extra},
            risk={**RISK, "max_stop_distance_pct": 50.0, "max_leverage": 1000}, default_risk_pct=1.0)
        return lab, params
    return build


def restart(lab):
    again = PaperLab(client=lab.client)
    again.load()
    return again


def test_two_strategies_hold_the_same_coin_at_once(make):
    lab, params = make()
    lab.create(params), lab.create({**params, "equity": 5000.0})
    lab.cycle()
    a, b = lab.list()
    assert a["position"]["side"] == b["position"]["side"] == "long"
    assert a["position"]["size"] == pytest.approx(2 * b["position"]["size"], rel=0.01)
    assert (a["balance"], b["balance"]) == (10_000, 5000)


def test_never_touches_the_live_database(make, monkeypatch):
    def boom():
        raise AssertionError("paper lab reached the live database")
    monkeypatch.setattr(db, "_connect", boom)
    lab, params = make()
    test_id = lab.create(params)["id"]
    lab.cycle()
    assert lab.list()[0]["position"]
    closed = lab.action(test_id, "close")
    assert closed["trades"] == 1
    # one curve point per closed trade, matching the balance
    assert [round(v, 2) for _, v in closed["curve"]] == [round(closed["balance"] / closed["equity"] * 100 - 100, 2)]
    restart(lab).cycle()


def test_client_cannot_send_orders_or_read_the_account(monkeypatch):
    monkeypatch.setenv("DELTA_PROXY_URL", "http://proxy.invalid")
    client = LabClient()
    assert (client.api_key, client.api_secret, client.session.proxies) == ("", "", {})
    for call in (client.get_positions, client.get_balance, lambda: client.place_order(1, 1, "buy")):
        with pytest.raises(DeltaError, match="never sends"):
            call()


def test_stop_hit_while_the_server_was_down_is_not_missed(make):
    lab, params = make()
    lab.create(params)
    lab.cycle()
    lab = restart(lab)
    assert lab.list()[0]["position"]["sl"] == 95
    # dips through the stop and fully recovers before the bot is back
    advance(lab, Feed.bar(0, 100, low=94), Feed.bar(0, 101), Feed.bar(0, 101))
    next(iter(lab.tests.values())).entries_paused = True
    lab.cycle()
    test = lab.list()[0]
    assert test["position"] is None and test["trades"] == 1
    trade = lab.detail(test["id"])["history"][0]
    assert (trade["exit"], trade["reason"]) == (95, "SL")
    # 1% risk lost plus 7 bps on both fills
    assert test["balance"] == pytest.approx(10_000 - 100 - 2000 * 1.95 * 0.0007, abs=1)
    assert restart(lab).list()[0]["balance"] == test["balance"]


def test_trailing_stop_survives_a_restart(make):
    signal = Signal(Action.ENTER_LONG, "go", stop_loss=95,
                    trail={"setup": "x", "risk_per_unit": 5, "signal_time": 0})
    lab, params = make(Trailing, signal)
    lab.create(params)
    lab.cycle()
    lab = restart(lab)
    advance(lab, Feed.bar(0, 120), Feed.bar(0, 119))
    lab.cycle()
    position = lab.list()[0]["position"]
    assert (position["sl"], position["tp"]) == (115, None)


@pytest.mark.parametrize("live_exits,open_after", [(True, True), (False, False)])
def test_strategy_exits_follow_the_live_rule(make, live_exits, open_after):
    class Exits(Scripted):
        def generate(self, candles, side):
            return Signal(Action.EXIT, "cross") if side else type(self).signal
    lab, params = make(Exits, bracket_owns_exit=live_exits)
    lab.create(params)
    lab.cycle()
    lab.cycle()
    assert bool(lab.list()[0]["position"]) is open_after


def test_pause_stops_entries_and_unreadable_file_is_kept(make):
    lab, params = make()
    test_id = lab.create(params)["id"]
    lab.action(test_id, "pause")
    lab = restart(lab)
    lab.cycle()
    assert lab.list()[0]["paused"] and lab.list()[0]["position"] is None
    with pytest.raises(ValueError, match="no open paper trade"):
        lab.action(test_id, "close")
    paper_lab.PATH.write_text("{broken")
    assert restart(lab).list() == []
    assert paper_lab.PATH.with_suffix(".bad").read_text() == "{broken"


def test_api(monkeypatch):
    server = importlib.import_module("server")
    monkeypatch.setattr(server, "AUTH_TOKEN", "")
    monkeypatch.setattr(server, "lab", PaperLab(client=Feed()))
    client = TestClient(server.app)
    made = client.post("/api/paper-lab", json={"symbol": "BTCUSD", "strategy": "trend_combo_4h", "risk_pct": 0.5})
    assert made.status_code == 200, made.text
    url = "/api/paper-lab/" + made.json()["test"]["id"]
    assert made.json()["test"]["resolution"] == "4h"
    assert client.post(url + "/pause").json()["test"]["paused"] is True
    assert client.get(url).json()["history"] == []
    assert client.post(url + "/explode").status_code == 400
    assert client.post("/api/paper-lab", json={"symbol": "BTCUSD", "strategy": "nope"}).status_code == 400
    assert client.delete(url).json() == {"deleted": True}
    assert client.get(url).status_code == 404
    assert client.get("/api/paper-lab").json()["tests"] == []
    assert client.get("/paper").status_code == 200


def test_every_strategy_can_run_as_a_paper_test():
    from core.agent import strategy_meta
    from strategies.loader import available_strategies
    lab = PaperLab(client=Feed())
    for name in (n for n in available_strategies() if n not in ("combo", "paused")):
        params = backtest_lab.validate({"symbol": "BTCUSD", "strategy": name}, risk={**RISK}, default_risk_pct=1.0)
        test = lab.create(params)
        assert test["resolution"] == (strategy_meta(name)["resolution"] or "15m"), name
        lab.delete(test["id"])


def test_paper_lab_2_is_a_separate_lab_with_its_own_balance(monkeypatch):
    server = importlib.import_module("server")
    monkeypatch.setattr(server, "AUTH_TOKEN", "")
    monkeypatch.setattr(server, "lab", PaperLab(client=Feed()))
    monkeypatch.setattr(server, "lab2", PaperLab(client=Feed(), suffix="_2", default_equity=117.65))
    client = TestClient(server.app)
    made = client.post("/api/paper-lab?lab=2", json={"symbol": "BTCUSD", "strategy": "trend_combo_4h"})
    assert made.status_code == 200, made.text
    assert made.json()["test"]["equity"] == 117.65
    test_id = made.json()["test"]["id"]
    assert client.get("/api/paper-lab").json()["tests"] == []
    second = client.get("/api/paper-lab?lab=2").json()
    assert [t["id"] for t in second["tests"]] == [test_id] and second["default_equity"] == 117.65
    assert client.get(f"/api/paper-lab/{test_id}").status_code == 404
    assert client.get(f"/api/paper-lab/{test_id}?lab=2").status_code == 200
    assert client.get("/api/paper-lab?lab=3").status_code == 400
    assert paper_lab.PATH.with_name("paper_lab_2.json").exists()
    assert not paper_lab.PATH.exists()
    assert client.delete(f"/api/paper-lab/{test_id}?lab=2").json() == {"deleted": True}
    assert client.get("/paper2").status_code == 200
