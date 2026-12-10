"""SMA-50 Daily Trend: same decisions as the source script, sized like a spot
buy in the labs, and refused by the demo bot's risk limits."""
import random

import pytest

from core import backtest_lab
from core.agent import Agent
from core.backtest import simulate
from core.paper_lab import PaperLab
from core.risk import RiskEngine
from core.settings import RiskConfig, Settings
from strategies.base import Action
from strategies.sma50_trend import Strategy

DAY = 86400
LIVE_RISK = {"max_stop_distance_pct": 50.0, "max_leverage": 1000, "max_daily_loss_pct": 99.0, "max_consecutive_losses": 3}


def bars(closes, end):
    """Daily candles that open at the previous close; the last one opens at `end`."""
    start = end - DAY * (len(closes) - 1)
    out = []
    for i, c in enumerate(closes):
        o = closes[i - 1] if i else c
        out.append({"time": start + DAY * i, "open": o, "high": max(o, c), "low": min(o, c), "close": c, "volume": 1})
    return out


def walk(n, seed=7):
    rng, price, out = random.Random(seed), 100.0, []
    for _ in range(n):
        price *= 1 + rng.gauss(0.0005, 0.03)
        out.append(price)
    return out


def request(**extra):
    return backtest_lab.validate({"symbol": "SOLUSD", "strategy": "sma50_trend", **extra},
                                 risk=LIVE_RISK, default_risk_pct=1.0)


def test_decisions_match_the_source_script():
    closes = walk(400)
    candles, strategy, holding = bars(closes, DAY * 20000), Strategy(), False
    for i in range(50, len(closes) + 1):
        want = closes[i - 1] > sum(closes[i - 50:i]) / 50  # the script's rule
        action = strategy.generate(candles[:i], "long" if holding else None).action
        assert action == (Action.HOLD if want == holding else Action.ENTER_LONG if want else Action.EXIT)
        holding = want
    assert strategy.generate(candles[:49], None).action == Action.HOLD


def test_backtest_return_matches_the_source_script(tmp_path):
    closes, fee = walk(700), 0.001
    eq, held, switches = 1.0, False, 0
    for i in range(300, len(closes)):  # the script's backtest loop
        want = closes[i - 1] > sum(closes[i - 50:i]) / 50
        if want != held:
            eq, held, switches = eq * (1 - fee), want, switches + 1
        if held:
            eq *= closes[i] / closes[i - 1]
    params = request(slippage_bps=0, equity=1_000_000)
    assert (params["resolution"], params["fee_bps"], params["full_balance"]) == ("1d", 10, True)
    agent = Agent(Settings(mode="PAPER", symbols=["SOLUSD"], resolution="1d", lookback=300, strategy_name="sma50_trend",
                           risk=backtest_lab.risk_config(params), ai_narrate=False, trade_log=str(tmp_path / "t.csv")),
                  client=backtest_lab._ReplayClient(0.001))
    report = simulate(agent, bars(closes, DAY * 20000), warmup=299, fee_bps=10, slippage_bps=0, bracket_owns_exit=True)
    assert report["rejected_entries"] == 0
    assert report["analytics"]["trades"] == (switches + 1) // 2
    # 0.5% of the balance stays in cash, so allow a small difference
    assert report["final_equity"] / 1_000_000 == pytest.approx(eq, rel=0.01)


def test_paper_test_buys_the_full_balance_and_sells_on_the_signal():
    import time
    today = int(time.time()) // DAY * DAY

    class Feed:
        closes = [100.0] * 60 + [110.0, 110.0]

        def get_product(self, symbol):
            return {"contract_value": 0.01}

        def get_candles(self, *args):
            return bars(self.closes, today)

    lab = PaperLab(client=Feed())
    lab.create(request(equity=3000))
    lab.cycle()
    test = lab.list()[0]
    assert test["position"]["size"] * 0.01 * 110 == pytest.approx(3000 * 0.995, rel=0.001)
    assert (test["position"]["sl"], test["position"]["tp"], test["risk_pct"]) == (None, None, 100)
    lab = PaperLab(client=lab.client)
    lab.load()
    Feed.closes = [100.0] * 60 + [110.0, 90.0, 90.0]  # yesterday closed below the average
    next(iter(lab.tests.values())).seen = None
    lab.cycle()
    test = lab.list()[0]
    assert test["position"] is None and test["trades"] == 1
    trade = lab.detail(test["id"])["history"][0]
    assert (trade["exit"], trade["r"], trade["sl"]) == (90, None, None)
    assert test["balance"] == pytest.approx(3000 - 3000 * 0.995 * (20 / 110 + 0.0012 * (1 + 90 / 110)), rel=0.001)


def test_demo_risk_limits_refuse_it():
    closes = [100.0] * 60 + [110.0]
    sig = Strategy().generate(bars(closes, DAY * 20000), None)
    widest = Agent.RISK_LIMITS["max_stop_distance_pct"][1]
    plan = RiskEngine(RiskConfig(max_stop_distance_pct=widest)).size_position(
        "long", 110.0, 0.11, stop_loss=sig.stop_loss, stop_only=True)
    assert not plan.ok and "stop distance" in plan.reject_reason
