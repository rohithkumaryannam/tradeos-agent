import { html, useState, useMemo } from "../lib/preact.js";
import { Icon } from "../lib/icons.js";
import { Card, Badge, Seg, Pnl, cx, Ago, Skeleton, Empty, SideChip, CoinIcon } from "../lib/ui.js";
import { useStore, slotFor, openPositions, unrealizedTotal } from "../lib/store.js";
import { fmtUsd, fmtNum, fmtPrice, fmtTime, parseTs, isNum, prefs, tone, coinMeta } from "../lib/util.js";
import { MarketCard, PositionsTable, FeedList, cumulativePnl } from "../lib/widgets.js";
import { controls, engineState, modeLabel, Link, navigate, openJarvis } from "../app.js";
import { REASON, openTrade, summarize } from "./journal.js";

const DAY = 86400;

/** Cumulative P&L as a field of thin bars with the line and its trade dots on top. */
function Barcode({ data }) {
  const W = 600, H = 230, N = 100, top = 26, bottom = H - 8;
  if (!data || data.length < 2) {
    return html`<svg class="barcode" viewBox="0 0 ${W} ${H}" role="img" aria-label="No closed trades in this range yet">
      ${Array.from({ length: N }, (_, i) => { const h = 34 + 26 * Math.abs(Math.sin(i * 0.37) * Math.cos(i * 0.11)); return html`<rect x=${i * (W / N)} y=${bottom - h} width="2" height=${h} rx="1" fill="var(--text-3)" opacity=".22" />`; })}
      <text x=${W / 2} y=${H / 2 - 30} text-anchor="middle" class="bc-tip">Fills in as trades close</text></svg>`;
  }
  const t0 = data[0].time, t1 = data[data.length - 1].time, span = t1 - t0 || 1;
  const vals = data.map((d) => d.value);
  const lo = Math.min(0, ...vals), hi = Math.max(0, ...vals), range = hi - lo || 1;
  const y = (v) => bottom - 14 - ((v - lo) / range) * (bottom - 14 - top);
  const x = (time) => 6 + ((time - t0) / span) * (W - 12);
  let k = 0;
  const bars = Array.from({ length: N }, (_, i) => {
    const time = t0 + (span * i) / (N - 1);
    while (k < data.length - 1 && data[k + 1].time <= time) k++;
    const h = bottom - y(data[k].value) + 14;
    return html`<rect x=${6 + i * ((W - 12) / (N - 1)) - 1.1} y=${bottom - h} width="2.2" height=${h} rx="1.1"
      fill=${i >= N - 18 ? "var(--lime-2)" : "var(--text-3)"} opacity=${i >= N - 18 ? 0.95 : 0.2 + 0.25 * (i / N)} />`;
  });
  const pts = data.map((d) => [x(d.time), y(d.value)]);
  const line = pts.map((q, i) => (i ? "L" : "M") + q[0].toFixed(1) + " " + q[1].toFixed(1)).join(" ");
  const dots = pts.length <= 16 ? pts : pts.filter((_, i) => i % Math.ceil(pts.length / 14) === 0 || i === pts.length - 1);
  const last = pts[pts.length - 1], lastV = vals[vals.length - 1];
  const label = fmtUsd(lastV, { sign: true });
  const lw = 16 + label.length * 6.4, lx = Math.min(W - lw - 2, Math.max(2, last[0] - lw / 2)), ly = Math.max(2, last[1] - 34);
  return html`<svg class="barcode" viewBox="0 0 ${W} ${H}" role="img" aria-label=${`Cumulative realized P&L, now ${label}`}>
    ${bars}
    <path d=${line} fill="none" stroke="var(--text)" stroke-width="1.6" stroke-linejoin="round" stroke-linecap="round" />
    ${dots.map((q) => html`<circle cx=${q[0]} cy=${q[1]} r="3.4" fill="var(--text)" />`)}
    <rect x=${lx} y=${ly} width=${lw} height="22" rx="11" fill="var(--lime)" />
    <text x=${lx + lw / 2} y=${ly + 15} text-anchor="middle" style="font:600 11px var(--font);fill:#0e0f0a">${label}</text>
  </svg>`;
}

