import { html, useState, useEffect, useRef } from "../lib/preact.js";
import { Button, Card, Stat, Badge, Select, Field, NumberInput, Toggle, Empty, Callout, SideChip, Pnl, CoinIcon, confirmDialog, cx } from "../lib/ui.js";
import { useStore, act, slotFor, store, refreshTrades, toast } from "../lib/store.js";
import { api, fmtUsd, fmtPct, fmtPrice, fmtDur, fmtTime, isNum, tone, strategyLabel, timeAgo, paramInfo, sameValue } from "../lib/util.js";
import { AreaChart, CompareChart } from "../lib/charts.js";
import { cumulativePnl, applyToDemo } from "../lib/widgets.js";
import { ParamFields } from "./backtest.js";

const LAB = "/api/paper-lab";

/** "Demo copy", plus whatever differs from the demo bot's slot. */
function copyLabel(src, now) {
  const changed = [];
  if (now.strategy !== src.name) changed.push(strategyLabel(now.strategy));
  if (now.symbol !== src.symbols[0]) changed.push(now.symbol);
  if (now.resolution !== src.resolution) changed.push(now.resolution);
  if (!sameValue(now.risk, src.risk_pct)) changed.push(`${now.risk}% risk`);
  for (const [k, v] of Object.entries(now.params)) if (!sameValue(v, src.effective_params?.[k])) changed.push(`${paramInfo(k).label} ${v}`);
  return (changed.length ? "Demo copy · " + changed.join(", ") : "Demo copy").slice(0, 60);
}

