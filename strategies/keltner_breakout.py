"""Keltner Channel Breakout: a close above EMA(20) + 2 x ATR(10) goes long, a close back under the EMA(20) middle exits. Source: Chester Keltner, How to Make Money in Commodities (1960), in the ATR form Linda Bradford Raschke popularised.
"""
from __future__ import annotations

from strategies._rules import RuleStrategy, atr, ema, fmt

name = "keltner_breakout"


class Strategy(RuleStrategy):
    setup_name = "keltner"
    DEFAULTS = {"ema_n": 20, "band_atr": 2.0, "band_atr_n": 10}

    def warmup(self):
        return 3 * self.p["ema_n"] + self.p["band_atr_n"]

    def compute(self, candles):
        c = [float(x["close"]) for x in candles]
        h = [float(x["high"]) for x in candles]
        l = [float(x["low"]) for x in candles]
        mid, width = ema(c, self.p["ema_n"]), atr(h, l, c, self.p["band_atr_n"])
        k = self.p["band_atr"]
        return {"mid": mid, "up": [m + k * w for m, w in zip(mid, width)],
                "dn": [m - k * w for m, w in zip(mid, width)]}

    def entry(self, candles, ind):
        close = ind["c"][-1]
        if close > ind["up"][-1]:
            return "long", f"close {fmt(close)} is above the upper Keltner band {fmt(ind['up'][-1])}"
        if close < ind["dn"][-1]:
            return "short", f"close {fmt(close)} is below the lower Keltner band {fmt(ind['dn'][-1])}"
        return None

    def exit(self, candles, ind, side):
        close, mid = ind["c"][-1], ind["mid"][-1]
        if (side == "long" and close < mid) or (side == "short" and close > mid):
            return f"close {fmt(close)} crossed the Keltner middle {fmt(mid)}"
        return None
