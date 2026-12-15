"""Chandelier Breakout: a close at the highest close of the last 22 candles goes long; the stop trails 3 x ATR(22) under the highest high since entry (the Chandelier exit). Source: Chuck LeBeau and David Lucas, Technical Traders Guide to Computer Analysis of the Futures Markets (1992); Alexander Elder, Come Into My Trading Room (2002).
"""
from __future__ import annotations

from strategies._rules import RuleStrategy, fmt, highest, lowest

name = "chandelier_breakout"


class Strategy(RuleStrategy):
    setup_name = "chandelier"
    DEFAULTS = {"entry_n": 22, "stop_atr": 3.0, "trail_atr": 3.0, "atr_period": 22}

    def warmup(self):
        return self.p["entry_n"] + self.p["atr_period"] + 5

    def entry(self, candles, ind):
        n, i, close = self.p["entry_n"], len(candles) - 1, ind["c"][-1]
        top, bottom = highest(ind["c"], n, i - 1), lowest(ind["c"], n, i - 1)
        if close > top:
            return "long", f"close {fmt(close)} is the highest of the last {n + 1} candles"
        if close < bottom:
            return "short", f"close {fmt(close)} is the lowest of the last {n + 1} candles"
        return None
