"""Hull Moving Average Trend: long when the HMA(55) turns up, out (or short) when it turns down. Source: Alan Hull, "Hull Moving Average" (2005), alanhull.com.
"""
from __future__ import annotations

import math

from strategies._rules import RuleStrategy, wma

name = "hull_trend"


class Strategy(RuleStrategy):
    setup_name = "hull"
    DEFAULTS = {"hma_n": 55}

    def check(self):
        if self.p["hma_n"] < 4:
            raise ValueError("hma_n must be at least 4")

    def warmup(self):
        return self.p["hma_n"] + int(math.sqrt(self.p["hma_n"])) + 5

    def compute(self, candles):
        n = self.p["hma_n"]
        c = [float(x["close"]) for x in candles]
        half, full = wma(c, n // 2), wma(c, n)
        raw = [None if a is None or b is None else 2 * a - b for a, b in zip(half, full)]
        start = next((k for k, v in enumerate(raw) if v is not None), len(raw))
        tail = wma(raw[start:], int(math.sqrt(n)))
        return {"hma": [None] * start + tail}

    def _slope(self, ind, i):
        a, b = ind["hma"][i - 1], ind["hma"][i]
        return None if a is None or b is None else (1 if b > a else -1)

    def entry(self, candles, ind):
        now, before = self._slope(ind, -1), self._slope(ind, -2)
        if now == 1 and before == -1:
            return "long", "the Hull average turned up"
        if now == -1 and before == 1:
            return "short", "the Hull average turned down"
        return None

    def exit(self, candles, ind, side):
        now = self._slope(ind, -1)
        if (side == "long" and now == -1) or (side == "short" and now == 1):
            return "the Hull average turned against the trade"
        return None
