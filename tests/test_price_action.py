"""The two BTC BMS type strategies that held up in the 2026-12-15 research:
BMS Trend 30m and Engulfing Pullback 4H."""
import importlib

import pytest

from core import backtest_lab
from core.agent import Agent
from core.backtest import simulate
from core.settings import Settings
from strategies.base import Action
from strategies.bms_trend import trend_4h
from strategies.combo import Strategy as Combo
from tests.test_btc_bms import _c, _uptrend_to_zone_setup
from tests.test_rule_strategies import LIVE_RISK, bars

M30, H4 = 1800, 14400


def load(name, **params):
    return importlib.import_module(f"strategies.{name}").Strategy(**params)


def stamped(candles, step, end=H4 * 100_000):
    """Give the candles times, so the last one closes at `end`."""
    return [{**c, "time": end - step * (len(candles) - i)} for i, c in enumerate(candles)]


def mirrored(candles):
    return [{**c, "open": 2000 - c["open"], "close": 2000 - c["close"],
             "high": 2000 - c["low"], "low": 2000 - c["high"]} for c in candles]


def zone_rejection(start):
    """BTC BMS's own long setup after 3,200 candles that ran from `start` to 980."""
    run = [start + (980 - start) * i / 3200 for i in range(3201)]
    candles = [_c(a, max(a, b), min(a, b), b) for a, b in zip(run, run[1:])]
    setup, zone_low, _ = _uptrend_to_zone_setup()
    return candles + setup + [_c(1018, 1018.2, zone_low + 1, 1013), _c(1012, 1020.3, zone_low + 0.5, 1020),
                              _c(1020, 1023, 1019, 1022)], zone_low


def test_bms_trend_needs_the_4h_trend_and_room_for_the_stop():
    candles, zone_low = zone_rejection(start=700)
    candles = stamped(candles, M30)
    sig = load("bms_trend").generate(candles, None)
    assert sig.action == Action.ENTER_LONG and sig.take_profit is None
    assert sig.stop_loss == pytest.approx(zone_low * 0.999)
    assert sig.trail["risk_per_unit"] == pytest.approx(1022 - sig.stop_loss)
    # the stop is 2.2% away, so asking for at least 3% skips the trade
    assert load("bms_trend", min_stop_pct=3.0).generate(candles, None).action == Action.HOLD
    # the same candles inside a 4h downtrend are skipped
    falling = stamped(zone_rejection(start=1300)[0], M30)
    assert load("bms_trend").generate(falling, None).action == Action.HOLD
    assert load("bms_trend").generate(candles[-3000:], None).reason.startswith("warming up")


def test_bms_trend_shorts_are_the_mirror_trade():
    candles = stamped(mirrored(zone_rejection(start=700)[0]), M30)
    sig = load("bms_trend").generate(candles, None)
    assert sig.action == Action.ENTER_SHORT and sig.stop_loss > candles[-1]["close"]
    assert load("bms_trend", shorts=False).generate(candles, None).action == Action.HOLD


def test_4h_trend_waits_for_the_4h_candle_to_close():
    rise = [100 + i / 10 for i in range(3200)]
    up = stamped([_c(p, p, p, p) for p in rise], M30)
    crash = [{**_c(50, 50, 50, 50), "time": H4 * 100_000 + M30 * i} for i in range(8)]
    assert trend_4h(up) == 1
    assert trend_4h(up + crash[:7]) == 1   # that 4h candle is still open
    assert trend_4h(up + crash) == 0       # closed below the average, but the EMA50 is still above it
    assert trend_4h(stamped(mirrored(up), M30)) == -1


def engulfing():
    """A long climb, a three-candle dip to the EMA20, then a candle that takes back the last drop."""
    closes = [500 + 2 * i for i in range(620)]
    closes += [closes[-1] - 8, closes[-1] - 16, closes[-1] - 24]
    candles = bars(closes, H4)
    low = closes[-1] - 2
    candles[-1]["low"] = low
    candles.append({"time": candles[-1]["time"] + H4, "open": closes[-1], "high": closes[-2] + 3,
                    "low": closes[-1] - 1, "close": closes[-2] + 2, "volume": 1})
    return candles, low


