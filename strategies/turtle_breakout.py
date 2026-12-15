"""Turtle Breakout: a close above the highest high of the last 20 candles goes long (55 for System 2), the stop starts 2 x ATR(20) away and follows the lowest low of the last 10 candles (20 for System 2). Source: Curtis Faith, Way of the Turtle (2007), the rules Richard Dennis taught the Turtles in 1983.

Short trades (a close below the 20-candle low) are optional. The original
traders entered on the intraday touch; here the signal is the candle close and
the fill is the next open, like every strategy in this engine.
"""
from __future__ import annotations

from strategies._rules import RuleStrategy, fmt, highest, lowest

name = "turtle_breakout"


class Strategy(RuleStrategy):
    setup_name = "turtle"
    DEFAULTS = {"entry_n": 20, "exit_n": 10, "stop_atr": 2.0, "atr_period": 20}

    def check(self):
        if not 2 <= self.p["exit_n"] <= 250 or not 2 <= self.p["entry_n"] <= 250:
            raise ValueError("entry_n and exit_n must be between 2 and 250")

    def warmup(self):
        return max(self.p["entry_n"], self.p["exit_n"]) + self.p["atr_period"] + 2

    def entry(self, candles, ind):
        n, i = self.p["entry_n"], len(candles) - 1
        top, bottom, close = highest(ind["h"], n, i - 1), lowest(ind["l"], n, i - 1), ind["c"][-1]
        if close > top:
            return "long", f"close {fmt(close)} broke the {n}-candle high {fmt(top)}"
        if close < bottom:
            return "short", f"close {fmt(close)} broke the {n}-candle low {fmt(bottom)}"
        return None

    def trail(self, candles, ind, position, i):
        n = self.p["exit_n"]
        return lowest(ind["l"], n, i) if position["side"] == "long" else highest(ind["h"], n, i)