function NewTest({ onCreated, full, copyTag }) {
  const st = useStore();
  const catalog = (st.catalog || []).filter((c) => !["combo", "paused"].includes(c.name));
  const symbols = Object.keys(st.snap?.markets || {});
  const slots = (st.snap?.slots || []).filter((x) => x.symbols?.length === 1 && x.name !== "paused");
  const [copy, setCopy] = useState("");
  const [symbol, setSymbol] = useState("");
  const [strategy, setStrategy] = useState("");
  const [tf, setTf] = useState("");
  const [vals, setVals] = useState({});
  const [risk, setRisk] = useState(1);
  const [equity, setEquity] = useState(10000);
  const [liveExits, setLiveExits] = useState(true);
  const [busy, setBusy] = useState(false);
  const sym = symbol || symbols[0] || "";
  const strat = strategy || catalog[0]?.name || "";
  const meta = catalog.find((c) => c.name === strat);
  const resolutions = meta?.resolutions || [meta?.resolution || "15m"];
  const source = slots.find((x) => x.tag === copy);
  // A copied slot's own settings, while its strategy is the one picked.
  useEffect(() => {
    const src = source?.name === strat ? source : null;
    setVals({ ...(meta?.params || {}), ...(src?.effective_params || {}) });
    setTf(src?.resolution || "");
  }, [strat, copy, meta ? 1 : 0]);
  const pick = (tag) => {
    const src = slots.find((x) => x.tag === tag);
    setCopy(src ? tag : "");
    if (!src) return;
    setStrategy(src.name); setSymbol(src.symbols[0]); setRisk(src.risk_pct); setLiveExits(true);
  };
  const copied = useRef(false);
  useEffect(() => { if (copyTag && slots.length && !copied.current) { copied.current = true; pick(copyTag); } }, [copyTag, slots.length]);

  const create = async () => {
    const params = Object.fromEntries(Object.entries(meta.params || {}).map(([k, d]) => {
      const v = vals[k] ?? d;
      return [k, typeof d === "number" ? Number(v) : v];
    }));
    const label = source ? copyLabel(source, { strategy: strat, symbol: sym, resolution: tf || meta.resolution, risk: Number(risk), params }) : "";
    setBusy(true);
    const r = await act(() => api(LAB, { method: "POST", body: { symbol: sym, strategy: strat, params, resolution: tf || undefined,
      risk_pct: Number(risk), equity: Number(equity), bracket_owns_exit: liveExits, label } }),
      { ok: `${strategyLabel(strat)} is now paper trading ${sym}`, fail: "Couldn't start the paper test", refresh: false });
    setBusy(false);
    if (r?.test) onCreated(r.test.id);
  };

  return html`<${Card} title="New paper test" icon="plus"><div class="stack">
    ${slots.length > 0 && html`<${Field} label="Copy from the demo bot" hint=${source ? "Same strategy, settings and risk as the demo bot. Start it as is to compare, or change one thing to test it." : ""}>
      <${Select} value=${copy} onChange=${pick} options=${[{ value: "", label: "Start from scratch" }, ...slots.map((x) => ({ value: x.tag, label: `${x.symbols[0]} · ${strategyLabel(x.name)}${x.enabled ? "" : " (off)"}` }))]} /></${Field}>`}
    <${Field} label="Strategy" hint=${meta?.description}><${Select} value=${strat} onChange=${(v) => { setCopy(""); setStrategy(v); }} options=${catalog.map((c) => ({ value: c.name, label: strategyLabel(c.name) }))} /></${Field}>
    <div class="grid g2 keep-sm">
      <${Field} label="Market"><${Select} value=${sym} onChange=${setSymbol} options=${symbols.map((x) => ({ value: x, label: x }))} /></${Field}>
      <${Field} label="Timeframe"><${Select} value=${tf || meta?.resolution || "15m"} onChange=${setTf} options=${resolutions} /></${Field}>
      <${Field} label="Paper balance"><${NumberInput} size="sm" value=${equity} step="1000" suffix="$" onInput=${setEquity} /></${Field}>
      ${meta?.full_balance ? html`<${Field} label="Trade size"><div class="muted" style="font-size:13px;line-height:34px">Full balance, 1×</div></${Field}>`
        : html`<${Field} label="Risk per trade"><${NumberInput} size="sm" value=${risk} step="0.25" suffix="%" onInput=${setRisk} /></${Field}>`}
    </div>
    ${meta && Object.keys(meta.params || {}).length > 0 && html`<details><summary class="label" style="cursor:pointer;margin-bottom:10px">Strategy parameters</summary><${ParamFields} defaults=${meta.params} vals=${vals} setVals=${setVals} /></details>`}
    ${!meta?.full_balance && html`<div class="row"><div class="grow"><b style="font-size:13px">Exit like the demo account</b><div class="faint" style="font-size:12px">Stop-loss and take-profit close trades. Turn off to also follow the strategy's own exit signals.</div></div><${Toggle} checked=${liveExits} onChange=${setLiveExits} /></div>`}
    <${Button} variant="primary" size="lg" block icon="play" loading=${busy} disabled=${!sym || !meta || busy || full} onClick=${create}>${full ? "Test limit reached" : "Start paper trading"}</${Button}>
  </div></${Card}>`;
}

/** Researched setups (data/paper_presets.json): add every one not yet running. */
function presetRows(presets) {
  return html`<div class="table-wrap" style="max-height:300px"><table class="t compact"><thead><tr><th>Setup</th><th class="r">PF</th></tr></thead>
    <tbody>${presets.map((p) => html`<tr key=${p.key} title=${`${p.source}. Backtest ${p.backtest.from} to ${p.backtest.to}; max drawdown ${p.backtest.max_drawdown_pct}%; with doubled costs PF ${p.backtest.profit_factor_double_costs}`}>
      <td style="white-space:normal"><b>${strategyLabel(p.strategy)}</b><div class="faint" style="font-size:12px">${p.symbol} · ${p.resolution} · ${p.label.split(" · ")[0]}${p.running ? html` · <span class="up">running</span>` : ""}</div></td>
      <td class="r"><b class="num">${p.backtest.profit_factor}</b><div class="faint num" style="font-size:12px">${p.backtest.trades} trades</div></td></tr>`)}</tbody></table></div>`;
}

/** How often a tier traded in the backtest, counting the tiers above it too. */
function tierPace(f, withAbove) {
  return `${withAbove ? `Together with the tier above (${f.setups} setups in all), they` : "Together they"} opened ${f.trades_per_day} trades a day in the backtest's last year (${f.from} to ${f.to}), with a new trade on ${f.days_with_a_new_trade_pct}% of days and never more than ${f.longest_gap_days} days in a row without one.`;
}

