"""Two checks on the demo bot's per-coin strategies (its combo slots).

Health: is each strategy behaving like its own backtest? A year of its
backtest trades is resampled thousands of times to learn how long a losing
streak and how deep a drawdown (in R) are normal for as many trades as it has
made live. When the current streak or drawdown shows up in fewer than 3 in
1,000 of those runs, the slot is switched off for new entries; an open trade
keeps its exchange stop and trail. Switching it back on restarts the count.

Live vs backtest: replay the same days on the testnet prices the demo bot
itself saw, then pair each live trade with the replay's to show skipped
signals, extra trades, and how much worse live entries and exits filled.

Replays run in backtest_lab's low-priority, credential-free child process.
State lives in data/checks.json.
"""
from __future__ import annotations

import json
import logging
import math
import os
import random
import threading
import time
import zlib
from datetime import datetime, timezone
from pathlib import Path

from core import backtest_lab
from core.agent import _RES_SECONDS

log = logging.getLogger("tradeos.checks")

PATH = Path(__file__).resolve().parent.parent / "data" / "checks.json"
SIMS = 2000
# Unusual below 1 in 20 runs; switched off below 3 in 1,000. Measured by
# simulation over 40 live trades checked after each one: a healthy strategy
# is switched off by chance in about 1 in 100 such runs, and one whose win
# rate fell from 35% to 15% is caught in 58% of them (median: 27th trade).
WATCH_P, PAUSE_P = 0.05, 0.003
MIN_BASELINE_TRADES = 20               # fewer backtest trades than this: not judged
MIN_LIVE_TRADES_TO_PAUSE = 5
MAX_SIM_TRADES = 200                   # judge the latest 200 live trades at most
BASELINE_DAYS = 365
BASELINE_MAX_AGE = 7 * 86400
RETRY_AFTER = 30 * 60                  # a failed replay is retried after this
COMPARE_EVERY = 7 * 86400
REPLAY_FROM_MAX_DAYS = 90              # replay from the live start, but no further back
TICK_SECONDS = 60


def _iso(ts: float) -> str:
    return datetime.fromtimestamp(ts, timezone.utc).isoformat(timespec="seconds")


def _ts(value) -> float | None:
    try:
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    return (dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)).timestamp()


# ── health statistics ──
def losing_streak(wins) -> int:
    """Losses in a row at the end of the record."""
    count = 0
    for win in reversed(list(wins)):
        if win:
            break
        count += 1
    return count


def drawdowns(rs) -> tuple:
    """(current, worst) fall in R from the best point so far; starts at 0."""
    cum = peak = worst = 0.0
    for r in rs:
        cum += r or 0.0
        peak = max(peak, cum)
        worst = max(worst, peak - cum)
    return peak - cum, worst


def simulate(baseline, n: int, sims: int = SIMS, seed: int = 0) -> tuple:
    """Worst losing streak and worst drawdown (R) in each of `sims` runs of
    `n` trades drawn, with replacement, from the baseline's (r, win) pairs."""
    rng = random.Random(seed)
    pool = [(r or 0.0, bool(win)) for r, win in baseline]
    size = len(pool)
    streaks, dds = [], []
    for _ in range(sims):
        run = worst_run = 0
        cum = peak = worst = 0.0
        for _ in range(n):
            r, win = pool[int(rng.random() * size)]
            run = 0 if win else run + 1
            if run > worst_run:
                worst_run = run
            cum += r
            if cum > peak:
                peak = cum
            elif peak - cum > worst:
                worst = peak - cum
        streaks.append(worst_run)
        dds.append(worst)
    return streaks, dds


def _share(values, at_least) -> float:
    return sum(1 for v in values if v >= at_least - 1e-9) / len(values)


def _quantile(values, q):
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, int(q * len(ordered)))]


def _pct(p: float) -> str:
    return "less than 0.1%" if p < 0.001 else f"{p * 100:.1f}%"


