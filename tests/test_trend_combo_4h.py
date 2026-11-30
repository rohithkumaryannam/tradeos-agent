"""Trend Combo 4H: signals, and the engine's stop-only / trailing-stop handling."""
from unittest.mock import Mock

import pytest

from core.agent import Agent
from core.broker import DeltaBroker, Position
from core.delta_client import DeltaClient, DeltaError
from core.risk import RiskEngine
from core.settings import RiskConfig, Settings
from strategies import trend_combo_4h as t
from strategies.base import Action
from strategies.loader import load_strategy

STEP = t.CANDLE_SECONDS


def bars(closes, start=0):
    return [{"time": start + i * STEP, "open": c, "high": c + 1, "low": c - 1, "close": c, "volume": 1}
            for i, c in enumerate(closes)]


def breakout():
    """A steady rise, a flat shelf, then one close above the 20-candle high."""
    return bars([100 + i * 0.5 for i in range(280)] + [239.5] * 25 + [245.0])


def test_breakout_signals_a_long_with_a_stop_and_no_target():
    candles = breakout()
    sig = t.Strategy().generate(candles, None)
    assert sig.action == Action.ENTER_LONG and sig.take_profit is None
    assert sig.trail["setup"] == "donchian"
    assert sig.stop_loss == pytest.approx(245.0 - 4 * t.indicators(candles)["atr"][-1])
    assert sig.valid_until == candles[-1]["time"] + STEP + t.ENTRY_WINDOW_SECONDS
    assert t.Strategy().generate(candles[:200], None).action == Action.HOLD


def test_trail_ignores_candles_before_entry_and_never_loosens():
    candles = breakout()
    position = {"side": "long", "setup": "donchian", "risk_per_unit": 8.0,
                "entry": 245.0, "signal_time": candles[-1]["time"]}
    strategy = t.Strategy()
    assert strategy.trailing_stop(candles, position) == 237.0
    stops = []
    for price in (260.0, 280.0, 250.0, 240.0):
        candles = candles + bars([price], candles[-1]["time"] + STEP)
        stops.append(strategy.trailing_stop(candles, position))
    assert stops == sorted(stops) and stops[0] > 237.0


def make_agent(tmp_path, now):
    s = Settings(symbols=["BTCUSD"], resolution="4h", lookback=400, ai_narrate=False,
                 strategy_name="combo", trade_log=str(tmp_path / "trades.csv"),
                 strategy_params={"subs": [{"name": "trend_combo_4h", "tag": "tc", "symbols": ["BTCUSD"]}]},
                 risk=RiskConfig(account_equity=10000, risk_per_trade_pct=1, max_stop_distance_pct=50))
    client = Mock()
    client.get_product.return_value = {"contract_value": 0.001, "id": 1}
    return Agent(s, client=client, clock=lambda: now[0])


def run(agent, now, candles, *, late=0):
    """Evaluate as if the newest candle had just opened after `candles` closed."""
    forming = dict(bars([candles[-1]["close"]], candles[-1]["time"] + STEP)[0])
    now[0] = forming["time"] + 5 + late
    agent.fetch_candles = lambda *a, **k: candles + [forming]
    return agent._evaluate_market(agent.markets["BTCUSD"])


def test_engine_enters_trails_and_exits(tmp_path):
    now = [0.0]
    candles = breakout()
    now[0] = candles[-1]["time"] + STEP
    a = make_agent(tmp_path, now)
    m = a.markets["BTCUSD"]
    assert run(a, now, candles).event == "entry"
    pos = m.broker.position
    assert pos.take_profit is None and pos.stop_only
    assert a._protection_status(pos) == "local"
    risk = 245.0 - pos.stop_loss
    assert pos.size == int(100 / (risk * 0.001))  # 1% of 10,000 over the stop distance

    first = pos.stop_loss
    candles = candles + bars([260.0, 275.0], candles[-1]["time"] + STEP)
    assert run(a, now, candles).event == "hold"
    assert m.broker.position.stop_loss > max(first, 245.0)
    assert a._portfolio()["stop_risk"] == 0  # trailed past entry: nothing at risk
    assert a._portfolio()["unprotected"] == 0
    shown = a._market_snapshot(m)["position"]
    assert shown["initial_sl"] == pytest.approx(245.0 - risk) and shown["tp"] is None
    assert a.recent[0]["event"] == "trail"

    raised = m.broker.position.stop_loss
    candles = candles + bars([raised - 5], candles[-1]["time"] + STEP)
    assert run(a, now, candles).event == "exit"
    assert a.trades[-1]["reason"] == "SL" and a.trades[-1]["tp"] is None


@pytest.mark.parametrize("resting,bot_closes", [("at the trail", False), ("looser", True)])
def test_bot_leaves_an_exit_to_the_stop_already_resting_on_delta(tmp_path, resting, bot_closes):
    now = [0.0]
    candles = breakout() + bars([300.0, 300.0], 306 * STEP)
    a = make_agent(tmp_path, now)
    m = a.markets["BTCUSD"]
    now[0] = candles[-1]["time"] + STEP
    m.trail = {"strategy": "tc", "side": "long", "setup": "donchian", "risk_per_unit": 8.0,
               "signal_time": 305 * STEP, "stop": None}
    m.broker.position = Position("long", 245.0, 5, 1.0, None, 1.2, stop_only=True)
    target = a._trail_target(m, candles)
    m.broker.position.stop_loss = target if resting == "at the trail" else target - 20
    m.broker.position.bracket_confirmed = True
    out = a._manage_trailing_stop(m, candles, target - 1)
    assert bool(out and out.event == "exit") is bot_closes


