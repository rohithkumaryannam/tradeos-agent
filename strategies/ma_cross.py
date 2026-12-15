"""Moving Average Crossover: long while the fast average is above the slow one, out (or short) when it crosses back; a 3 x ATR stop guards every trade. Source: Brock, Lakonishok and LeBaron, "Simple Technical Trading Rules" (Journal of Finance, 1992); Grayscale Research, "The Trend is Your Friend" (2023, 20/100-day on Bitcoin).

fast 1 means the price itself (the 'close above its N-day average' rule of
Faber, "A Quantitative Approach to Tactical Asset Allocation", 2007). 50/200
is the golden cross. use_ema switches simple averages to exponential ones.
"""
from __future__ import annotations

from strategies._rules import RuleStrategy, ema, fmt, sma

name = "ma_cross"


class Strategy(RuleStrategy):
    setup_name = "ma_cross"
    DEFAULTS = {"fast": 20, "slow": 100, "use_ema": False}

    def check(self):
        if not 1 <= self.p["fast"] < self.p["slow"] <= 400:
            raise ValueError("need 1 <= fast < slow <= 400")

    def warmup(self):
        return self.p["slow"] * (3 if self.p["use_ema"] else 1) + 2

    def compute(self, candles):
        avg = ema if self.p["use_ema"] else sma
        c = [float(x["close"]) for x in candles]
        return {"fast": c if self.p["fast"] == 1 else avg(c, self.p["fast"]), "slow": avg(c, self.p["slow"])}

    def _state(self, ind, i=-1):
        f, s = ind["fast"][i], ind["slow"][i]
        return None if f is None or s is None else ("long" if f > s else "short")

    def entry(self, candles, ind):
        state = self._state(ind)
        label = "close" if self.p["fast"] == 1 else f"{self.p['fast']} average"
        if state:
            return state, f"{label} {fmt(ind['fast'][-1])} is {'above' if state == 'long' else 'below'} the {self.p['slow']} average {fmt(ind['slow'][-1])}"
        return None

    def exit(self, candles, ind, side):
        state = self._state(ind)
        if state and state != side:
            return f"averages crossed against the {side}"
        return None