def assess(baseline, live, *, seed: int = 0) -> dict:
    """Judge a live record (oldest first) against a baseline; both are lists
    of (r, win). The live streak and drawdown are compared with the WORST
    seen anywhere in simulated runs of the same length, so checking after
    every trade does not by itself make an alarm likely."""
    live = list(live)[-MAX_SIM_TRADES:]
    n = len(live)
    wins = [bool(w) for _, w in live]
    rs = [r or 0.0 for r, _ in live]
    streak = losing_streak(wins)
    dd_now, dd_worst = drawdowns(rs)
    out = {"trades": n, "wins": sum(wins), "total_r": round(sum(rs), 2), "streak": streak,
           "drawdown_r": round(dd_now, 2), "worst_drawdown_r": round(dd_worst, 2),
           "p_streak": None, "p_drawdown": None, "normal": None}
    if len(baseline) < MIN_BASELINE_TRADES:
        return {**out, "status": "learning",
                "reason": (f"Its backtest made only {len(baseline)} trades in a year, too few to know "
                           "what normal looks like, so it is not judged.")}
    if n == 0:
        return {**out, "status": "ok", "reason": "No closed trades yet."}
    streaks, dds = simulate(baseline, n, seed=seed)
    p_streak = _share(streaks, streak) if streak else 1.0
    p_dd = _share(dds, dd_now) if dd_now > 1e-9 else 1.0
    p = min(p_streak, p_dd)
    status = "broken" if p < PAUSE_P else "watch" if p < WATCH_P else "ok"
    if status == "ok":
        reason = f"Within its normal range for {n} trade{'s' if n != 1 else ''}."
    else:
        what = (f"{streak} losses in a row" if p_streak <= p_dd else f"A {dd_now:.1f}R drawdown")
        reason = (f"{what[0].upper()}{what[1:]} after {n} trades. In {SIMS:,} simulated runs of its "
                  f"backtest that happened {_pct(p)} of the time.")
    return {**out, "status": status, "reason": reason,
            "p_streak": round(p_streak, 4), "p_drawdown": round(p_dd, 4),
            "normal": {"streak": _quantile(streaks, 1 - WATCH_P),
                       "streak_limit": _quantile(streaks, 1 - PAUSE_P),
                       "drawdown_r": round(_quantile(dds, 1 - WATCH_P), 2),
                       "drawdown_limit_r": round(_quantile(dds, 1 - PAUSE_P), 2)}}


# ── live vs backtest ──
def _leg(t: dict, still_open: bool) -> dict:
    return {"entry_ts": t.get("entry_ts"), "side": t.get("side"), "entry": t.get("entry"),
            "exit_ts": None if still_open else t.get("exit_ts"),
            "exit": None if still_open else t.get("exit"),
            "r": None if still_open else t.get("r"),
            "reason": "open" if still_open else t.get("reason")}


def pair_trades(live, replayed, seconds: int) -> dict:
    """Pair each live trade with the replay's trade on the same side that
    entered within one candle of it. Costs are basis points of price,
    positive when live did worse. A replay trade the backtest closed only
    because the data ran out ("backtest end") counts as still open."""
    bt = [_leg(t, t.get("reason") == "backtest") for t in replayed]
    lv = [_leg(t, t.get("exit_ts") is None) for t in live]
    when = lambda leg: _ts(leg["entry_ts"]) or 0.0
    used, rows = set(), []
    for leg in sorted(lv, key=when):
        near = [i for i, b in enumerate(bt) if i not in used and b["side"] == leg["side"]
                and abs(when(b) - when(leg)) <= seconds]
        if not near:
            rows.append({"status": "extra", "live": leg, "backtest": None})
            continue
        i = min(near, key=lambda j: abs(when(bt[j]) - when(leg)))
        used.add(i)
        b, sign = bt[i], 1 if leg["side"] == "long" else -1
        row = {"status": "matched", "live": leg, "backtest": b, "exit_bps": None, "r_gap": None,
               "entry_bps": round(sign * (leg["entry"] - b["entry"]) / b["entry"] * 1e4, 1)}
        if leg["exit"] is not None and b["exit"] is not None:
            row["exit_bps"] = round(sign * (b["exit"] - leg["exit"]) / b["exit"] * 1e4, 1)
            if leg["r"] is not None and b["r"] is not None:
                row["r_gap"] = round(leg["r"] - b["r"], 2)
        rows.append(row)
    rows += [{"status": "missed", "live": None, "backtest": b} for i, b in enumerate(bt) if i not in used]
    rows.sort(key=lambda row: when(row["live"] or row["backtest"]))

    matched = [row for row in rows if row["status"] == "matched"]
    closed = [row for row in matched if row["exit_bps"] is not None]
    mean = lambda xs: round(sum(xs) / len(xs), 1) if xs else None
    summary = {
        "live": len(lv), "backtest": len(bt), "matched": len(matched),
        "missed": sum(row["status"] == "missed" for row in rows),
        "extra": sum(row["status"] == "extra" for row in rows),
        "entry_bps": mean([row["entry_bps"] for row in matched]),
        "exit_bps": mean([row["exit_bps"] for row in closed]),
        "r_live": round(sum(row["live"]["r"] or 0 for row in closed), 2),
        "r_backtest": round(sum(row["backtest"]["r"] or 0 for row in closed), 2),
    }
    return {"summary": summary, "rows": rows, "verdict": _verdict(summary)}


