"""Paper Lab: extra strategies on paper accounts, running beside the live bot.

Delta nets one position per coin, so a second strategy cannot share the demo
account. Each test here is its own one-coin PAPER Agent with its own balance,
position and journal. It reuses the live engine, so entries, sizing, trailing
stops and exits follow the same rules the demo account does.

Isolation from the live bot:
  - its own thread and its own Delta client, which has no API keys
  - every engine call runs inside db.offline(): brackets in Mongo are keyed by
    symbol, so a paper BTCUSD trade would otherwise overwrite the live one's
  - alerts and AI narration are off

Prices are Delta's real public market (as in the Backtest Lab), not the
testnet the demo account trades on. Fees and slippage are charged per fill;
funding and liquidation are not modelled. State lives in data/paper_lab.json.

data/paper_presets.json lists researched setups (see docs/strategy-research.md)
in tiers: profit factor 3+ first, then a faster tier that trades more often.
The dashboard adds a tier in one go; a preset already running is skipped.
"""
from __future__ import annotations

import json
import logging
import math
import os
import threading
import time
import uuid
from dataclasses import asdict
from pathlib import Path

from core import db
from core.agent import Agent, _RES_SECONDS, strategy_meta
from core.backtest_lab import PUBLIC_API, risk_config
from core.broker import PaperBroker, Position
from core.delta_client import DeltaClient, DeltaError
from core.settings import Settings
from strategies.loader import load_strategy

log = logging.getLogger("tradeos.paper_lab")

PATH = Path(__file__).resolve().parent.parent / "data" / "paper_lab.json"
PRESETS = PATH.with_name("paper_presets.json")
POLL_SECONDS = 5  # Delta public API allows far more; one call per coin and timeframe in use, shared by its tests
# Tests on the same coin and timeframe share one candle download per cycle, so
# the cycle grows with the coins and timeframes in use, not with the tests.
# Hourly and slower candles are downloaded again at most every 30 s: the stop
# is still checked against the candle's high and low, at most 30 s later.
SLOW_CANDLE_SECONDS = 30
MAX_TESTS = 200
CONFIG_KEYS = ("symbol", "strategy", "params", "resolution", "risk_pct", "equity",
               "fee_bps", "slippage_bps", "bracket_owns_exit", "full_balance", "risk")


class MarketDataDown(ValueError):
    """Delta's public market data did not answer."""


class LabClient(DeltaClient):
    """Keyless public market data, shared by tests on the same candles."""

    def __init__(self):
        super().__init__(base_url=PUBLIC_API)
        self.session.proxies = {}  # the fixed-IP proxy is for the signed account
        self._cache: dict = {}
        self._products: dict = {}
        self._cycle = 0

    def new_cycle(self):
        """Candles fetched from here on are shared by every test until the next cycle."""
        self._cycle += 1

    def get_candles(self, symbol, resolution, start, end):
        key = (symbol, resolution, end - start)
        hit = self._cache.get(key)
        fresh = SLOW_CANDLE_SECONDS if _RES_SECONDS.get(resolution, 0) >= 3600 else POLL_SECONDS / 2
        if hit and (hit[2] == self._cycle or time.monotonic() - hit[0] < fresh):
            return hit[1]
        candles = super().get_candles(symbol, resolution, start, end)
        self._cache[key] = (time.monotonic(), candles, self._cycle)
        return candles

    def get_product(self, symbol):
        hit = self._products.get(symbol)
        if hit and time.monotonic() - hit[0] < 3600:
            return hit[1]
        product = super().get_product(symbol)
        self._products[symbol] = (time.monotonic(), product)
        return product

    def load_products(self):
        """Cache every live perpetual in one request, before adding many tests."""
        now = time.monotonic()
        for product in self.get_products():
            if isinstance(product, dict) and product.get("symbol"):
                self._products[product["symbol"]] = (now, product)

    def _request(self, method, path, params=None, body=None, signed=False):
        if signed or method != "GET":
            raise DeltaError("the paper lab never sends orders or account requests")
        return super()._request(method, path, params, body)


class LabBroker(PaperBroker):
    live_exits = True

    def open(self, plan):
        position = super().open(plan)
        # Live, a confirmed Delta bracket owns the exit and the engine ignores
        # most strategy exits. Behave the same unless the test opted out.
        position.bracket_confirmed = self.live_exits
        return position


