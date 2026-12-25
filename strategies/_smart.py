"""Smart exit for strategies that only have a fixed stop and target.

Set `smart_trail_atr` above 0 and every entry becomes a trailing-stop trade: the
same starting stop, no take-profit, and the stop follows the best price since
entry at that many ATRs. It only ever tightens.
"""
from __future__ import annotations

from core.indicators import atr
from strategies.base import Action

KEY = "smart_trail_atr"


class SmartExit:
    def __init__(self, inner, multiple: float):
        if not 0 < multiple <= 50:
            raise ValueError(f"{KEY} must be between 0 and 50")
        self.inner, self.multiple = inner, multiple
        self.params = {**inner.params, KEY: multiple}

    def __getattr__(self, name):  # timeframe, warm-up and the rest come from the strategy
        return getattr(self.inner, name)

    def generate(self, candles, position_side):
        signal = self.inner.generate(candles, position_side)
        if signal.action not in (Action.ENTER_LONG, Action.ENTER_SHORT):
            return signal
        direction = 1 if signal.action == Action.ENTER_LONG else -1
        price, average = float(candles[-1]["close"]), atr(candles, 14)[-1]
        stop = signal.stop_loss
        if stop is None:  # the strategy leaves the stop to the config: use 3 ATR
            stop = price - direction * 3 * average if average else None
        if stop is None or not 0 < direction * (price - stop):
            return signal
        signal.stop_loss, signal.take_profit = stop, None
        signal.trail = {"setup": "smart", "risk_per_unit": direction * (price - stop),
                        "signal_time": float(candles[-1]["time"])}
        return signal

    def trailing_stop(self, candles, position):
        sign = 1 if position["side"] == "long" else -1
        best = float(position["entry"])
        stop = best - sign * float(position["risk_per_unit"])
        for candle, average in zip(candles, atr(candles, 14)):
            if average is None or float(candle["time"]) <= float(position["signal_time"]):
                continue
            best = max(best, float(candle["high"])) if sign > 0 else min(best, float(candle["low"]))
            level = best - sign * self.multiple * average
            stop = max(stop, level) if sign > 0 else min(stop, level)
        return stop
