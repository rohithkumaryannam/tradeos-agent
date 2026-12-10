"""Donchian Trend 1D: buy when the daily close is the highest close of the last 20 days. The stop trails at the middle of that 20-day channel and only moves up. No take-profit. Long only unless shorts is on, which adds the mirror trade at the lowest close.

Based on the daily Donchian trend models in Zarattini, Pagani and Barbon,
"Catching Crypto Trends" (Swiss Finance Institute, 2025), which found long-only
breakouts profitable on Bitcoin and large altcoins after costs. The paper
averages nine lookbacks (5 to 360 days) and sizes by volatility; this module
runs one lookback per test and sizes by the stop like every other strategy
here. Its stop rests on the exchange, so a wick through the channel middle
closes the trade, where the paper waits for a daily close below it.
"""
from __future__ import annotations

from strategies.base import Action, BaseStrategy, Signal

name = "donchian_trend"

DAY = 86400
ENTRY_WINDOW_SECONDS = 15 * 60   # live entries later than this after the close are skipped


def channel_mid(closes):
    return (max(closes) + min(closes)) / 2


class Strategy(BaseStrategy):
    closed_candles_only = True
    preferred_resolution = "1d"
    supported_resolutions = ("1d",)

    def __init__(self, lookback=20, shorts=False, **kw):
        super().__init__(lookback=lookback, shorts=shorts, **kw)
        self.n, self.shorts = int(lookback), bool(shorts)
        if not 5 <= self.n <= 250:
            raise ValueError("lookback must be between 5 and 250 days")
        self.required_candles = self.n

    def generate(self, candles, position_side):
        if position_side is not None:
            return Signal(Action.HOLD, "in position (trailing stop)")
        if len(candles) < self.n:
            return Signal(Action.HOLD, f"warming up: {len(candles)} of {self.n} daily candles")
        closes = [float(c["close"]) for c in candles[-self.n:]]
        close, top, bottom = closes[-1], max(closes), min(closes)
        mid, stamp = channel_mid(closes), float(candles[-1]["time"])
        if close >= top and mid < close:
            return Signal(
                Action.ENTER_LONG, f"daily close {close:.6g} is the highest of the last {self.n} days",
                stop_loss=mid,
                trail={"setup": "donchian", "risk_per_unit": close - mid, "signal_time": stamp},
                valid_until=stamp + DAY + ENTRY_WINDOW_SECONDS,
            )
        if self.shorts and close <= bottom and mid > close:
            return Signal(
                Action.ENTER_SHORT, f"daily close {close:.6g} is the lowest of the last {self.n} days",
                stop_loss=mid,
                trail={"setup": "donchian", "risk_per_unit": mid - close, "signal_time": stamp},
                valid_until=stamp + DAY + ENTRY_WINDOW_SECONDS,
            )
        return Signal(Action.HOLD, f"daily close {close:.6g} is inside the {self.n}-day range {bottom:.6g}-{top:.6g}")

    def trailing_stop(self, candles, position):
        """Highest (long) or lowest (short) channel middle at any daily close
        since the signal; the agent never loosens a stop either way."""
        since = float(position["signal_time"])
        mids = [channel_mid([float(c["close"]) for c in candles[i + 1 - self.n:i + 1]])
                for i in range(self.n - 1, len(candles)) if float(candles[i]["time"]) >= since]
        return ((max if position["side"] == "long" else min)(mids)) if mids else None
