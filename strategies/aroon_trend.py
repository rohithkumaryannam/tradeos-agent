"""Aroon Trend: Aroon Up crossing above Aroon Down (25 candles) with Aroon Up above 70 goes long; Aroon Down crossing back above exits. Source: Tushar Chande, "A Time Price Oscillator", Technical Analysis of Stocks & Commodities (1995).
"""
from __future__ import annotations

from strategies._rules import RuleStrategy, crossed_above

name = "aroon_trend"


class Strategy(RuleStrategy):
    setup_name = "aroon"
    DEFAULTS = {"aroon_n": 25, "strong": 70.0}

    def warmup(self):
        return self.p["aroon_n"] + 30

    def compute(self, candles):
        n = self.p["aroon_n"]
        h = [float(x["high"]) for x in candles]
        l = [float(x["low"]) for x in candles]
        up, dn = [None] * len(h), [None] * len(h)
        for i in range(n, len(h)):
            hw, lw = h[i - n:i + 1], l[i - n:i + 1]
            since_high = n - max(range(n + 1), key=lambda k: (hw[k], k))
            since_low = n - max(range(n + 1), key=lambda k: (-lw[k], k))
            up[i], dn[i] = 100 * (n - since_high) / n, 100 * (n - since_low) / n
        return {"up": up, "dn": dn}

    def entry(self, candles, ind):
        if crossed_above(ind["up"], ind["dn"]) and ind["up"][-1] >= self.p["strong"]:
            return "long", f"Aroon Up {ind['up'][-1]:.0f} crossed above Aroon Down"
        if crossed_above(ind["dn"], ind["up"]) and ind["dn"][-1] >= self.p["strong"]:
            return "short", f"Aroon Down {ind['dn'][-1]:.0f} crossed above Aroon Up"
        return None

    def exit(self, candles, ind, side):
        if side == "long" and ind["dn"][-1] > ind["up"][-1]:
            return "Aroon Down is back above Aroon Up"
        if side == "short" and ind["up"][-1] > ind["dn"][-1]:
            return "Aroon Up is back above Aroon Down"
        return None
