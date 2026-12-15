"""Absolute Momentum: long while the close is above the close 30 candles ago, out (or short) when it drops below. Source: Moskowitz, Ooi and Pedersen, "Time Series Momentum" (Journal of Financial Economics, 2012); Liu and Tsyvinski, "Risks and Returns of Cryptocurrency" (Review of Financial Studies, 2021), which finds 1-4 week momentum in Bitcoin.
"""
from __future__ import annotations

from strategies._rules import RuleStrategy, fmt

name = "abs_momentum"


class Strategy(RuleStrategy):
    setup_name = "momentum"
    DEFAULTS = {"lookback_n": 30, "min_move_pct": 0.0}
    ZERO_OK = ("trail_atr", "min_move_pct")

    def warmup(self):
        return self.p["lookback_n"] + 20

    def _roc(self, ind, i=-1):
        n = self.p["lookback_n"]
        return (ind["c"][i] / ind["c"][i - n] - 1) * 100

    def entry(self, candles, ind):
        roc, k = self._roc(ind), self.p["min_move_pct"]
        before = self._roc(ind, -2)
        if roc > k and before <= k:
            return "long", f"{self.p['lookback_n']}-candle return turned positive ({fmt(roc)}%)"
        if roc < -k and before >= -k:
            return "short", f"{self.p['lookback_n']}-candle return turned negative ({fmt(roc)}%)"
        return None

    def exit(self, candles, ind, side):
        roc = self._roc(ind)
        if (side == "long" and roc < 0) or (side == "short" and roc > 0):
            return f"{self.p['lookback_n']}-candle return flipped ({fmt(roc)}%)"
        return None
