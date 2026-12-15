"""Heikin-Ashi Trend: the first bullish Heikin-Ashi candle with no lower shadow, above EMA(50), goes long; the first bearish Heikin-Ashi candle exits. Source: Dan Valcu, "Using the Heikin-Ashi Technique", Technical Analysis of Stocks & Commodities (February 2004).
"""
from __future__ import annotations

from strategies._rules import RuleStrategy, ema

name = "heikin_ashi_trend"


class Strategy(RuleStrategy):
    setup_name = "heikin_ashi"
    DEFAULTS = {"trend_n": 50}

    def warmup(self):
        return 3 * self.p["trend_n"]

    def compute(self, candles):
        o = [float(x["open"]) for x in candles]
        h = [float(x["high"]) for x in candles]
        l = [float(x["low"]) for x in candles]
        c = [float(x["close"]) for x in candles]
        hc = [(a + b + d + e) / 4 for a, b, d, e in zip(o, h, l, c)]
        ho = [o[0]]
        for i in range(1, len(c)):
            ho.append((ho[-1] + hc[i - 1]) / 2)
        hh = [max(a, b, d) for a, b, d in zip(h, ho, hc)]
        hl = [min(a, b, d) for a, b, d in zip(l, ho, hc)]
        return {"ho": ho, "hc": hc, "hh": hh, "hl": hl, "trend": ema(c, self.p["trend_n"])}

    def _bull(self, ind, i):
        return ind["hc"][i] > ind["ho"][i] and ind["hl"][i] >= min(ind["ho"][i], ind["hc"][i])

    def _bear(self, ind, i):
        return ind["hc"][i] < ind["ho"][i] and ind["hh"][i] <= max(ind["ho"][i], ind["hc"][i])

    def entry(self, candles, ind):
        close, trend = ind["c"][-1], ind["trend"][-1]
        if close > trend and self._bull(ind, -1) and ind["hc"][-2] <= ind["ho"][-2]:
            return "long", "first strong bullish Heikin-Ashi candle above the 50 average"
        if close < trend and self._bear(ind, -1) and ind["hc"][-2] >= ind["ho"][-2]:
            return "short", "first strong bearish Heikin-Ashi candle below the 50 average"
        return None

    def exit(self, candles, ind, side):
        if side == "long" and ind["hc"][-1] < ind["ho"][-1]:
            return "Heikin-Ashi candle turned bearish"
        if side == "short" and ind["hc"][-1] > ind["ho"][-1]:
            return "Heikin-Ashi candle turned bullish"
        return None