/** Last 7 UTC days: gross profit (lime) beside gross loss (ink) per day. */
function WeekBars({ trades }) {
  const days = useMemo(() => {
    const today = Math.floor(Date.now() / 1000 / DAY);
    const out = Array.from({ length: 7 }, (_, i) => ({ day: today - 6 + i, win: 0, loss: 0 }));
    for (const t of trades || []) {
      const d = out[Math.floor((parseTs(t.exit_ts) || 0) / 1000 / DAY) - (today - 6)];
      const pnl = Number(t.pnl) || 0;
      if (d) pnl >= 0 ? (d.win += pnl) : (d.loss -= pnl);
    }
    return out;
  }, [trades]);
  const max = Math.max(...days.map((d) => Math.max(d.win, d.loss)), 0);
  const net = days.reduce((acc, d) => acc + d.win - d.loss, 0);
  const pct = (v) => (max ? Math.max(4, (v / max) * 100) : 0) + "%";
  return html`<div class="weekbars" role="img" aria-label=${`Last 7 days, net ${fmtUsd(net, { sign: true })}`}>
      ${days.map((d, i) => html`<div class=${cx("wb-col", i === 6 && "today")} title=${`${new Date(d.day * DAY * 1000).toISOString().slice(0, 10)} (UTC): +${d.win.toFixed(2)} / -${d.loss.toFixed(2)}`}>
        <div class="wb-bars">
          <span class=${cx("wb-bar", d.loss > 0 && "loss")} style=${{ height: d.loss > 0 ? pct(d.loss) : "6px" }}></span>
          <span class=${cx("wb-bar", d.win > 0 && "win")} style=${{ height: d.win > 0 ? pct(d.win) : "6px" }}></span>
        </div>
        <span class="wb-lbl">${new Date(d.day * DAY * 1000).toLocaleDateString(undefined, { weekday: "short", timeZone: "UTC" })}</span></div>`)}
    </div>
    <div class="wk-note"><span><i style="background:var(--lime)"></i>Profit</span><span><i style="background:var(--bar-loss)"></i>Loss</span>
      <span style="margin-left:auto">Net <${Pnl} value=${max ? net : null} /></span></div>`;
}

function Mascot() {
  return html`<svg class="hero-mascot" viewBox="0 0 300 300" aria-hidden="true">
    <defs><radialGradient id="hm1" cx="38%" cy="26%" r="82%"><stop offset="0" stop-color="#e2f873" /><stop offset=".55" stop-color="#b4dc2c" /><stop offset="1" stop-color="#6c9010" /></radialGradient></defs>
    <path d="M196 236c48 8 82-18 78-54-3-27-31-40-50-25-15 12-9 35 9 36 11 0 16-10 11-18" fill="none" stroke="url(#hm1)" stroke-width="30" stroke-linecap="round" />
    <ellipse cx="140" cy="214" rx="80" ry="70" fill="url(#hm1)" />
    <ellipse cx="98" cy="274" rx="31" ry="18" fill="url(#hm1)" /><ellipse cx="178" cy="276" rx="31" ry="18" fill="url(#hm1)" />
    <circle cx="154" cy="34" r="27" fill="url(#hm1)" /><circle cx="140" cy="104" r="86" fill="url(#hm1)" />
    <rect x="74" y="64" width="134" height="90" rx="45" fill="#0b0c07" />
    <path d="M102 116q15-24 30 0M152 116q15-24 30 0" fill="none" stroke="#b9f3cf" stroke-width="9" stroke-linecap="round" />
    <ellipse cx="68" cy="200" rx="20" ry="31" transform="rotate(22 68 200)" fill="url(#hm1)" />
    <ellipse cx="210" cy="204" rx="20" ry="29" transform="rotate(-26 210 204)" fill="url(#hm1)" />
  </svg>`;
}

