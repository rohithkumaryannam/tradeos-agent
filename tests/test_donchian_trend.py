"""Donchian Trend 1D: enters on the highest daily close of the lookback, stops
at the channel middle, trails it, and runs through the engine unchanged."""
import pytest

from core import backtest_lab
from core.agent import Agent
from core.backtest import simulate
from core.settings import Settings
from strategies.base import Action
from strategies.donchian_trend import Strategy

DAY = 86400
LIVE_RISK = {"max_stop_distance_pct": 50.0, "max_leverage": 1000, "max_daily_loss_pct": 99.0, "max_consecutive_losses": 3}


def bars(closes, start=DAY * 20000):
    """Daily candles that open at the previous close."""
    out = []
    for i, c in enumerate(closes):
        o = closes[i - 1] if i else c
        out.append({"time": start + DAY * i, "open": o, "high": max(o, c), "low": min(o, c), "close": c, "volume": 1})
    return out


def test_highest_close_enters_long_with_the_channel_middle_as_stop():
    candles = bars([100.0] * 19 + [110.0])
    sig = Strategy().generate(candles, None)
    assert sig.action == Action.ENTER_LONG
    assert (sig.stop_loss, sig.trail["risk_per_unit"], sig.trail["signal_time"]) == (105.0, 5.0, candles[-1]["time"])
    assert sig.take_profit is None and sig.valid_until == candles[-1]["time"] + DAY + 15 * 60
    assert Strategy().generate(bars([100.0] * 19 + [110.0, 108.0]), None).action == Action.HOLD
    assert Strategy().generate(candles, "long").action == Action.HOLD
    assert Strategy().generate(candles[:-1], None).action == Action.HOLD  # 19 of 20 candles


def test_shorts_only_when_switched_on():
    candles = bars([100.0] * 19 + [90.0])
    assert Strategy().generate(candles, None).action == Action.HOLD
    sig = Strategy(shorts=True).generate(candles, None)
    assert (sig.action, sig.stop_loss, sig.trail["risk_per_unit"]) == (Action.ENTER_SHORT, 95.0, 5.0)


def test_trail_takes_the_best_channel_middle_since_the_signal():
    up = bars([100.0] * 19 + [110.0, 120.0, 130.0, 125.0])
    long = {"side": "long", "signal_time": up[19]["time"]}
    assert Strategy().trailing_stop(up, long) == 115.0          # mids 105, 110, 115, 115
    assert Strategy().trailing_stop(up[:21], long) == 110.0
    down = bars([100.0] * 19 + [90.0, 80.0, 85.0])
    assert Strategy(shorts=True).trailing_stop(down, {"side": "short", "signal_time": down[20]["time"]}) == 90.0


@pytest.mark.parametrize("lookback", [4, 251])
def test_lookback_is_checked(lookback):
    with pytest.raises(ValueError):
        Strategy(lookback=lookback)


def test_engine_enters_trails_and_exits_well_above_the_first_stop(tmp_path):
    rise = [100 * 1.02 ** k for k in range(1, 31)]
    closes = [100.0] * 310 + rise + [rise[-1] * 0.95 ** k for k in range(1, 16)]
    params = backtest_lab.validate({"symbol": "BTCUSD", "strategy": "donchian_trend"},
                                   risk=LIVE_RISK, default_risk_pct=1.0)
    assert (params["resolution"], params["full_balance"], params["fee_bps"]) == ("1d", False, 5)
    agent = Agent(Settings(mode="PAPER", symbols=["BTCUSD"], resolution="1d", lookback=300,
                           strategy_name="donchian_trend", risk=backtest_lab.risk_config(params),
                           ai_narrate=False, trade_log=str(tmp_path / "t.csv")),
                  client=backtest_lab._ReplayClient(0.001))
    report = simulate(agent, bars(closes), warmup=299, fee_bps=5, slippage_bps=2, bracket_owns_exit=True)
    assert report["rejected_entries"] == 0
    (trade,) = agent.trades
    # entry on the first new high (stop 101), exit on the trailed stop near 155
    assert trade["side"] == "long" and trade["entry"] == pytest.approx(102, rel=0.001)
    assert trade["exit"] == pytest.approx(155.2, rel=0.002) and trade["r"] > 40
