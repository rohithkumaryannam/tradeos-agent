"""Crash Rebound: buys after the price falls 10% or more over 5 candles and sells 5 candles later. Source: QuantifiedStrategies, "Bitcoin Crash Strategy" (rate-of-change crash entries with an N-day exit); De Bondt and Thaler, "Does the Stock Market Overreact?" (Journal of Finance, 1985).

Long only by design: it buys panics. The 4 x ATR stop is a disaster guard.
"""
from __future__ import annotations

from strategies._rules import RuleStrategy, fmt

name = "crash_rebound"


class Strategy(RuleStrategy):
    setup_name = "crash"
    DEFAULTS = {"lookback_n": 5, "drop_pct": 10.0, "hold": 5, "stop_atr": 4.0}

    def warmup(self):
        return self.p["lookback_n"] + self.p["hold"] + 20

    def _drop(self, ind, i):
        return (ind["c"][i] / ind["c"][i - self.p["lookback_n"]] - 1) * 100

    def entry(self, candles, ind):
        d = self._drop(ind, -1)
        if d <= -self.p["drop_pct"]:
            return "long", f"price fell {fmt(-d)}% over {self.p['lookback_n']} candles"
        return None

    def exit(self, candles, ind, side):
        recent = any(self._drop(ind, -1 - k) <= -self.p["drop_pct"] for k in range(1, self.p["hold"]))
        return None if recent else f"held {self.p['hold']} candles after the last crash signal"