def _verdict(s: dict) -> str:
    if not s["live"] and not s["backtest"]:
        return "No trades on either side in this window."
    gaps = []
    if s["missed"]:
        gaps.append(f"the bot did not take {s['missed']} trade{'s' if s['missed'] != 1 else ''} the backtest took")
    if s["extra"]:
        gaps.append(f"it took {s['extra']} the backtest did not")
    text = ("Differences: " + "; ".join(gaps) + ".") if gaps else "Every trade matched the backtest."
    costs = [f"{what} filled {abs(s[key]) / 100:.2f}% {'worse' if s[key] > 0 else 'better'}"
             for key, what in (("entry_bps", "entries"), ("exit_bps", "exits"))
             if s[key] is not None and abs(s[key]) >= 0.5]
    if costs:
        text += " On average, " + " and ".join(costs) + " than the backtest."
    return text


# ── the service ──
class Checks:
    """Runs both checks in one background thread. `pause(tag, reason)` is
    the server's way of switching a slot off (it persists and audits it)."""

    def __init__(self, agent, pause, *, replay=None):
        self.agent, self._pause = agent, pause
        self._replay = replay or backtest_lab.run_blocking
        self._lock = threading.Lock()
        self._wake = threading.Event()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._compare_days: int | None = None
        self.busy = ""
        self.state = {"slots": {}, "compare": None}
        try:
            saved = json.loads(PATH.read_text())
            if isinstance(saved, dict) and isinstance(saved.get("slots"), dict):
                self.state = {"slots": saved["slots"], "compare": saved.get("compare")}
        except FileNotFoundError:
            pass
        except (OSError, ValueError):
            log.warning("checks state unreadable; starting fresh")

    # lifecycle
    def start(self):
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, name="strategy-checks", daemon=True)
        self._thread.start()

    def stop(self):
        self._stop.set()
        self._wake.set()

    def request_compare(self, days: int):
        self._compare_days = days
        self._wake.set()

    def _loop(self):
        while not self._stop.is_set():
            try:
                self.tick()
            except Exception:
                log.exception("strategy checks failed")
            self._wake.wait(TICK_SECONDS)
            self._wake.clear()

    def _save(self):
        with self._lock:
            text = json.dumps(self.state, default=str)
        PATH.parent.mkdir(parents=True, exist_ok=True)
        tmp = PATH.with_suffix(".tmp")
        tmp.write_text(text)
        os.replace(tmp, PATH)

    # one pass
    def tick(self, now: float | None = None):
        now = now or time.time()
        slots = self._slots()
        changed = False
        for slot in slots:
            changed |= self._track(slot, now)
        for slot in slots:
            if self._stop.is_set():
                return
            if self._watched(slot) and self._baseline_due(slot, now):
                self._build_baseline(slot, now)
                changed = True
        for slot in slots:
            changed |= self._check_health(slot, now)
        last = (self.state.get("compare") or {}).get("ran_at") or 0
        if self._compare_days or now - last >= COMPARE_EVERY:
            days, self._compare_days = self._compare_days or 7, None
            self.compare(days, now)
            changed = True
        if changed:
            self._save()

    def _slots(self) -> list:
        return [s for s in self.agent.slots() if len(s.get("symbols") or []) == 1 and s["name"] != "paused"]

    def _slot_state(self, tag: str) -> dict:
        with self._lock:
            return self.state["slots"].setdefault(tag, {})

    def _watched(self, slot) -> bool:
        return slot["enabled"] or bool(self._slot_state(slot["tag"]).get("paused"))

    def _feed(self, event: str, detail: str):
        try:
            with self.agent.lock:
                self.agent._feed(event, detail)
        except Exception:
            log.exception("could not post a checks event")

    def _track(self, slot, now) -> bool:
        """Start the live record when a slot is first seen or its strategy or
        settings change, and restart it when the user switches a paused slot
        back on."""
        tag, st = slot["tag"], self._slot_state(slot["tag"])
        fingerprint = json.dumps([slot["name"], slot.get("resolution"), slot["effective_params"]],
                                 sort_keys=True, default=str)
        if st.get("fingerprint") != fingerprint:
            first = "fingerprint" not in st
            with self._lock:
                st.update(fingerprint=fingerprint, health=None, paused=None,
                          since=(self.agent.s.journal_start or "") if first else _iso(now))
            return True
        if st.get("paused") and slot["enabled"]:
            with self._lock:
                st.update(paused=None, health=None, since=_iso(now))
            self._feed("strategy", f"[{slot['symbols'][0]}] health check: {tag} is back on; "
                                   "its live record restarts now")
            return True
        return False

    def _baseline_due(self, slot, now) -> bool:
        st = self._slot_state(slot["tag"])
        b = st.get("baseline") or {}
        if b.get("fingerprint") != st["fingerprint"]:
            return True
        if b.get("error"):
            return now - (b.get("failed_at") or 0) > RETRY_AFTER
        return now - (b.get("built_at") or 0) > BASELINE_MAX_AGE

    def _params(self, slot, *, days: int, equity: float, source: str | None) -> dict:
        raw = {"symbol": slot["symbols"][0], "strategy": slot["name"], "params": slot.get("params") or {},
               "resolution": slot.get("resolution"), "days": days, "equity": equity,
               "risk_pct": slot["risk_pct"], "bracket_owns_exit": True}
        params = backtest_lab.validate(raw, risk=self.agent.risk_settings(), default_risk_pct=slot["risk_pct"])
        return {**params, "source": source}

    def _build_baseline(self, slot, now):
        st, sym = self._slot_state(slot["tag"]), slot["symbols"][0]
        self.busy = f"Backtesting {sym} over the last year to learn what normal looks like"
        try:
            result = self._replay(self._params(slot, days=BASELINE_DAYS, equity=10_000, source=None))
            trades = [[t.get("r"), bool(t.get("win"))] for t in result.get("trades", [])
                      if t.get("reason") != "backtest"]
            baseline = {"fingerprint": st["fingerprint"], "built_at": now, "days": BASELINE_DAYS,
                        "trades": trades, "return_pct": result.get("return_pct"),
                        "max_drawdown_pct": result.get("max_drawdown_pct"), "error": None}
        except Exception as e:
            log.warning("health baseline for %s failed: %s", slot["tag"], e)
            baseline = {"fingerprint": st["fingerprint"], "built_at": None, "failed_at": now,
                        "trades": [], "error": str(e)[:200]}
        finally:
            self.busy = ""
        with self._lock:
            st.update(baseline=baseline, health=None)

    def _live(self, tag: str, start: float) -> list:
        return [t for t in list(self.agent.trades)
                if t.get("strategy") == tag and (_ts(t.get("entry_ts")) or 0) >= start]

    def _check_health(self, slot, now) -> bool:
        tag, st = slot["tag"], self._slot_state(slot["tag"])
        b = st.get("baseline") or {}
        if not b.get("built_at") or b.get("fingerprint") != st.get("fingerprint"):
            return False
        live = self._live(tag, _ts(st.get("since")) or 0)
        key = [len(live), b["built_at"], bool(slot["enabled"])]
        if (st.get("health") or {}).get("key") == key:
            return False
        health = assess([tuple(x) for x in b["trades"]], [(t.get("r"), bool(t.get("win"))) for t in live],
                        seed=zlib.crc32(f"{tag}:{len(live)}".encode()))
        health.update(key=key, checked_at=now, note=None)
        previous = (st.get("health") or {}).get("status")
        pause = (health["status"] == "broken" and slot["enabled"] and not st.get("paused")
                 and health["trades"] >= MIN_LIVE_TRADES_TO_PAUSE)
        if pause and not getattr(self.agent, "execution_enabled", False):
            health["note"] = "Not switched off: this server is on standby and does not place trades."
            pause = False
        if pause:
            try:
                self._pause(tag, health["reason"])
                with self._lock:
                    st["paused"] = {"at": now, "reason": health["reason"]}
            except Exception as e:
                log.exception("health check could not pause %s", tag)
                health["note"] = f"Could not switch it off: {e}"
        elif health["status"] in ("watch", "broken") and previous not in ("watch", "broken") and slot["enabled"]:
            self._feed("risk", f"[{slot['symbols'][0]}] health check: {tag} is having an unusual run. "
                               f"{health['reason']}")
        with self._lock:
            st["health"] = health
        return True

    def compare(self, days: int, now: float | None = None):
        """Replay each watched slot over the last `days` (from its live start
        if later) on testnet prices, and pair the trades."""
        now = now or time.time()
        report = {"ran_at": now, "days": days, "slots": {}}
        equity = max(100.0, float(getattr(self.agent.risk, "equity", 0) or 0))
        for slot in self._slots():
            tag, sym = slot["tag"], slot["symbols"][0]
            since = _ts(self._slot_state(tag).get("since")) or 0
            start = max(now - days * 86400, since)
            live = self._live(tag, start)
            trade = getattr(self.agent.markets.get(sym), "open_trade", None)
            if trade and trade.get("strategy") == tag and (_ts(trade.get("entry_ts")) or 0) >= start:
                live.append({**trade, "exit_ts": None})
            if not self._watched(slot) and not live:
                continue
            seconds = _RES_SECONDS.get(slot.get("resolution") or "", 900)
            # Replay from when the live record began, so the replay carries the
            # same open position into the window; at least 60 candles.
            replay_from = min(max(since, now - REPLAY_FROM_MAX_DAYS * 86400), start, now - 60 * seconds)
            entry = {"symbol": sym, "strategy": slot["name"], "resolution": slot.get("resolution"),
                     "from": start, "to": now}
            self.busy = f"Replaying {sym} on the prices the demo bot saw"
            try:
                result = self._replay(self._params(slot, days=min(365, max(1, math.ceil((now - replay_from) / 86400))),
                                                   equity=equity, source="testnet"))
                replayed = [t for t in result.get("trades", []) if (_ts(t.get("entry_ts")) or 0) >= start]
                report["slots"][tag] = {**entry, **pair_trades(live, replayed, seconds)}
            except Exception as e:
                log.warning("live vs backtest for %s failed: %s", tag, e)
                report["slots"][tag] = {**entry, "error": str(e)[:200]}
            finally:
                self.busy = ""
        with self._lock:
            self.state["compare"] = report

    # for the dashboard
    def summary(self) -> dict:
        with self._lock:
            state = json.loads(json.dumps(self.state, default=str))
        out = []
        for slot in self._slots():
            st = state["slots"].get(slot["tag"], {})
            b = st.get("baseline") or {}
            trades = b.get("trades") or []
            out.append({
                "tag": slot["tag"], "symbol": slot["symbols"][0], "strategy": slot["name"],
                "resolution": slot.get("resolution"), "enabled": slot["enabled"],
                "since": st.get("since"), "health": st.get("health"), "paused": st.get("paused"),
                "baseline": None if not b else {
                    "trades": len(trades), "days": b.get("days"), "built_at": b.get("built_at"),
                    "error": b.get("error"), "return_pct": b.get("return_pct"),
                    "win_rate": round(sum(1 for _, w in trades if w) / len(trades) * 100, 1) if trades else None,
                    "avg_r": round(sum(r or 0 for r, _ in trades) / len(trades), 2) if trades else None,
                },
            })
        return {"slots": out, "compare": state.get("compare"), "busy": self.busy,
                "rules": {"sims": SIMS, "watch": WATCH_P, "pause": PAUSE_P,
                          "min_live_trades": MIN_LIVE_TRADES_TO_PAUSE, "baseline_days": BASELINE_DAYS}}
