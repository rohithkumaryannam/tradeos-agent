"""Trend Combo 4H: Donchian Trend plus Trend Pullback on closed 4h candles, one trade per coin, trailing stop, no take-profit.

Entries (Donchian has priority):
  - donchian: close breaks above the prior 20-candle high while above EMA200.
    Long only. Stop and trail: 4 x ATR(14).
  - pullback: RSI(14) crosses back up through 40 with close > EMA200 and
    EMA50 > EMA200 (long), or down through 60 in the mirror trend (short).
    Stop and trail: 3 x ATR.

The initial stop sits `risk_per_unit` from the fill, and size is
equity x risk% / risk_per_unit. After each closed candle the stop trails the
highest high (long) or lowest low (short) since entry by k x current ATR, and
only ever tightens. Source backtest assumed: signal on the 4h close, fill at
the next open, 0.08% fee per side.

This is a dependency-free port of the author's pandas module; the indicator
maths matches pandas `ewm(adjust=False)` and `rolling().max().shift()`.
"""
from __future__ import annotations

from strategies.base import BaseStrategy, Signal, Action

name = "trend_combo_4h"

ATR_N, EMA_FAST, EMA_SLOW, RSI_N = 14, 50, 200, 14
DON_N, DON_K = 20, 4.0          # Donchian: 20-candle breakout, 4x ATR stop + trail, long only
PB_LONG, PB_SHORT, PB_K = 40, 60, 3.0   # Pullback: RSI cross 40 up / 60 down, 3x ATR stop + trail

CANDLE_SECONDS = 4 * 3600
# The backtest fills at the next candle's open. Live, an entry later than this
# after the signal candle closed is a different trade, so it is skipped.
ENTRY_WINDOW_SECONDS = 15 * 60


def _ewm(values, alpha):
    out, mean = [], None
    for v in values:
        if v is not None:
            mean = v if mean is None else (1 - alpha) * mean + alpha * v
        out.append(mean)
    return out


def indicators(candles):
    h = [float(c["high"]) for c in candles]
    l = [float(c["low"]) for c in candles]
    c = [float(c["close"]) for c in candles]
    n = len(c)
    tr = [h[i] - l[i] if i == 0 else
          max(h[i] - l[i], abs(h[i] - c[i - 1]), abs(l[i] - c[i - 1])) for i in range(n)]
    gain = _ewm([None if i == 0 else max(c[i] - c[i - 1], 0.0) for i in range(n)], 1 / RSI_N)
    loss = _ewm([None if i == 0 else max(c[i - 1] - c[i], 0.0) for i in range(n)], 1 / RSI_N)
    rsi = []
    for g, d in zip(gain, loss):
        if g is None or (g == 0 and d == 0):
            rsi.append(None)
        else:
            rsi.append(100.0 if d == 0 else 100 - 100 / (1 + g / d))
    return {
        "atr": _ewm(tr, 1 / ATR_N),
        "ema50": _ewm(c, 2 / (EMA_FAST + 1)),
        "ema200": _ewm(c, 2 / (EMA_SLOW + 1)),
        "rsi": rsi,
        # high of the 20 candles BEFORE this one
        "don_high": [max(h[i - DON_N:i]) if i >= DON_N else None for i in range(n)],
    }


def entry_signal(candles, ind=None):
    """Check the last closed candle for a new entry. Donchian has priority over Pullback."""
    if len(candles) < EMA_SLOW + 50:
        return None
    ind = indicators(candles) if ind is None else ind
    c, c1 = float(candles[-1]["close"]), float(candles[-2]["close"])
    atr, ema50, ema200 = ind["atr"][-1], ind["ema50"][-1], ind["ema200"][-1]
    rsi, rsi1 = ind["rsi"][-1], ind["rsi"][-2]
    # 1) Donchian Trend: close breaks above prior 20-candle high, above EMA200 (long only)
    if c > ind["don_high"][-1] and c1 <= ind["don_high"][-2] and c > ema200:
        return {"side": "long", "setup": "donchian", "risk_per_unit": DON_K * atr}
    # 2) Trend Pullback: RSI(14) crosses back through 40/60 inside a trend
    if rsi is None or rsi1 is None:
        return None
    if c > ema200 and ema50 > ema200 and rsi > PB_LONG and rsi1 <= PB_LONG:
        return {"side": "long", "setup": "pullback", "risk_per_unit": PB_K * atr}
    if c < ema200 and ema50 < ema200 and rsi < PB_SHORT and rsi1 >= PB_SHORT:
        return {"side": "short", "setup": "pullback", "risk_per_unit": PB_K * atr}
    return None


def on_fill(fill_price, action):
    """Turn an executed entry into the position dict the trail works from."""
    sgn = 1 if action["side"] == "long" else -1
    return {"side": action["side"], "setup": action["setup"], "entry": fill_price,
            "stop": fill_price - sgn * action["risk_per_unit"], "extreme": fill_price}


def trail_step(pos, candle, atr_now):
    """Advance one closed candle: highest high (long) / lowest low (short) since
    entry -/+ k x current ATR. The stop only ever tightens."""
    k = DON_K if pos["setup"] == "donchian" else PB_K
    if pos["side"] == "long":
        pos["extreme"] = max(pos["extreme"], float(candle["high"]))
        pos["stop"] = max(pos["stop"], pos["extreme"] - k * atr_now)
    else:
        pos["extreme"] = min(pos["extreme"], float(candle["low"]))
        pos["stop"] = min(pos["stop"], pos["extreme"] + k * atr_now)
    return pos


class Strategy(BaseStrategy):
    closed_candles_only = True
    preferred_resolution = "4h"
    supported_resolutions = ("4h",)
    required_candles = 300  # EMA200 warm-up

    def generate(self, candles, position_side):
        if position_side is not None:
            return Signal(Action.HOLD, "in position (trailing stop)")
        if len(candles) < self.required_candles:
            return Signal(Action.HOLD, "warming up")
        sig = entry_signal(candles)
        if sig is None:
            return Signal(Action.HOLD, "no setup")
        direction = 1 if sig["side"] == "long" else -1
        price, stamp = float(candles[-1]["close"]), float(candles[-1]["time"])
        return Signal(
            Action.ENTER_LONG if direction == 1 else Action.ENTER_SHORT,
            f"{sig['setup']} {sig['side']} on the 4h close",
            stop_loss=price - direction * sig["risk_per_unit"],
            trail={"setup": sig["setup"], "risk_per_unit": sig["risk_per_unit"],
                   "signal_time": stamp},
            valid_until=stamp + CANDLE_SECONDS + ENTRY_WINDOW_SECONDS,
        )

    def trailing_stop(self, candles, position):
        """Where the stop belongs now. Replays every candle closed since the
        signal, so a restart or an outage loses nothing."""
        if not candles:
            return None
        pos = on_fill(float(position["entry"]), position)
        atr = indicators(candles)["atr"]
        for i, candle in enumerate(candles):
            if float(candle["time"]) > float(position["signal_time"]):
                trail_step(pos, candle, atr[i])
        return pos["stop"]