function Presets({ count, max, onAdded }) {
  const [data, setData] = useState(null);
  const [busy, setBusy] = useState("");
  const load = () => api(`${LAB}/presets`).then(setData).catch(() => {});
  useEffect(() => { load(); }, [count]);
  const presets = data?.presets || [];
  if (!presets.length) return null;
  const tiers = data.tiers?.length ? data.tiers : [{ id: undefined, title: "", rule: "" }];
  const room = Math.max(0, (max ?? data.max) - count);
  const add = async (tier) => {
    setBusy(tier || "all");
    const r = await act(() => api(`${LAB}/presets`, { method: "POST", body: tier ? { tier } : {} }), { fail: "Couldn't add the researched strategies", refresh: false });
    setBusy("");
    if (!r) return;
    const notes = [r.already_running && `${r.already_running} already running`, r.no_room && `${r.no_room} skipped: test limit reached`, r.failed?.length && `${r.failed.length} failed: ${r.failed[0].error}`].filter(Boolean);
    toast(`${r.added.length} researched strateg${r.added.length === 1 ? "y" : "ies"} now paper trading`, { body: notes.join(" · "), tone: r.added.length ? "up" : "warn", icon: r.added.length ? "check" : "alert" });
    load(); onAdded();
  };
  return html`<${Card} title="Researched strategies" icon="flask" sub=${`${presets.length} setups picked from ${data.tested ? data.tested.toLocaleString() : "many"} backtests`}><div class="stack">
    <div class="faint" style="font-size:12.5px">Each passed on Delta's history since 2024 and is checked for both halves of it and for doubled costs. That is a filter on the past, not a promise: most rest on a few big trades, and some passed by luck. Paper trading shows which ones hold up.</div>
    ${tiers.map((t, k) => {
      const mine = presets.filter((p) => p.tier === t.id);
      if (!mine.length) return null;
      const waiting = mine.filter((p) => !p.running);
      const button = html`<${Button} variant=${k ? "" : "primary"} block icon="plus" loading=${busy === (t.id || "all")} disabled=${!!busy || !waiting.length || !room} onClick=${() => add(t.id)}>
        ${!waiting.length ? "All of them are running" : !room ? "Test limit reached" : `Paper trade ${Math.min(waiting.length, room)} of them`}</${Button}>`;
      return html`<div class="stack" key=${t.id || "all"} style=${k ? "border-top:1px solid var(--border);padding-top:12px" : ""}>
        ${t.title && html`<div><b>${t.title}</b> <span class="faint">· ${mine.length} setups</span>${t.rule && html`<div class="faint" style="font-size:12px">${t.rule}</div>`}</div>`}
        ${t.frequency && html`<div style="font-size:12.5px">${k ? "More trades, weaker edge. " : "Each trades rarely. "}${tierPace(t.frequency, k > 0)}</div>`}
        ${k ? html`<details><summary class="faint" style="cursor:pointer;font-size:12.5px">Show the ${mine.length} setups</summary>${presetRows(mine)}</details>` : presetRows(mine)}
        ${button}
      </div>`;
    })}
  </div></${Card}>`;
}

