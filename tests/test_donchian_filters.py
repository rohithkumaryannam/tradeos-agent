"""The two optional Donchian Breakout filters."""
from strategies.base import Action
from strategies.donchian_breakout import Strategy

M15 = 900


def candles(closes):
    """15m candles ending on a 4h boundary; the last one has a volume spike."""
    end = 14400 * 100_000
    out = []
    for i, c in enumerate(closes):
        o = closes[i - 1] if i else c
        out.append({"time": end - M15 * (len(closes) - i), "open": o, "high": max(o, c) + 1,
                    "low": min(o, c) - 1, "close": c, "volume": 50 if i == len(closes) - 1 else 10})
    return out


def run_to(start, end=1000, n=4200):
    """A steady run from `start` to `end`, a flat stretch, then a breakout up."""
    closes = [start + (end - start) * i / (n - 40) for i in range(n - 40)]
    return candles(closes + [end + (i % 2) for i in range(39)] + [end + 40])


def test_filters_are_off_by_default():
    s = Strategy(use_adx_filter=False)
    assert s.required_candles == 38
    assert s.generate(run_to(1300), None).action == Action.ENTER_LONG


def test_4h_trend_filter_only_takes_breakouts_with_the_trend():
    s = Strategy(use_adx_filter=False, with_4h_trend=True)
    assert s.required_candles == 3900
    assert s.generate(run_to(700), None).action == Action.ENTER_LONG
    assert "4h trend" in s.generate(run_to(1300), None).reason
    assert s.generate(run_to(700)[-3000:], None).reason == "warming up"


def test_closest_stop_skips_tight_trades():
    rising = run_to(700)
    assert Strategy(use_adx_filter=False, min_stop_pct=0.5).generate(rising, None).action == Action.ENTER_LONG
    assert "stop closer" in Strategy(use_adx_filter=False, min_stop_pct=5.0).generate(rising, None).reason
