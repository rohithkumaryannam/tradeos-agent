"""BMS Trend 30m: the BTC BMS entry (a rejection candle back at a three-candle zone) on 30-minute candles, taken only in the direction of the 4-hour trend and only when the stop is far enough away that costs stay small. The stop trails 4 x ATR behind the best price, so winners can run. No take-profit. Long and short.

Why not BTC BMS as it is: over three years its entries broke even before costs,
and its tight 5-minute stops then lost about half the risk of every trade to
fees and slippage (docs/strategy-research.md, 2026-12-15). min_stop_pct keeps
the round-trip cost at or under 15% of the risk.
"""
from __future__ import annotations

from strategies import btc_bms
from strategies._rules import RuleStrategy, ema
from strategies.base import Action

name = "bms_trend"

FOUR_HOURS = 4 * 3600


def trend_4h(candles):
    """1 (up), -1 (down) or 0 (neither): the side of its EMA200 the last
    completed 4h candle closed on, when its EMA50 is on that side too."""
    step = float(candles[1]["time"]) - float(candles[0]["time"])
    closes = [float(c["close"]) for c in candles if (float(c["time"]) + step) % FOUR_HOURS == 0]
    close, fast, slow = closes[-1], ema(closes, 50)[-1], ema(closes, 200)[-1]
    return 1 if min(close, fast) > slow else -1 if max(close, fast) < slow else 0


class Strategy(RuleStrategy):
    setup_name = "bms_trend"
    preferred_resolution = "30m"
    supported_resolutions = ("30m",)
    COMMON = {"shorts": True, "trail_atr": 4.0, "atr_period": 14}  # the zone places the stop, not the ATR
    DEFAULTS = {"min_stop_pct": 0.93}

    def warmup(self):
        return 400 * 8  # 4h candles the EMA200 needs to settle, in 30m candles

    def entry(self, candles, ind):
        signal = btc_bms.Strategy().generate(candles[-300:], None)
        if signal.stop_loss is None:
            return None
        side, direction = ("long", 1) if signal.action == Action.ENTER_LONG else ("short", -1)
        distance_pct = abs(ind["c"][-1] - signal.stop_loss) / ind["c"][-1] * 100
        if distance_pct <= self.p["min_stop_pct"] or trend_4h(candles) != direction:
            return None
        return side, f"{signal.reason}, with the 4h trend", signal.stop_loss