function Detail({ test, reload, onDeleted }) {
  const [full, setFull] = useState(null);
  useEffect(() => {
    let on = true;
    api(`${LAB}/${test.id}`).then((r) => on && setFull(r)).catch(() => {});
    return () => { on = false; };
  }, [test.id, test.trades]);
  const history = full?.id === test.id ? full.history : [];
  const name = `${strategyLabel(test.strategy)} on ${test.symbol}`;
  const p = test.position;
  const run = (action, ok) => act(() => api(`${LAB}/${test.id}/${action}`, { method: "POST" }), { ok, refresh: false }).then(reload);
  const close = async () => {
    if (await confirmDialog({ title: `Close this paper ${test.symbol} trade?`, confirm: "Close paper trade", body: "Only the simulated trade closes. Your demo account is not touched." })) run("close", "Paper trade closed");
  };
  const remove = async () => {
    if (!(await confirmDialog({ title: `Delete ${name}?`, tone: "danger", confirm: "Delete test", body: `Its ${test.trades} paper trade${test.trades === 1 ? "" : "s"} and balance are deleted for good. Your demo account is not touched.` }))) return;
    if (await act(() => api(`${LAB}/${test.id}`, { method: "DELETE" }), { ok: "Paper test deleted", refresh: false })) onDeleted();
  };

  return html`<div class="stack">
    <div class="card pad row wrap" style="gap:14px">
      <${CoinIcon} symbol=${test.symbol} size="lg" />
      <div class="grow"><div style="font-size:16px;font-weight:700">${name}</div>
        <div class="faint" style="font-size:12.5px">${test.label ? test.label + " · " : ""}${test.resolution} candles · ${test.full_balance ? "full balance, no leverage" : test.risk_pct + "% risk"} · started ${timeAgo(test.created_at * 1000)}</div></div>
      ${!test.full_balance && slotFor(test.symbol) && html`<${Button} size="sm" variant="primary" icon="check" title="Run this strategy on the demo bot for this coin" onClick=${() => applyToDemo({ symbol: test.symbol, strategy: test.strategy, params: test.params, riskPct: test.risk_pct }, "a Paper Lab test")}>Use on demo bot</${Button}>`}
      ${p && html`<${Button} size="sm" variant="danger" onClick=${close}>Close trade</${Button}>`}
      <${Button} size="sm" icon=${test.paused ? "play" : "pause"} onClick=${() => run(test.paused ? "resume" : "pause", test.paused ? "Test resumed" : "Test paused; an open paper trade is still managed")}>${test.paused ? "Resume" : "Pause"}</${Button}>
      <${Button} size="sm" variant="ghost" icon="trash" onClick=${remove}>Delete</${Button}>
    </div>
    ${test.error && html`<${Callout} tone="warn" icon="alert" title="Market data problem">${test.error}</${Callout}>`}
    <div class="grid g4">
      <${Stat} label="Return" value=${html`<span class=${tone(test.return_pct)}>${fmtPct(test.return_pct)}</span>`} sub="Includes the open trade" />
      <${Stat} label="Balance" value=${fmtUsd(test.balance, { d: 0 })} sub=${`Started with ${fmtUsd(test.equity, { d: 0 })}`} />
      <${Stat} label="Win rate" value=${isNum(test.win_rate) ? test.win_rate + "%" : "—"} sub=${`${test.wins}W / ${test.trades - test.wins}L`} />
      <${Stat} label="Profit factor" value=${test.profit_factor ?? (test.wins ? "∞" : "—")} sub=${`Max drawdown ${fmtPct(-test.max_drawdown_pct)}`} />
    </div>
    <${Card} title=${p ? "Open paper trade" : "Waiting for a setup"} sub=${p ? (test.full_balance ? test.status : "") : test.paused ? "Paused: no new trades" : test.status || "Starting…"}>
      ${p && html`<div class="row wrap" style="gap:24px"><${SideChip} side=${p.side} size=${p.size} />
        <div><div class="label">Entry</div><b class="num">${fmtPrice(p.entry)}</b></div>
        <div><div class="label">Now</div><b class="num">${fmtPrice(test.price)}</b></div>
        <div><div class="label">Stop</div><b class="num down">${p.sl ? fmtPrice(p.sl) : "None"}</b></div>
        <div><div class="label">Target</div><b class="num">${p.tp ? fmtPrice(p.tp) : test.full_balance ? "Sells on signal" : "Trailing stop"}</b></div>
        <div><div class="label">P&L</div><${Pnl} value=${test.unrealized} /></div></div>`}
    </${Card}>
    ${history.length > 1 && html`<${Card} title="Closed P&L" sub=${`After ${test.fee_bps / 100}% fee and ${test.slippage_bps / 100}% slippage per fill`}><${AreaChart} data=${cumulativePnl(history)} height=${220} tone=${test.balance >= test.equity ? "up" : "down"} /></${Card}>`}
    <${Card} title="Paper trades" sub="Kept apart from your demo journal" flush>
      ${history.length ? html`<div class="table-wrap" style="max-height:420px"><table class="t compact"><thead><tr><th>Closed</th><th>Side</th><th class="r">Entry</th><th class="r">Exit</th><th class="r">P&L</th><th class="r">R</th><th class="r">Held</th><th>Reason</th></tr></thead>
        <tbody>${[...history].reverse().map((t) => html`<tr><td class="muted">${fmtTime(t.exit_ts)}</td><td><${SideChip} side=${t.side} /></td><td class="r num">${fmtPrice(t.entry)}</td><td class="r num">${fmtPrice(t.exit)}</td>
          <td class="r"><${Pnl} value=${t.pnl} /></td><td class=${cx("r num", tone(t.r))}>${isNum(t.r) ? t.r : "—"}</td><td class="r muted">${fmtDur(t.duration_s)}</td><td><${Badge} tone=${t.reason === "TP" ? "up" : t.reason === "SL" ? "down" : ""}>${t.reason}</${Badge}></td></tr>`)}</tbody></table></div>`
      : html`<${Empty} icon="book" title="No closed paper trades yet" body="They appear here as the strategy trades." />`}
    </${Card}>
  </div>`;
}

/** Closed-trade return of every test since it started, with the demo bot over
 *  the same stretch. Closed trades only, so an open trade doesn't wiggle it. */