function Hero({ s, todayPnl, nMarkets }) {
  const st = engineState(s);
  const paused = s?.entries_paused;
  const headline = !s ? "Connecting to the trading engine…"
    : !s.running ? "The bot is stopped. Start it when you're ready."
    : s.execution_enabled === false ? "Watching only. Another instance is trading."
    : paused ? "New entries are paused. Open trades are still managed."
    : `Live and watching ${nMarkets} market${nMarkets === 1 ? "" : "s"} for you.`;
  const ctl = !s ? null : !s.running ? ["play", "Start bot", controls.start] : paused ? ["play", "Resume new entries", controls.resume] : ["pause", "Pause new entries", controls.pause];
  return html`<section class="nimo-hero" aria-label="Engine">
    ${ctl && html`<button class="hero-ctl" onClick=${ctl[2]} title=${ctl[1]} aria-label=${ctl[1]}><${Icon} name=${ctl[0]} size=${17} /></button>`}
    <div class="hello">Hello, ${prefs.get().name || "trader"}!</div>
    <h2>${headline}</h2>
    <div class="hero-chips">
      <span class=${cx("hchip", st.tone === "up" ? "live" : st.tone === "down" ? "off" : st.tone === "warn" ? "warn" : "")}><span class=${cx("dot", st.tone === "up" && "pulse")}></span>${st.label}</span>
      <span class="hchip">${modeLabel(s?.mode)}</span><span class="hchip">${s?.auto ? "Auto-execute" : "Manual confirm"}</span>
    </div>
    <div class="hero-state"><small>Today's P&L</small>
      <b class=${tone(todayPnl)}>${isNum(todayPnl) ? fmtUsd(todayPnl, { sign: true }) : "—"}</b>
      <div class="hero-sub">cycle ${s?.health?.last_cycle ? html`<${Ago} ts=${s.health.last_cycle} />` : "—"}${s?.health?.cycle_ms ? ` · ${s.health.cycle_ms} ms` : ""}</div></div>
    <div class="hero-watermark" aria-hidden="true">TOS</div>
    <${Mascot} />
    <button class="ask-pill" onClick=${openJarvis} aria-label="Ask Jarvis">
      <span class="ap-spark"><${Icon} name="sparkles" size=${17} /></span><span class="ellipsis">Ask Jarvis anything…</span>
      <span class="ap-go"><${Icon} name="mic" size=${18} /></span></button>
  </section>`;
}

const RECENT = 10;

function RecentTrades({ trades }) {
  const rows = useMemo(() => trades && [...trades].sort((a, b) => (parseTs(b.exit_ts) || 0) - (parseTs(a.exit_ts) || 0)).slice(0, RECENT), [trades]);
  const net = rows?.length ? summarize(rows).net : null;
  return html`<${Card} title="Recent trades" icon="book" flush
    sub=${rows?.length ? `Last ${rows.length} of ${trades.length} closed · ${fmtUsd(net, { sign: true })} net · before fees & funding` : "Latest closed trades"}
    actions=${html`<${Link} to="/journal" class="btn ghost sm">Journal <${Icon} name="chevronRight" size=${14} /></${Link}>`}>
    ${!rows ? html`<div class="card-body"><div class="skeleton" style="height:160px"></div></div>`
      : !rows.length ? html`<${Empty} icon="book" title="No closed trades yet" body="Closed trades are recorded here automatically." />`
      : html`<div class="table-wrap"><table class="t compact">
        <thead><tr><th class="hide-sm">Closed</th><th>Market</th><th>Side</th><th class="r hide-sm">Entry</th><th class="r hide-sm">Exit</th><th class="r">P&L</th><th class="r hide-sm">R</th><th class="hide-sm">Reason</th></tr></thead>
        <tbody>${rows.map((t) => {
          const [label, tn] = REASON[t.reason] || [t.reason, ""];
          return html`<tr class="clickable" tabindex="0" onClick=${() => openTrade(t)} onKeyDown=${(e) => e.key === "Enter" && openTrade(t)}>
            <td class="muted hide-sm">${fmtTime(t.exit_ts)}</td>
            <td><div class="row" style="gap:8px"><${CoinIcon} symbol=${t.symbol} size="sm" /><div><b>${t.symbol}</b><div class="only-sm faint" style="font-size:11.5px">${fmtTime(t.exit_ts)}</div></div></div></td>
            <td><${SideChip} side=${t.side} /></td>
            <td class="r num hide-sm">${fmtPrice(t.entry)}</td><td class="r num hide-sm">${fmtPrice(t.exit)}</td>
            <td class="r"><${Pnl} value=${t.pnl} /></td>
            <td class=${cx("r num hide-sm", tone(t.r))}>${isNum(t.r) ? (t.r > 0 ? "+" : "") + t.r : "—"}</td>
            <td class="hide-sm"><${Badge} tone=${tn}>${label}</${Badge}></td></tr>`;
        })}</tbody></table></div>`}
  </${Card}>`;
}