def test_late_signal_is_skipped(tmp_path):
    now = [0.0]
    candles = breakout()
    now[0] = candles[-1]["time"] + STEP
    a = make_agent(tmp_path, now)
    out = run(a, now, candles, late=t.ENTRY_WINDOW_SECONDS + 1)
    assert out.event == "hold" and "too late" in out.detail
    assert a.markets["BTCUSD"].broker.position is None


def test_positions_from_other_strategies_are_not_trailed(tmp_path):
    now = [0.0]
    candles = breakout() + bars([300.0], 306 * STEP)
    a = make_agent(tmp_path, now)
    m = a.markets["BTCUSD"]
    m.broker.position = Position("long", 245.0, 5, 200.0, 400.0, 1.2)
    run(a, now, candles)
    assert m.broker.position.stop_loss == 200.0


def test_switched_off_coin_keeps_trailing_its_open_trade():
    combo = load_strategy("combo", {"subs": [{"name": "trend_combo_4h", "tag": "tc", "enabled": False}]})
    candles = breakout()
    position = {"strategy": "tc", "side": "long", "setup": "donchian", "risk_per_unit": 8.0,
                "entry": 245.0, "signal_time": candles[-1]["time"]}
    assert combo.trailing_stop(candles, position) == 237.0
    assert combo.generate(candles, None).action == Action.HOLD


def test_stop_only_plans_need_a_stop_on_the_losing_side():
    r = RiskEngine(RiskConfig(max_stop_distance_pct=50))
    assert r.size_position("long", 100, 1, stop_loss=90, stop_only=True).ok
    assert r.size_position("short", 100, 1, stop_loss=110, stop_only=True).ok
    assert not r.size_position("long", 100, 1, stop_loss=110, stop_only=True).ok
    assert not r.size_position("long", 100, 1, stop_only=True).ok
    assert not r.size_position("long", 100, 1, stop_loss=90).ok  # others still need a target


def delta_broker(orders):
    client = DeltaClient("k", "s")
    client.get_product = Mock(return_value={"id": 7, "contract_value": "0.01", "tick_size": "0.05"})
    calls = []

    def request(method, path, params=None, body=None, signed=False):
        calls.append((method, path, body))
        if method == "GET":
            return orders
        if method == "PUT":
            orders[0]["stop_price"] = body["stop_price"]
        return {}
    client._request = request
    return DeltaBroker(client, "ETHUSD", reconcile=False), calls


def stop_leg(price):
    return {"id": 99, "size": 3, "state": "pending", "stop_order_type": "stop_loss_order", "stop_price": price}


def test_delta_entry_sends_only_a_stop_and_moves_it_in_place():
    broker, calls = delta_broker([stop_leg("90")])
    plan = RiskEngine(RiskConfig(max_stop_distance_pct=50)).size_position(
        "long", 100, 1, stop_loss=90.02, stop_only=True)
    pos = broker.open(plan)
    body = next(b for method, _, b in calls if method == "POST")
    assert body["bracket_stop_loss_price"] == "90.0" and "bracket_take_profit_price" not in body
    assert pos.bracket_confirmed and pos.stop_only

    broker.update_stop(95.07)
    put = next(b for method, _, b in calls if method == "PUT")
    assert put == {"id": 99, "product_id": 7, "product_symbol": "ETHUSD", "size": 3, "stop_price": "95.05"}
    assert broker.position.stop_loss == 95.05


def test_delta_stop_stays_put_when_the_exchange_does_not_apply_the_move():
    broker, _ = delta_broker([stop_leg("90")])
    broker.position = Position("long", 100, 3, 90.0, None, 3.0, bracket_confirmed=True, stop_only=True)
    broker.client.move_stop = Mock()  # accepted, but nothing changes
    with pytest.raises(DeltaError):
        broker.update_stop(95.0)
    assert broker.position.stop_loss == 90.0


def test_restart_recognises_a_stop_only_position(monkeypatch):
    broker, _ = delta_broker([stop_leg("90")])
    saved = {"side": "long", "entry": 100.0, "stop_loss": 90.0, "take_profit": None,
             "trail": {"setup": "donchian"}}
    monkeypatch.setattr("core.broker.db.load_position_bracket", lambda symbol: saved)
    broker.reconcile([{"product_id": 7, "size": 3, "entry_price": "100.4"}])
    assert broker.position.bracket_confirmed and broker.position.stop_only
    assert broker.position.stop_loss == 90.0 and broker.position.take_profit is None


@pytest.mark.parametrize("exit_price,expected", [(129.8, "stop-loss filled on exchange"),
                                                 (150.0, "closed on exchange")])
def test_trailed_stop_fill_is_named_from_where_the_stop_got_to(exit_price, expected):
    assert Agent._exchange_exit_reason("long", 100, exit_price, 90, None, stop_now=130) == expected
