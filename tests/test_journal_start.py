"""`journal_start` hides older trades from the journal without deleting them."""
import csv

from core.agent import Agent
from core.settings import Settings
from core.trade_log import FIELDS


def _row(ts, event, price, pnl="", symbol="BTCUSD"):
    return {"ts": ts, "event": event, "side": "long", "price": price, "size": "1",
            "sl": "90", "pnl": pnl, "symbol": symbol}


def test_only_trades_opened_after_the_start_are_shown(tmp_path):
    path = tmp_path / "trades.csv"
    rows = [
        _row("2026-01-01T00:00:00+00:00", "ENTRY", "100"),
        _row("2026-01-01T04:00:00+00:00", "EXIT", "110", "1.0"),
        # opened before the start, closed after it: still old
        _row("2026-01-31T20:00:00+00:00", "ENTRY", "100"),
        _row("2026-02-02T00:00:00+00:00", "EXIT", "110", "2.0"),
        _row("2026-02-03T00:00:00+00:00", "ENTRY", "100"),
        _row("2026-02-03T04:00:00+00:00", "EXIT", "105", "0.5"),
    ]
    with open(path, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)

    agent = Agent.__new__(Agent)
    agent.s = Settings.load()
    agent.s.trade_log, agent.s.journal_start = str(path), "2026-02-01T00:00:00+00:00"
    agent.client, agent.markets = object(), {}
    agent.trades, agent.trade_history_limit = [], 100
    agent._load_trades_from_log()

    assert [t["pnl"] for t in agent.trades] == [0.5]
    assert len(path.read_text().splitlines()) == len(rows) + 1  # nothing removed
