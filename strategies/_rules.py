"""Shared plumbing for the published rule-based strategies (the 2026-12-15 research set).

Each strategy module subclasses RuleStrategy and supplies three things:
  - DEFAULTS: its parameters (the dashboard edits these)
  - compute(candles): its indicators, as lists aligned to the candles
  - entry(candles, ind) -> ("long" | "short", reason) or None; a third item is
    the stop price, for a rule that places its own (then drop stop_atr from COMMON)
  - exit(candles, ind, side) -> reason or None   (optional)
  - trail(candles, ind, position, i) -> stop price or None   (optional)

Every trade gets a stop `stop_atr` x ATR from the fill (no take-profit), so the
engine sizes it by the account's risk per trade. The stop can trail: by
`trail_atr` x ATR under the highest high since entry (Chandelier exit), and/or
by the strategy's own rule (channel, SAR, band...). It only ever tightens. A
strategy exit closes the trade at the next check even when an exchange
stop is resting (exit_with_bracket), as each source's rules say.

All signals use closed candles only. A live entry later than 15 minutes after
the signal candle closed is skipped, as in the backtest (next-open fill).
"""
from __future__ import annotations

import math

from strategies.base import Action, BaseStrategy, Signal

ENTRY_WINDOW_SECONDS = 15 * 60


# ── indicators (pure Python, aligned to input, None while warming up) ──
def col(candles, key):
    return [float(c[key]) for c in candles]


def ema(values, n):
    """pandas ewm(span=n, adjust=False): seeded with the first value."""
    out, mean, alpha = [], None, 2 / (n + 1)
    for v in values:
        if v is None:
            out.append(mean)
            continue
        mean = v if mean is None else mean + alpha * (v - mean)
        out.append(mean)
    return out


def rma(values, n):
    """Wilder's smoothing (ewm alpha=1/n), seeded with the first value."""
    out, mean, alpha = [], None, 1 / n
    for v in values:
        if v is None:
            out.append(mean)
            continue
        mean = v if mean is None else mean + alpha * (v - mean)
        out.append(mean)
    return out


def sma(values, n):
    out, total = [], 0.0
    for i, v in enumerate(values):
        total += v
        if i >= n:
            total -= values[i - n]
        out.append(total / n if i >= n - 1 else None)
    return out


def wma(values, n):
    """Linearly weighted average (newest weight n), sliding sums: O(len)."""
    weights = n * (n + 1) / 2
    out, total, weighted = [], 0.0, 0.0
    for i, v in enumerate(values):
        if i < n:
            total += v
            weighted += v * (i + 1)
            out.append(weighted / weights if i == n - 1 else None)
            continue
        weighted += n * v - total
        total += v - values[i - n]
        out.append(weighted / weights)
    return out


def stdev(values, n):
    """Population standard deviation over n values (Bollinger's definition)."""
    means = sma(values, n)
    out = []
    for i, m in enumerate(means):
        if m is None:
            out.append(None)
        else:
            window = values[i - n + 1:i + 1]
            out.append(math.sqrt(sum((v - m) ** 2 for v in window) / n))
    return out


def true_range(h, l, c):
    return [h[i] - l[i] if i == 0 else max(h[i] - l[i], abs(h[i] - c[i - 1]), abs(l[i] - c[i - 1]))
            for i in range(len(c))]


def atr(h, l, c, n=14):
    return rma(true_range(h, l, c), n)


def highest(values, n, i):
    """Highest of the n values ending at index i (inclusive); None if too early."""
    return max(values[i - n + 1:i + 1]) if i >= n - 1 else None


def lowest(values, n, i):
    return min(values[i - n + 1:i + 1]) if i >= n - 1 else None


def crossed_above(a, b, i=-1):
    """a crossed above b on bar i (a and b are lists or a list and a number)."""
    a0, a1 = a[i - 1], a[i]
    b0, b1 = (b[i - 1], b[i]) if isinstance(b, list) else (b, b)
    return None not in (a0, a1, b0, b1) and a0 <= b0 and a1 > b1


def crossed_below(a, b, i=-1):
    a0, a1 = a[i - 1], a[i]
    b0, b1 = (b[i - 1], b[i]) if isinstance(b, list) else (b, b)
    return None not in (a0, a1, b0, b1) and a0 >= b0 and a1 < b1


def fmt(x):
    return f"{x:.6g}"