function Compare({ tests, focus }) {
  const st = useStore();
  useEffect(() => { if (!store.trades) refreshTrades(); }, []);
  if (!tests.length) return null;
  const now = Date.now() / 1000;
  const toPts = (start, curve) => {
    const pts = [{ time: start, value: 0 }, ...curve.map(([ts, v]) => ({ time: Date.parse(ts) / 1000, value: v }))];
    return [...pts, { time: now, value: pts[pts.length - 1].value }];
  };
  const lines = tests.map((t) => ({ id: t.id, label: `${strategyLabel(t.strategy)} · ${t.symbol}${t.label ? " · " + t.label : ""}`, role: t.id === focus?.id ? "focus" : "context", data: toPts(t.created_at, t.curve || []) }));
  const t0 = Math.min(...tests.map((t) => t.created_at));
  const demo = (st.trades || []).filter((t) => t.exit_ts && Date.parse(t.exit_ts) / 1000 >= t0).sort((a, b) => Date.parse(a.exit_ts) - Date.parse(b.exit_ts));
  const equity = st.snap?.equity;
  if (isNum(equity)) {
    const base = equity - demo.reduce((sum, t) => sum + (Number(t.pnl) || 0), 0);
    let run = 0;
    lines.push({ id: "demo", label: "Demo bot", role: "demo", data: toPts(t0, base > 0 ? demo.map((t) => { run += Number(t.pnl) || 0; return [t.exit_ts, Math.round(run / base * 1e5) / 1e3]; }) : []) });
  }
  return html`<${Card} title="Return over time" sub="Closed trades only, from the day each test started. Pick a test in the table to highlight it.">
    <${CompareChart} lines=${lines} height=${300} />
  </${Card}>`;
}

export default function Paper({ search }) {
  const copyTag = new URLSearchParams(search || "").get("copy") || "";
  const [data, setData] = useState(null);
  const [failed, setFailed] = useState("");
  const [picked, setPicked] = useState("");
  const load = () => api(LAB).then((r) => { setData(r); setFailed(""); }).catch((e) => setFailed(e.message));
  useEffect(() => { load(); const t = setInterval(load, 5000); return () => clearInterval(t); }, []);
  const tests = [...(data?.tests || [])].sort((a, b) => b.return_pct - a.return_pct);
  const current = tests.find((t) => t.id === picked) || tests[0];

  return html`<div class="stack">
    <div class="page-head"><div><h2>Paper Lab</h2><p>Try other strategies with pretend money while the main bot keeps trading. Each test has its own balance, uses real Delta prices, and never places an order.</p></div></div>
    ${failed && html`<${Callout} tone="warn" icon="alert" title="Couldn't load paper tests">${failed}</${Callout}>`}
    <div class="grid g-lab">
      <div class="stack" style="min-width:0">
        <${NewTest} copyTag=${copyTag} full=${data && tests.length >= data.max} onCreated=${(id) => { setPicked(id); load(); }} />
        <${Presets} count=${tests.length} max=${data?.max} onAdded=${load} />
      </div>
      <div class="stack" style="min-width:0">
        <${Compare} tests=${tests} focus=${current} />
        <${Card} title="Running tests" sub=${tests.length ? "Best return first. Pick one to see its trades" : ""} flush>
          ${tests.length ? html`<div class="table-wrap"><table class="t"><thead><tr><th>Test</th><th>Trade now</th><th class="r">Return</th><th class="r hide-sm">Trades</th><th class="r hide-sm">Win rate</th><th class="r hide-sm">Drawdown</th></tr></thead>
            <tbody>${tests.map((t) => html`<tr key=${t.id} class="clickable" tabindex="0" aria-selected=${t.id === current.id} style=${t.id === current.id ? "background:var(--surface-2)" : ""} onClick=${() => setPicked(t.id)} onKeyDown=${(e) => e.key === "Enter" && setPicked(t.id)}>
              <td><div class="row" style="gap:10px"><${CoinIcon} symbol=${t.symbol} size="sm" /><div><b>${strategyLabel(t.strategy)}</b><div class="faint" style="font-size:12px">${t.symbol} · ${t.resolution}${t.label ? " · " + t.label : ""}</div></div></div></td>
              <td>${t.position ? html`<${SideChip} side=${t.position.side} />` : html`<${Badge} tone=${t.error ? "warn" : ""}>${t.error ? "Data issue" : t.paused ? "Paused" : "Watching"}</${Badge}>`}</td>
              <td class=${cx("r num", tone(t.return_pct))}><b>${fmtPct(t.return_pct)}</b></td><td class="r num hide-sm">${t.trades}</td><td class="r num hide-sm">${isNum(t.win_rate) ? t.win_rate + "%" : "—"}</td><td class="r num hide-sm">${fmtPct(-t.max_drawdown_pct)}</td></tr>`)}</tbody></table></div>`
          : html`<${Empty} icon="bot" title=${data ? "No paper tests yet" : "Loading…"} body="Pick a strategy and a coin, then start. You can run several at once, even on the same coin." />`}
        </${Card}>
        ${current && html`<${Detail} key=${current.id} test=${current} reload=${load} onDeleted=${() => { setPicked(""); load(); }} />`}
        <div class="faint" style="font-size:12px">Fees and slippage are charged on every fill. Funding and liquidation are not simulated. The demo account trades on Delta's testnet, where prices can differ from the real market used here.</div>
      </div>
    </div>
  </div>`;
}
