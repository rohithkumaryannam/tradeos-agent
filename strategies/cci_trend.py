"""CCI Trend: the Commodity Channel Index (20) crossing above +100 goes long; falling back under +100 exits. Source: Donald Lambert, "Commodity Channel Index: Tools for Trading Cyclic Trends", Commodities magazine (1980).
"""
from __future__ import annotations

from strategies._rules import RuleStrategy, crossed_above, crossed_below, fmt

name = "cci_trend"


class Strategy(RuleStrategy):
    setup_name = "cci"
    DEFAULTS = {"cci_n": 20, "level": 100.0}

    def warmup(self):
        return self.p["cci_n"] + 20

    def compute(self, candles):
        n = self.p["cci_n"]
        tp = [(float(x["high"]) + float(x["low"]) + float(x["close"])) / 3 for x in candles]
        cci = [None] * len(tp)
        for i in range(n - 1, len(tp)):
            w = tp[i - n + 1:i + 1]
            m = sum(w) / n
            md = sum(abs(v - m) for v in w) / n
            cci[i] = (tp[i] - m) / (0.015 * md) if md else 0.0
        return {"cci": cci}

    def entry(self, candles, ind):
        k = self.p["level"]
        if crossed_above(ind["cci"], k):
            return "long", f"CCI crossed above +{k:g} ({fmt(ind['cci'][-1])})"
        if crossed_below(ind["cci"], -k):
            return "short", f"CCI crossed below -{k:g} ({fmt(ind['cci'][-1])})"
        return None

    def exit(self, candles, ind, side):
        k, v = self.p["level"], ind["cci"][-1]
        if (side == "long" and v < k) or (side == "short" and v > -k):
            return f"CCI back inside +/-{k:g} ({fmt(v)})"
        return None
