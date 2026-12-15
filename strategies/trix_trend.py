"""TRIX Trend: TRIX (rate of change of a triple-smoothed 15 EMA) crossing above zero goes long; crossing back below zero exits. Source: Jack Hutson, "Good TRIX", Technical Analysis of Stocks & Commodities (1983).
"""
from __future__ import annotations

from strategies._rules import RuleStrategy, crossed_above, crossed_below, ema

name = "trix_trend"


class Strategy(RuleStrategy):
    setup_name = "trix"
    DEFAULTS = {"trix_n": 15}

    def warmup(self):
        return 8 * self.p["trix_n"]

    def compute(self, candles):
        c = [float(x["close"]) for x in candles]
        n = self.p["trix_n"]
        e3 = ema(ema(ema(c, n), n), n)
        return {"trix": [None] + [10000 * (e3[i] / e3[i - 1] - 1) for i in range(1, len(e3))]}

    def entry(self, candles, ind):
        if crossed_above(ind["trix"], 0.0):
            return "long", "TRIX crossed above zero"
        if crossed_below(ind["trix"], 0.0):
            return "short", "TRIX crossed below zero"
        return None

    def exit(self, candles, ind, side):
        t = ind["trix"][-1]
        if (side == "long" and t < 0) or (side == "short" and t > 0):
            return "TRIX crossed zero against the trade"
        return None
