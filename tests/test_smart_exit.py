"""The optional trailing stop for strategies that only have a fixed stop and target."""
import pytest

from core.agent import strategy_meta
from strategies.base import Action, BaseStrategy, Signal
from strategies.loader import available_strategies, load_strategy
from strategies._smart import SmartExit


def candle(t, price):
    return {"time": t, "open": price, "high": price + 1, "low": price - 1, "close": price, "volume": 1}


class Fixed(BaseStrategy):
    closed_candles_only = True

    def __init__(self, side=1):
        super().__init__()
        self.side = side

    def generate(self, candles, position_side):
        p = candles[-1]["close"]
        return Signal(Action.ENTER_LONG if self.side > 0 else Action.ENTER_SHORT,
                      stop_loss=p - self.side * 10, take_profit=p + self.side * 80)


@pytest.mark.parametrize("side", [1, -1])
def test_target_becomes_a_trailing_stop_that_never_loosens(side):
    s = SmartExit(Fixed(side), 3.0)
    history = [candle(i, 100) for i in range(30)]
    signal = s.generate(history, None)
    assert signal.take_profit is None and signal.trail["risk_per_unit"] == 10
    assert signal.stop_loss == 100 - side * 10 and s.closed_candles_only
    position = {**signal.trail, "side": "long" if side > 0 else "short", "entry": 100}
    path = [100 + side * step for step in (5, 10, 20, 30, 25, 20)]
    stops = [s.trailing_stop(history + [candle(30 + i, p) for i, p in enumerate(path[:n])], position)
             for n in range(len(path) + 1)]
    assert all(side * (b - a) >= 0 for a, b in zip(stops, stops[1:]))
    assert side * (stops[-1] - 100) > 0  # locked in a profit


def test_off_by_default_and_offered_only_where_there_is_no_trail():
    for name in available_strategies():
        meta = strategy_meta(name)["defaults"]
        if "smart_trail_atr" in meta:
            assert meta["smart_trail_atr"] == 0
            assert isinstance(load_strategy(name, {"smart_trail_atr": 4}), SmartExit)
            assert not isinstance(load_strategy(name, {"smart_trail_atr": 0}), SmartExit)
    assert "smart_trail_atr" in strategy_meta("donchian_breakout")["defaults"]
    assert "smart_trail_atr" not in strategy_meta("donchian_trend")["defaults"]
    with pytest.raises(ValueError):
        load_strategy("donchian_breakout", {"smart_trail_atr": -1})