export default function Overview() {
  const st = useStore();
  const s = st.snap;
  const [range, setRange] = useState("30");
  const trades = st.trades || [];
  const curve = useMemo(() => {
    const all = cumulativePnl(trades);
    if (range === "all") return all;
    const cutoff = Date.now() / 1000 - Number(range) * DAY;
    const inRange = all.filter((p) => p.time >= cutoff);
    const base = all.filter((p) => p.time < cutoff).pop()?.value || 0;
    return inRange.map((p) => ({ time: p.time, value: Math.round((p.value - base) * 100) / 100 }));
  }, [trades, range]);

  const a = s?.analytics || {};
  const positions = openPositions(s);
  const unreal = unrealizedTotal(s);
  const todayKey = new Date().toISOString().slice(0, 10);
  const todayTrades = trades.filter((t) => String(t.exit_ts || "").slice(0, 10) === todayKey);
  // From the journal (survives restarts); the risk engine's own counter resets with the process.
  const todayPnl = st.trades ? todayTrades.reduce((acc, t) => acc + (Number(t.pnl) || 0), 0) : s?.realized_today;
  const eqStart = isNum(s?.equity) && isNum(todayPnl) ? s.equity - todayPnl : null;
  const markets = Object.values(s?.markets || {});
  const trading = markets.filter((m) => slotFor(m.symbol, s)?.enabled !== false).length;
  const symbolPnl = Object.entries(a.by_symbol || {}).sort((x, y) => y[1] - x[1]);
  const maxAbs = Math.max(1, ...symbolPnl.map(([, v]) => Math.abs(v)));
  const riskCap = s?.risk?.max_portfolio_risk_pct, riskNow = s?.portfolio?.risk_pct;
  const lossCap = isNum(eqStart) && s?.risk?.max_daily_loss_pct ? (eqStart * s.risk.max_daily_loss_pct) / 100 : null;
  const lossUsed = lossCap ? Math.min(100, (Math.max(0, -(todayPnl || 0)) / lossCap) * 100) : 0;
  const [eqInt, eqDec] = isNum(s?.equity) ? fmtUsd(s.equity).split(".") : ["—", ""];
  const two = (n) => String(n).padStart(2, "0");

  return html`<div class="stack">
    <div class="nimo">
      <div class="nimo-left">
        <div>
          <h2 class="nimo-title">Dashboard</h2>
          <div class="nimo-sub">
            <span class="pill-stat"><span class="ico-ring"><${Icon} name="target" size=${16} /></span><span class="ps-txt"><small>Win rate</small><b>${isNum(a.win_rate) ? a.win_rate.toFixed(1) + "%" : "—"}</b></span></span>
            <span class="pill-stat"><span class="ico-ring"><${Icon} name="book" size=${16} /></span><span class="ps-txt"><small>Closed<br />trades</small><b>${st.trades ? two(trades.length) : "—"}</b></span></span>
            <span class="grow"></span>
            <${Seg} size="sm" value=${range} onChange=${setRange} options=${[{ value: "7", label: "7D" }, { value: "30", label: "30D" }, { value: "90", label: "90D" }, { value: "all", label: "All" }]} />
          </div>
        </div>
        <div class="big-figure">
          <b class=${tone(a.total_pnl)}>${isNum(a.total_pnl) ? fmtUsd(a.total_pnl, { sign: true }) : "—"}</b>
          <small>Net realized P&L, before fees & funding${a.trades ? html` · PF ${a.profit_factor ?? "—"}` : ""}</small>
        </div>
        <${Barcode} data=${curve} />
        <div class="nimo-sub" style="margin-top:auto">
          <span class="pill-stat"><span class="ico-ring"><${Icon} name="layers" size=${16} /></span><span class="ps-txt"><small>Open<br />positions</small><b>${s ? two(positions.length) : "—"}</b></span></span>
          <span class="pill-stat"><span class="ico-ring"><${Icon} name="nodes" size=${16} /></span><span class="ps-txt"><small>Markets<br />trading</small><b>${s ? two(trading) : "—"}</b></span></span>
          <span class="pill-stat"><span class="ico-ring"><${Icon} name="calendar" size=${16} /></span><span class="ps-txt"><small>Closed<br />today</small><b>${st.trades ? two(todayTrades.length) : "—"}</b></span></span>
        </div>
      </div>

      <div class="nimo-mid">
        <section class="card pad week-card">
          <div class="wk-head"><span class="ico-ring"><${Icon} name="pie" size=${16} /></span><h3>This week</h3>
            <${Link} to="/analytics" class="arrow-btn" title="Open analytics" aria-label="Open analytics"><${Icon} name="arrowUpRight" size=${17} /></${Link}></div>
          <${WeekBars} trades=${st.trades} />
        </section>
        <div class="grid g2" style="flex:1">
          <section class="card pad">
            <div class="wk-head"><span class="ico-ring"><${Icon} name="layers" size=${16} /></span><h3 style="font-size:16px;line-height:1.15;flex:1">Open positions</h3></div>
            ${!s ? html`<div class="pos-list"><${Skeleton} h=${44} /><${Skeleton} h=${44} /></div>`
              : positions.length ? html`<div class="pos-list">${positions.slice(0, 4).map((p) => html`<div class="pos-row" role="link" tabindex="0" onClick=${() => navigate("/trade/" + p.symbol)} onKeyDown=${(e) => e.key === "Enter" && navigate("/trade/" + p.symbol)}>
                  <${CoinIcon} symbol=${p.symbol} /><div style="min-width:0"><div class="pr-name ellipsis">${coinMeta(p.symbol).base} <span class=${p.side === "long" ? "up" : "down"} style="font-size:11.5px">${p.side}</span></div>
                  <div class="pr-sub"><${Pnl} value=${p.unrealized} /></div></div></div>`)}
                ${positions.length > 4 && html`<${Link} to="/positions" class="pr-sub" style="text-align:center">+${positions.length - 4} more</${Link}>`}</div>`
              : html`<div class="pos-empty">No open trades right now</div>`}
          </section>
          <section class="card pad eq-card">
            <div class="wk-head"><span class="ico-ring"><${Icon} name="wallet" size=${16} /></span><h3 style="font-size:16px;line-height:1.15">Account equity</h3></div>
            <div class=${cx("eq-fig", eqInt.length > 5 && "long")}>${s ? html`${eqInt}<small>${eqDec ? "." + eqDec : ""}</small>` : html`<${Skeleton} w="80%" h=${40} />`}</div>
            <div class="eq-rows">
              <div><div class="er-top"><span>Risk in use</span><b>${isNum(riskNow) ? fmtNum(riskNow, 2) + "%" : "—"}</b></div>
                <div class=${cx("meter", s && !s.entry_risk_ok && "warn")} title=${s?.entry_risk_ok === false ? s.entry_risk_reason : `of the ${riskCap}% stop budget`}><span style=${{ width: (riskCap ? Math.min(100, ((riskNow || 0) / riskCap) * 100) : 0) + "%" }}></span></div></div>
              <div><div class="er-top"><span>Daily loss limit</span><b>${lossCap ? Math.round(lossUsed) + "%" : "—"}</b></div>
                <div class=${cx("meter", lossUsed >= 100 ? "down" : lossUsed > 60 && "warn")} title=${lossCap ? `${fmtUsd(Math.max(0, -(todayPnl || 0)))} of ${fmtUsd(lossCap)} used` : ""}><span style=${{ width: lossUsed + "%" }}></span></div></div>
            </div>
          </section>
        </div>
      </div>

      <${Hero} s=${s} todayPnl=${s ? todayPnl : null} nMarkets=${trading} />
    </div>

    <div class="sec-head"><h3>Markets</h3><span class="count-pill">${two(markets.length)}</span><span class="grow"></span>
      <${Link} to="/strategies" class="btn sm">Manage strategies <${Icon} name="arrowUpRight" size=${14} /></${Link}></div>
    <div class="grid g-auto">
      ${markets.length ? markets.map((m) => html`<${MarketCard} key=${m.symbol} m=${m} slot=${slotFor(m.symbol, s)} />`)
        : [1, 2, 3, 4, 5, 6].map(() => html`<div class="card market-card"><${Skeleton} h=${30} w="50%" /><${Skeleton} h=${22} w="60%" /><${Skeleton} h=${46} /></div>`)}
    </div>

    <div class="grid g-main-wide">
      <${Card} title="Open positions" icon="layers" sub=${positions.length ? `${positions.length} open · ${fmtUsd(unreal, { sign: true })} unrealized` : ""} flush
        actions=${html`<${Link} to="/positions" class="btn ghost sm">Details</${Link}>`}><${PositionsTable} compact s=${s} /></${Card}>
      <${Card} title="Live activity" icon="activity" flush actions=${html`<${Link} to="/activity" class="btn ghost sm">All</${Link}>`}>
        <div style="max-height:360px;overflow-y:auto"><${FeedList} events=${st.events.length ? st.events : s?.feed} limit=${14} /></div>
      </${Card}>
    </div>

    <div class="grid g-main-wide">
      <${RecentTrades} trades=${st.trades} />
      <${Card} title="P&L by market" icon="pie" sub="All closed trades">
        <div class="bars">
          ${symbolPnl.length ? symbolPnl.map(([sym, v]) => html`<div class="bar-row"><span class="ellipsis" style="font-weight:600">${sym}</span>
            <div class="b-track"><div class="b-mid"></div><div class=${cx("b-fill", v >= 0 ? "pos" : "neg")} style=${{ width: (Math.abs(v) / maxAbs) * 50 + "%" }}></div></div>
            <span class=${cx("num right", tone(v))} style="font-weight:650">${fmtUsd(v, { sign: true })}</span></div>`)
          : html`<div class="muted center" style="padding:30px 0">No closed trades yet</div>`}
        </div>
      </${Card}>
    </div>
  </div>`;
}