# ── strategy plumbing ──
class RuleStrategy(BaseStrategy):
    closed_candles_only = True
    preferred_resolution = "1d"
    supported_resolutions = ("1h", "4h", "1d")
    DEFAULTS: dict = {}
    # every strategy shares these; DEFAULTS may override the values
    COMMON = {"shorts": False, "stop_atr": 3.0, "trail_atr": 0.0, "atr_period": 14}
    ZERO_OK = ("trail_atr",)  # numeric params allowed to be 0 (the rest must be positive)

    def __init__(self, **params):
        defaults = {**self.COMMON, **self.DEFAULTS}
        # the engine passes plumbing such as _symbol and _fetch_candles
        private = {k: v for k, v in params.items() if k.startswith("_")}
        params = {k: v for k, v in params.items() if not k.startswith("_")}
        unknown = set(params) - set(defaults)
        if unknown:
            raise ValueError(f"unknown params: {sorted(unknown)}")
        merged = {**defaults, **params}
        for key, default in defaults.items():
            value = merged[key]
            if isinstance(default, bool):
                merged[key] = bool(value)
            elif isinstance(default, (int, float)):
                if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
                    raise ValueError(f"{key} must be a number")
                if value < 0 or (value == 0 and key not in self.ZERO_OK):
                    raise ValueError(f"{key} must be positive")
                if isinstance(default, int) and not float(value).is_integer():
                    raise ValueError(f"{key} must be a whole number")
                merged[key] = int(value) if isinstance(default, int) else float(value)
        super().__init__(**merged, **private)
        self.p = merged
        self.check()
        self.required_candles = int(self.warmup()) + 2

    # ── subclass hooks ──
    def check(self):
        """Raise ValueError for parameter combinations that make no sense."""

    def warmup(self) -> int:
        return 60

    def compute(self, candles) -> dict:
        return {}

    def entry(self, candles, ind):
        raise NotImplementedError

    def exit(self, candles, ind, side):
        return None

    def trail(self, candles, ind, position, i):
        return None

    # ── engine interface ──
    def _indicators(self, candles):
        h, l, c = col(candles, "high"), col(candles, "low"), col(candles, "close")
        ind = {"h": h, "l": l, "c": c, "o": col(candles, "open"),
               "atr": atr(h, l, c, self.p["atr_period"])}
        ind.update(self.compute(candles) or {})
        return ind

    def generate(self, candles, position_side):
        if len(candles) < self.required_candles:
            return Signal(Action.HOLD, f"warming up: {len(candles)} of {self.required_candles} candles")
        ind = self._indicators(candles)
        if position_side is not None:
            why = self.exit(candles, ind, position_side)
            if why:
                return Signal(Action.EXIT, why, exit_with_bracket=True)
            return Signal(Action.HOLD, f"holding the {position_side} (stop-loss in place)")
        found = self.entry(candles, ind)
        if not found:
            return Signal(Action.HOLD, "no setup on the last closed candle")
        side, why, *level = found
        if side == "short" and not self.p["shorts"]:
            return Signal(Action.HOLD, f"{why} (short trades are off)")
        price, stamp = ind["c"][-1], float(candles[-1]["time"])
        direction = 1 if side == "long" else -1
        distance = direction * (price - level[0]) if level else self.p["stop_atr"] * ind["atr"][-1]
        if not (math.isfinite(distance) and 0 < distance < price):
            return Signal(Action.HOLD, "the stop price is invalid")
        seconds = stamp - float(candles[-2]["time"])
        return Signal(
            Action.ENTER_LONG if side == "long" else Action.ENTER_SHORT, why,
            stop_loss=price - direction * distance,
            trail={"setup": getattr(self, "setup_name", "rule"), "risk_per_unit": distance,
                   "signal_time": stamp},
            valid_until=stamp + seconds + ENTRY_WINDOW_SECONDS,
        )

    def trailing_stop(self, candles, position):
        """The tightest of: the initial stop, the Chandelier trail and the
        strategy's own trailing rule, replayed over every candle closed since
        the signal (so a restart loses nothing)."""
        if len(candles) < 3:
            return None
        side = position["side"]
        sign = 1 if side == "long" else -1
        stop = float(position["entry"]) - sign * float(position["risk_per_unit"])
        since = float(position["signal_time"])
        ind = self._indicators(candles)
        k = self.p["trail_atr"]
        extreme = float(position["entry"])
        for i, candle in enumerate(candles):
            if float(candle["time"]) <= since:
                continue
            if k > 0 and ind["atr"][i] is not None:
                if side == "long":
                    extreme = max(extreme, ind["h"][i])
                    stop = max(stop, extreme - k * ind["atr"][i])
                else:
                    extreme = min(extreme, ind["l"][i])
                    stop = min(stop, extreme + k * ind["atr"][i])
            own = self.trail(candles, ind, position, i)
            if own is not None and math.isfinite(own) and own > 0:
                stop = max(stop, own) if side == "long" else min(stop, own)
        return stop
