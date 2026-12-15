"""Bollinger Band Breakout: a close above the upper band (20, 2 standard deviations) goes long, a close back under the 20 average exits. Source: John Bollinger, Bollinger on Bollinger Bands (2001), the volatility-breakout method.
"""
from __future__ import annotations

from strategies._rules import RuleStrategy, fmt, sma, stdev

name = "bollinger_breakout"


class Strategy(RuleStrategy):
    setup_name = "bollinger"
    DEFAULTS = {"bb_n": 20, "bb_k": 2.0}

    def warmup(self):
        return self.p["bb_n"] + 20

    def compute(self, candles):
        c = [float(x["close"]) for x in candles]
        mid, sd = sma(c, self.p["bb_n"]), stdev(c, self.p["bb_n"])
        k = self.p["bb_k"]
        return {"mid": mid, "up": [None if m is None else m + k * s for m, s in zip(mid, sd)],
                "dn": [None if m is None else m - k * s for m, s in zip(mid, sd)]}

    def entry(self, candles, ind):
        close = ind["c"][-1]
        if close > ind["up"][-1]:
            return "long", f"close {fmt(close)} is above the upper band {fmt(ind['up'][-1])}"
        if close < ind["dn"][-1]:
            return "short", f"close {fmt(close)} is below the lower band {fmt(ind['dn'][-1])}"
        return None

    def exit(self, candles, ind, side):
        close, mid = ind["c"][-1], ind["mid"][-1]
        if (side == "long" and close < mid) or (side == "short" and close > mid):
            return f"close {fmt(close)} crossed the middle band {fmt(mid)}"
        return None