def test_engulfing_pullback_enters_at_the_ema20_with_the_stop_past_both_candles():
    candles, low = engulfing()
    s = load("engulfing_pullback")
    sig = s.generate(candles, None)
    assert sig.action == Action.ENTER_LONG and sig.take_profit is None
    assert low - 2 < sig.stop_loss < low
    assert s.generate(candles[:-1], None).action == Action.HOLD          # no engulfing candle yet
    weak = candles[:-1] + [{**candles[-1], "close": candles[-2]["open"] - 1}]
    assert s.generate(weak, None).action == Action.HOLD                  # covers only part of the last drop
    short = [{**c, "time": c["time"]} for c in mirrored(candles)]
    short = [{**c, **{k: c[k] + 2000 for k in ("open", "high", "low", "close")}} for c in short]  # keep prices positive
    assert s.generate(short, None).action == Action.ENTER_SHORT


def test_engulfing_pullback_stop_follows_confirmed_swing_lows():
    candles, _ = engulfing()
    s, stamp, price = load("engulfing_pullback"), candles[-1]["time"], candles[-1]["close"]
    position = {"side": "long", "entry": price, "risk_per_unit": 30.0, "signal_time": stamp}
    path = [price + d for d in (10, 20, 30, 5, 34, 44)]                   # dips to +5, then climbs on
    for i, close in enumerate(path):
        opened = candles[-1]["close"]
        candles.append({"time": stamp + H4 * (i + 1), "open": opened, "high": max(opened, close),
                        "low": min(opened, close) - (1 if close == price + 5 else 0), "close": close, "volume": 1})
    dip = price + 4
    assert s.trailing_stop(candles[:-1], position) < dip                 # one candle after the dip: not confirmed
    assert s.trailing_stop(candles, position) == dip


@pytest.mark.parametrize("name,step,make", [
    ("bms_trend", M30, lambda: zone_rejection(start=700)[0]), ("engulfing_pullback", H4, lambda: engulfing()[0])])
def test_engine_opens_trails_and_closes_in_profit(name, step, make, tmp_path):
    candles = make()
    price = candles[-1]["close"]
    for close in [price * 1.01 ** k for k in range(1, 31)] + [price * 1.2]:  # runs up 35%, then drops 11%
        opened = candles[-1]["close"]
        candles.append(_c(opened, max(opened, close), min(opened, close), close))
    params = backtest_lab.validate({"symbol": "BTCUSD", "strategy": name}, risk=LIVE_RISK, default_risk_pct=1.0)
    need = load(name).required_candles
    agent = Agent(Settings(mode="PAPER", symbols=["BTCUSD"], resolution=params["resolution"], lookback=need + 5,
                           strategy_name=name, strategy_params=params["params"],
                           risk=backtest_lab.risk_config(params), ai_narrate=False,
                           trade_log=str(tmp_path / "t.csv")), client=backtest_lab._ReplayClient(0.001))
    report = simulate(agent, stamped(candles, step), warmup=need, fee_bps=5, slippage_bps=2, bracket_owns_exit=True)
    assert report["rejected_entries"] == 0
    trade = agent.trades[-1]
    assert trade["side"] == "long" and trade["tp"] is None and trade["sl"] < price
    assert trade["exit"] > price * 1.1 and trade["r"] > 3


def test_the_demo_bot_loads_as_much_history_as_the_strategy_needs():
    asked = []
    agent = Agent(Settings(mode="PAPER", symbols=["BTCUSD"], resolution="4h", lookback=300, strategy_name="trend_combo_4h",
                           ai_narrate=False), client=backtest_lab._ReplayClient(0.001), clock=lambda: 1_000_000_000)
    agent.client.get_candles = lambda symbol, resolution, start, end: asked.append((resolution, (end - start) // M30)) or []
    combo = Combo(subs=["trend_combo_4h", "bms_trend"], _symbol="BTCUSD", _fetch_candles=agent.fetch_candles)
    combo.generate(stamped([_c(1, 1, 1, 1)] * 700, H4), None)
    need = load("bms_trend").required_candles
    assert asked == [("30m", need + 10)]
