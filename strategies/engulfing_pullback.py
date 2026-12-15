"""Engulfing Pullback 4H: in a trend (EMA20, EMA50 and EMA200 in order), price dips to the EMA20 and a candle engulfs the one before it, back in the trend's direction. The stop sits just past the two candles and then follows each new swing low (swing high for shorts). No take-profit. Long and short.

The same idea as BTC BMS (trend, return to a level, rejection candle, let the
winner run) with a moving level instead of a fixed zone. Tested in
docs/strategy-research.md, 2026-12-15.
"""
from __future__ import annotations

from strategies import btc_bms
from strategies._rules import RuleStrategy, ema, fmt

name = "engulfing_pullback"

SWING = 2  # a swing low is below the 2 candles on each side of it


class Strategy(RuleStrategy):
    setup_name = "engulfing_pullback"
    preferred_resolution = "4h"
    supported_resolutions = ("4h",)
    COMMON = {"shorts": True, "trail_atr": 0.0, "atr_period": 14}  # the candles place the stop, not the ATR

    def warmup(self):
        return 600  # three times the slowest average

    def compute(self, candles):
        closes = [float(c["close"]) for c in candles]
        highs, lows = btc_bms.Strategy(swing_lookback=SWING)._swings(candles)
        return {"e20": ema(closes, 20), "e50": ema(closes, 50), "e200": ema(closes, 200),
                "swing_highs": highs, "swing_lows": lows}

    def entry(self, candles, ind):
        previous, last = candles[-2:]
        if not btc_bms._engulfs(previous, last):
            return None
        fast, mid, slow, close = ind["e20"][-1], ind["e50"][-1], ind["e200"][-1], ind["c"][-1]
        low, high, buffer = min(ind["l"][-2:]), max(ind["h"][-2:]), 0.1 * ind["atr"][-1]
        if btc_bms._is_bull(last) and btc_bms._is_bear(previous) and fast > mid > slow and low <= fast < close:
            return "long", f"bullish engulfing candle at the EMA20 {fmt(fast)} in an uptrend", low - buffer
        if btc_bms._is_bear(last) and btc_bms._is_bull(previous) and fast < mid < slow and high >= fast > close:
            return "short", f"bearish engulfing candle at the EMA20 {fmt(fast)} in a downtrend", high + buffer
        return None

    def trail(self, candles, ind, position, i):
        """The newest swing low (high for shorts) already confirmed at candle i."""
        swings = ind["swing_lows"] if position["side"] == "long" else ind["swing_highs"]
        return next((price for k, price in reversed(swings) if k + SWING <= i), None)