class PaperTest(Agent):
    """One strategy on one coin with its own paper account."""

    def __init__(self, test_id: str, config: dict, client, created_at: float, label: str = ""):
        self.id, self.config, self.created_at, self.label = test_id, config, created_at, label
        self.seen: float | None = None  # newest candle already processed
        strategy = load_strategy(config["strategy"], config["params"])
        required = int(getattr(strategy, "required_candles", 50) or 50)
        super().__init__(Settings(
            mode="PAPER", symbols=[config["symbol"]], resolution=config["resolution"],
            lookback=max(300, required + 5), poll_seconds=POLL_SECONDS,
            strategy_name=config["strategy"], strategy_params=config["params"],
            risk=risk_config(config),
            # paper_lab.json is the only record; the engine's CSV log is not needed
            ai_narrate=False, trade_log=os.devnull), client=client)
        self.tlog.mirror = False

    @property
    def market(self):
        return next(iter(self.markets.values()))

    def _build_broker(self, m):
        value = self.config["contract_value"]
        m.broker = LabBroker(lambda price: value * price,
                             fee_bps=self.config["fee_bps"] + self.config["slippage_bps"])
        m.broker.live_exits = self.config["bracket_owns_exit"]

    def _mk_trade(self, *args):
        trade = super()._mk_trade(*args)
        # a full-balance trade has no real stop, so R means nothing
        return {**trade, "r": None, "sl": None} if self.config["full_balance"] else trade

    def _feed(self, event, detail):
        self.recent = [{"t": self._now(), "event": event, "detail": detail}, *self.recent][:30]

    def evaluate(self):
        with self.lock:
            try:
                self._catch_up()
            except DeltaError:
                pass  # the normal cycle below reports it
            out = super().evaluate()
            if self.market.last_candles and not self.market.last_error:
                self.seen = float(self.market.last_candles[-1]["time"])
            return out

    def _catch_up(self):
        """The engine only checks the newest candle. Replay any that closed
        since the last poll, so a restart cannot skip over a stop or target."""
        m = self.market
        if self.seen is None or m.broker.position is None:
            return
        candles = self.fetch_candles(m.symbol)
        for i, candle in enumerate(candles[:-1]):
            stamp = float(candle["time"])
            if stamp < self.seen or (m.last_entry_candle is not None and stamp <= m.last_entry_candle):
                continue
            hit = m.broker.check_bracket(candle)
            if hit:
                self._do_exit(m, hit[1], hit[2])
                return
            if i < len(candles) - 2:  # the cycle itself trails on the newest close
                stop = self._trail_target(m, candles[:i + 1])
                if stop is not None:
                    m.broker.update_stop(stop)

    # ── persistence ──
    def dump(self) -> dict:
        m = self.market
        return {"id": self.id, "label": self.label, "created_at": self.created_at,
                "config": self.config, "paused": self.entries_paused,
                "equity": self.risk.equity, "seen": self.seen,
                "position": asdict(m.broker.position) if m.broker.position else None,
                "trail": m.trail, "open_trade": m.open_trade,
                "last_entry_candle": m.last_entry_candle, "trades": list(self.trades)}

    @classmethod
    def restore(cls, row: dict, client) -> "PaperTest":
        test = cls(row["id"], row["config"], client, row["created_at"], row.get("label", ""))
        m = test.market
        test.entries_paused = bool(row["paused"])
        test.seen = row["seen"]
        test.trades = list(row["trades"])
        test.risk.equity = float(row["equity"])
        test._restore_today_pnl()
        m.broker.position = Position(**row["position"]) if row["position"] else None
        m.trail, m.open_trade = row["trail"], row["open_trade"]
        m.last_entry_candle = row["last_entry_candle"]
        return test

    # ── dashboard ──
    def summary(self) -> dict:
        """Reads without the lock, so a slow exchange never blocks the page."""
        m, pos, trades = self.market, self.market.broker.position, list(self.trades)
        price = float(m.last_candles[-1]["close"]) if m.last_candles else None
        start, equity = self.config["equity"], self.risk.equity
        units = pos.notional / pos.entry if pos else 0
        unrealized = ((price - pos.entry) * units * (1 if pos.side == "long" else -1)
                      if pos and price else 0.0)
        balance = peak = start
        drawdown = 0.0
        curve = []
        for trade in trades:
            balance += trade["pnl"]
            curve.append([trade["exit_ts"], round(balance / start * 100 - 100, 3)])
            peak = max(peak, balance)
            drawdown = max(drawdown, (peak - balance) / peak * 100)
        wins = [t["pnl"] for t in trades if t["win"]]
        losses = -sum(t["pnl"] for t in trades if not t["win"])
        return {
            "id": self.id, "label": self.label, "created_at": self.created_at,
            **{k: self.config[k] for k in CONFIG_KEYS if k != "risk"},
            "resolution": self.s.resolution, "paused": self.entries_paused,
            "balance": round(equity, 2), "unrealized": round(unrealized, 2),
            "return_pct": round((equity + unrealized) / start * 100 - 100, 3),
            "max_drawdown_pct": round(drawdown, 2),
            "trades": len(trades), "wins": len(wins),
            "win_rate": round(len(wins) / len(trades) * 100, 1) if trades else None,
            "profit_factor": round(sum(wins) / losses, 2) if losses else None,
            "price": price, "error": m.last_error, "status": m.last_outcome.detail,
            "last_cycle": self.last_cycle_at, "curve": curve[-500:],
            "position": None if not pos else {
                "side": pos.side, "entry": pos.entry, "size": pos.size,
                "sl": None if self.config["full_balance"] else pos.stop_loss, "tp": pos.take_profit,
                "entry_ts": (m.open_trade or {}).get("entry_ts")},
        }


