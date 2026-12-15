"""Elder Impulse: goes long on the first green Impulse bar (EMA(13) rising and the MACD histogram rising), exits on the first red bar (both falling). Source: Alexander Elder, Come Into My Trading Room (2002).
"""
from __future__ import annotations

from strategies._rules import RuleStrategy, ema

name = "elder_impulse"


class Strategy(RuleStrategy):
    setup_name = "impulse"
    DEFAULTS = {"ema_n": 13}

    def warmup(self):
        return 120

    def compute(self, candles):
        c = [float(x["close"]) for x in candles]
        line = [a - b for a, b in zip(ema(c, 12), ema(c, 26))]
        hist = [a - b for a, b in zip(line, ema(line, 9))]
        e = ema(c, self.p["ema_n"])
        colour = [0] + [(1 if e[i] > e[i - 1] and hist[i] > hist[i - 1] else
                         -1 if e[i] < e[i - 1] and hist[i] < hist[i - 1] else 0)
                        for i in range(1, len(c))]
        return {"colour": colour}

    def entry(self, candles, ind):
        now, before = ind["colour"][-1], ind["colour"][-2]
        if now == 1 and before != 1:
            return "long", "Impulse turned green"
        if now == -1 and before != -1:
            return "short", "Impulse turned red"
        return None

    def exit(self, candles, ind, side):
        now = ind["colour"][-1]
        if (side == "long" and now == -1) or (side == "short" and now == 1):
            return "Impulse turned against the trade"
        return None
