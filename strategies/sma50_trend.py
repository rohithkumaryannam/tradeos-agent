"""SMA-50 Daily Trend: hold the coin while the last closed daily candle is above the average of the last 50 daily closes, otherwise hold cash. Long only, full balance, no leverage, no stop-loss or take-profit.

Checked when the daily candle closes (00:00 UTC, 05:30 IST). Like the source
script it acts on the state, not on a fresh cross: a new test buys straight
away if the coin is already above its average.

`full_balance` makes the Paper Lab and Backtest Lab size it like a spot buy
(see backtest_lab.risk_config). The engine needs a stop price for every
trade, so one is set 99% below entry, where it never acts. The demo bot's
risk limits reject a stop that wide, which keeps this strategy paper-only.
"""
from __future__ import annotations

from strategies.base import Action, BaseStrategy, Signal

name = "sma50_trend"


class Strategy(BaseStrategy):
    closed_candles_only = True
    preferred_resolution = "1d"
    supported_resolutions = ("1d",)
    full_balance = True
    STOP_PCT = 99.0   # placeholder stop distance, % of entry

    def __init__(self, sma_length=50, **kw):
        super().__init__(sma_length=sma_length, **kw)
        self.length = int(sma_length)
        if not 2 <= self.length <= 250:
            raise ValueError("sma_length must be between 2 and 250")
        self.required_candles = self.length

    def generate(self, candles, position_side):
        if len(candles) < self.length:
            return Signal(Action.HOLD, f"warming up: {len(candles)} of {self.length} daily candles")
        close = float(candles[-1]["close"])
        sma = sum(float(c["close"]) for c in candles[-self.length:]) / self.length
        hold = close > sma
        reason = (f"daily close {close:.6g} is {'above' if hold else 'not above'} "
                  f"its {self.length}-day average {sma:.6g}")
        if position_side is None and hold:
            distance = close * self.STOP_PCT / 100
            return Signal(Action.ENTER_LONG, reason, stop_loss=close - distance,
                          trail={"setup": "sma", "risk_per_unit": distance,
                                 "signal_time": float(candles[-1]["time"])})
        if position_side is not None and not hold:
            return Signal(Action.EXIT, reason, exit_with_bracket=True)
        return Signal(Action.HOLD, ("holding the coin: " if position_side else "holding cash: ") + reason)