class PaperLab:
    def __init__(self, client=None):
        self.client = client or LabClient()
        self.tests: dict[str, PaperTest] = {}
        self._unloadable: list[dict] = []  # kept on disk, e.g. strategy file removed
        self._lock = threading.Lock()      # guards self.tests and the file
        self._saved = None
        self._stop = threading.Event()

    # ── lifecycle ──
    def load(self):
        try:
            rows = json.loads(PATH.read_text())
        except FileNotFoundError:
            return
        except ValueError:
            os.replace(PATH, PATH.with_suffix(".bad"))
            log.error("unreadable paper lab file moved to %s", PATH.with_suffix(".bad"))
            return
        with db.offline(), self._lock:
            self.tests, self._unloadable = {}, []
            for row in rows:
                try:
                    self.tests[row["id"]] = PaperTest.restore(row, self.client)
                except Exception as e:
                    log.warning("paper test %s could not be restored: %s", row.get("id"), e)
                    self._unloadable.append(row)

    def start(self):
        self.load()
        self._stop = threading.Event()
        threading.Thread(target=self._loop, args=(self._stop,), daemon=True, name="paper-lab").start()

    def stop(self):
        self._stop.set()

    def _loop(self, stop):
        while not stop.is_set():
            self.cycle(stop)
            stop.wait(POLL_SECONDS)

    def cycle(self, stop=None):
        getattr(self.client, "new_cycle", lambda: None)()
        for test in list(self.tests.values()):
            if stop is not None and stop.is_set():
                return
            try:
                with db.offline():
                    test.evaluate()
                self._save()
            except Exception:
                log.exception("paper test %s failed", test.id)

    def _save(self):
        with self._lock:
            rows = self._unloadable[:]
            for test in self.tests.values():
                with test.lock:
                    rows.append(test.dump())
            text = json.dumps(rows)
            if text == self._saved:
                return
            PATH.parent.mkdir(parents=True, exist_ok=True)
            tmp = PATH.with_suffix(".tmp")
            tmp.write_text(text)
            os.replace(tmp, PATH)
            self._saved = text

    # ── dashboard actions ──
    def _get(self, test_id: str) -> PaperTest:
        test = self.tests.get(test_id)
        if test is None:
            raise KeyError("unknown paper test")
        return test

    def create(self, params: dict) -> dict:
        """`params` comes from backtest_lab.validate()."""
        config = {k: params[k] for k in CONFIG_KEYS}
        try:
            value = float(self.client.get_product(config["symbol"]).get("contract_value") or 0)
        except DeltaError as e:
            log.warning("paper test not created: %s", e)
            raise MarketDataDown("Delta's market data is not answering right now; try again in a minute")
        if not math.isfinite(value) or value <= 0:
            raise ValueError(f"{config['symbol']} is not available on Delta's live market")
        config["contract_value"] = value
        with db.offline():
            test = PaperTest(uuid.uuid4().hex[:10], config, self.client, time.time(), params["label"])
        with self._lock:
            if len(self.tests) >= MAX_TESTS:
                raise ValueError(f"{MAX_TESTS} paper tests is the limit; delete one first")
            self.tests[test.id] = test
        self._save()
        return test.summary()

    def action(self, test_id: str, action: str) -> dict:
        test = self._get(test_id)
        with db.offline():
            if action in ("pause", "resume"):
                test.pause_entries(action == "pause")
            elif action == "close":
                with test.lock:
                    if test.market.broker.position is None:
                        raise ValueError("no open paper trade")
                    issue = test._data_issue(test.market)
                    if issue:
                        raise ValueError(f"no current price yet: {issue}")
                    test.force_close()
            else:
                raise ValueError("unknown action")
        self._save()
        return test.summary()

    def delete(self, test_id: str) -> dict:
        with self._lock:
            summary = self._get(test_id).summary()
            del self.tests[test_id]
        self._save()
        return summary

    def list(self) -> list[dict]:
        return [t.summary() for t in list(self.tests.values())]

    def detail(self, test_id: str) -> dict:
        test = self._get(test_id)
        return {**test.summary(), "history": test.trades[-500:], "feed": test.recent}

    # ── researched presets ──
    @staticmethod
    def _same_setup(config: dict) -> tuple:
        """Two tests run the same setup when coin, timeframe, strategy and its
        effective parameters (defaults filled in) all match."""
        try:
            defaults = strategy_meta(config["strategy"])["defaults"]
        except Exception:
            defaults = {}
        params = {**defaults, **config["params"]}
        return (config["symbol"], config["resolution"], config["strategy"],
                json.dumps(params, sort_keys=True, default=str))

    def presets(self) -> list[dict]:
        """The researched presets, each marked `running` if a test already runs it."""
        running = {self._same_setup(t.config) for t in list(self.tests.values())}
        out = []
        for preset in load_presets():
            config = {k: preset[k] for k in ("symbol", "resolution", "strategy", "params")}
            out.append({**preset, "running": self._same_setup(config) in running})
        return out

    def add_presets(self, requests: list[dict]) -> dict:
        """Start a test for every validated preset request (backtest_lab.validate
        output) that is not running yet, up to the test limit. Products come in
        one request; a coin whose market data fails is not asked again."""
        try:
            getattr(self.client, "load_products", lambda: None)()
        except DeltaError as e:
            log.warning("paper presets: no product list (%s); asking per coin", e)
        running = {self._same_setup(t.config) for t in list(self.tests.values())}
        added, skipped, no_room, failed, down = [], 0, 0, [], {}
        for params in requests:
            key, symbol = self._same_setup(params), params["symbol"]
            if key in running:
                skipped += 1
                continue
            if len(self.tests) >= MAX_TESTS:
                no_room += 1
                continue
            try:
                if symbol in down:
                    raise down[symbol]
                added.append(self.create(params))
            except ValueError as e:
                if isinstance(e, MarketDataDown):
                    down[symbol] = e
                failed.append({"label": params.get("label"), "symbol": symbol, "error": str(e)})
                continue
            running.add(key)
        return {"added": added, "already_running": skipped, "no_room": no_room, "failed": failed}


def presets_doc() -> dict:
    """data/paper_presets.json: the presets (each in a tier), how many
    backtests they were picked from (`tested`) and, per tier, its pass rule
    and how often it trades together with the tiers above it (`tiers`)."""
    try:
        doc = json.loads(PRESETS.read_text())
        if isinstance(doc, dict) and isinstance(doc.get("presets"), list):
            return doc
    except (OSError, ValueError):
        pass
    log.warning("paper presets unreadable: %s", PRESETS)
    return {"presets": []}


def load_presets() -> list[dict]:
    return list(presets_doc()["presets"])
