// Strategy checks: each coin's health against its own backtest, and the demo
// bot's real trades paired with a replay of the same days.
import { html, useState, useEffect } from "../lib/preact.js";
import { Button, Card, Badge, Seg, Empty, Callout, CoinIcon, SideChip, Meter, cx } from "../lib/ui.js";
import { act } from "../lib/store.js";
import { api, fmtPrice, fmtTime, timeAgo, isNum, tone, strategyLabel, coinMeta } from "../lib/util.js";
import { Link } from "../app.js";

const HEALTH = { ok: ["up", "Normal"], watch: ["warn", "Unusual run"], broken: ["down", "Outside normal range"], learning: ["", "Not judged"] };
const PAIR = { matched: ["up", "Matched"], missed: ["warn", "Bot skipped"], extra: ["warn", "Not in backtest"] };

/** [tone, label] for a coin's health, also used on the Strategies page. */
export function healthBadge(s) {
  if (s.paused) return ["down", "Switched off"];
  if (!s.enabled) return ["", "Off"];
  if (s.baseline?.error) return ["warn", "Backtest failed"];
  return s.health ? HEALTH[s.health.status] || ["", s.health.status] : ["", "Checking…"];
}

const signed = (v, text) => `${v > 0 ? "+" : v < 0 ? "−" : ""}${text}`;
const fmtR = (r) => (isNum(r) ? signed(r, Math.abs(r).toFixed(2) + "R") : "—");
const costPct = (bps) => (isNum(bps) ? signed(bps, Math.abs(bps / 100).toFixed(2) + "%") : "—");
const legText = (leg) => (leg ? `${fmtPrice(leg.entry)} → ${leg.exit == null ? "open" : fmtPrice(leg.exit)}` : "—");

function Bar({ label, value, normal, limit, fmt }) {
  return html`<div class="stack-sm" style="gap:6px">
    <div class="row between wrap" style="font-size:12.5px;gap:4px 10px"><span>${label} <b class="num">${fmt(value)}</b></span>
      <span class="faint">normal up to ${fmt(normal)} · switch-off line ${fmt(limit)}</span></div>
    <${Meter} value=${value} max=${limit > 0 ? limit : 1} title=${`${fmt(value)} of ${fmt(limit)}`} />
  </div>`;
}

function HealthCard({ s }) {
  const h = s.health, b = s.baseline, n = h?.normal;
  const [t, label] = healthBadge(s);
  return html`<div class="card pad stack-sm" style="box-shadow:none;background:var(--surface-2)">
    <div class="row" style="gap:10px"><${CoinIcon} symbol=${s.symbol} />
      <div class="grow" style="min-width:0"><b>${coinMeta(s.symbol).base}</b><div class="faint ellipsis" style="font-size:12px">${strategyLabel(s.strategy)} · ${s.resolution}</div></div>
      <${Badge} tone=${t}>${label}</${Badge}></div>
    ${s.paused
      ? html`<${Callout} tone="down" title=${`Switched off ${timeAgo(s.paused.at)}`}>${s.paused.reason} New entries are blocked; an open trade keeps its stop. When you're ready, switch it back on in <${Link} to="/strategies">Strategies</${Link}> and its live record starts again from then.</${Callout}>`
      : html`<div class="muted" style="font-size:13px">${b?.error ? `Couldn't backtest it: ${b.error}. Trying again shortly.` : h?.reason || "Backtesting the last year to learn what normal looks like…"}</div>`}
    ${h?.note && html`<div class="faint" style="font-size:12px">${h.note}</div>`}
    ${n && h.trades > 0 && html`<${Bar} label="Losing streak now" value=${h.streak} normal=${n.streak} limit=${n.streak_limit} fmt=${(v) => String(v)} />
      <${Bar} label="Drawdown now" value=${h.drawdown_r} normal=${n.drawdown_r} limit=${n.drawdown_limit_r} fmt=${(v) => v.toFixed(1) + "R"} />`}
    <div class="faint" style="font-size:12px;line-height:1.55">
      ${h && html`<div>Live since ${s.since ? fmtTime(s.since, { date: true }) : "the journal start"}: ${h.trades} closed trade${h.trades === 1 ? "" : "s"}${h.trades ? `, ${h.wins} won, ${fmtR(h.total_r)} in total` : ""}</div>`}
      ${b?.built_at && html`<div>Backtest of the last ${b.days} days: ${b.trades} trades, ${b.win_rate ?? "—"}% won, ${fmtR(b.avg_r)} per trade on average</div>`}
    </div>
  </div>`;
}

function CompareSlot({ r }) {
  const s = r.summary;
  return html`<div class="stack-sm">
    <div class="row wrap" style="gap:10px"><${CoinIcon} symbol=${r.symbol} size="sm" /><b>${coinMeta(r.symbol).base}</b>
      <span class="faint" style="font-size:12.5px">${strategyLabel(r.strategy)} · ${fmtTime(r.from, { date: true })} to ${fmtTime(r.to, { date: true })}</span></div>
    ${r.error ? html`<${Callout} tone="warn" title="The replay failed">${r.error}</${Callout}>` : html`
      <div class="muted" style="font-size:13px">${r.verdict}</div>
      ${(s.live > 0 || s.backtest > 0) && html`<div class="chips">
        <span class="chip">Live trades <b>${s.live}</b></span><span class="chip">Backtest trades <b>${s.backtest}</b></span>
        <span class="chip">Matched <b>${s.matched}</b></span>
        ${isNum(s.entry_bps) && html`<span class="chip" title="Average of live entry minus backtest entry; positive is worse">Entries vs backtest <b class=${tone(-s.entry_bps)}>${costPct(s.entry_bps)}</b></span>`}
        ${isNum(s.exit_bps) && html`<span class="chip" title="Average over trades closed on both sides; positive is worse">Exits vs backtest <b class=${tone(-s.exit_bps)}>${costPct(s.exit_bps)}</b></span>`}
        ${isNum(s.exit_bps) && html`<span class="chip">Result live / backtest <b>${fmtR(s.r_live)} / ${fmtR(s.r_backtest)}</b></span>`}
      </div>`}
      ${r.rows.length > 0 && html`<div class="table-wrap"><table class="t compact"><thead><tr><th>Entered</th><th>Side</th><th class="r">Live entry → exit</th><th class="r">Backtest entry → exit</th><th class="r">Entry</th><th class="r">Exit</th><th class="r">R live / backtest</th><th>Result</th></tr></thead>
        <tbody>${r.rows.map((row) => {
          const leg = row.live || row.backtest;
          const [t, label] = PAIR[row.status];
          return html`<tr><td class="muted">${fmtTime(leg.entry_ts)}</td><td><${SideChip} side=${leg.side} /></td>
            <td class="r num">${legText(row.live)}</td><td class="r num">${legText(row.backtest)}</td>
            <td class=${cx("r num", tone(-row.entry_bps))}>${costPct(row.entry_bps)}</td><td class=${cx("r num", tone(-row.exit_bps))}>${costPct(row.exit_bps)}</td>
            <td class="r num">${fmtR(row.live?.r)} / ${fmtR(row.backtest?.r)}</td><td><${Badge} tone=${t}>${label}</${Badge}></td></tr>`;
        })}</tbody></table></div>`}
      ${s.missed > 0 && html`<div class="faint" style="font-size:12px">A skipped trade usually means the bot was stopped, a portfolio limit blocked it (the replay trades this coin alone), or Delta rejected the order. <${Link} to="/activity">Activity</${Link}> shows what happened at that time.</div>`}`}
  </div>`;
}

function CompareCard({ data, reload }) {
  const c = data.compare;
  const [days, setDays] = useState(c?.days || 7);
  const busy = /Replaying/.test(data.busy || "");
  const run = () => act(() => api("/api/checks/compare", { method: "POST", body: { days } }),
    { ok: "Replaying the same days now", okBody: "The result shows here in a minute or two.", refresh: false }).then(reload);
  const slots = Object.entries(c?.slots || {});
  return html`<${Card} title="Live vs backtest" sub=${c ? `Last run ${timeAgo(c.ran_at)}, covering ${c.days} days. Runs by itself once a week.` : "Runs by itself once a week."}
    actions=${html`<${Seg} size="sm" value=${days} onChange=${setDays} options=${[{ value: 7, label: "7 days" }, { value: 30, label: "30 days" }]} />
      <${Button} size="sm" icon="refresh" loading=${busy} disabled=${busy} onClick=${run}>Check now</${Button}>`}>
    <div class="stack">
      <div class="faint" style="font-size:12.5px">Replays the same days on the testnet prices the demo bot saw, then pairs each live trade with the backtest's. In the Entry and Exit columns, a positive % means the live fill was worse.</div>
      ${slots.length ? slots.map(([tag, r]) => html`<${CompareSlot} key=${tag} r=${r} />`)
        : html`<${Empty} icon="history" title=${c ? "Nothing to compare" : "Not run yet"} body=${c ? "No coin was on or traded in this window." : "The first check runs a few minutes after the server starts."} />`}
    </div>
  </${Card}>`;
}

export default function Checks() {
  const [data, setData] = useState(null);
  const [failed, setFailed] = useState("");
  const load = () => api("/api/checks").then((r) => { setData(r); setFailed(""); }).catch((e) => setFailed(e.message));
  useEffect(() => { load(); const t = setInterval(load, 10000); return () => clearInterval(t); }, []);
  const slots = data?.slots || [];
  const watched = slots.filter((s) => s.enabled || s.paused);
  const off = slots.filter((s) => !s.enabled && !s.paused).map((s) => coinMeta(s.symbol).base);
  const rules = data?.rules;
  return html`<div class="stack">
    <div class="page-head"><div><h2>Strategy checks</h2><p>Two automatic checks on the demo bot: is each coin's strategy behaving like its own backtest, and is the bot trading the way the backtest says it should?</p></div></div>
    ${failed && html`<${Callout} tone="warn" title="Couldn't load the checks">${failed}</${Callout}>`}
    ${data?.busy && html`<${Callout} icon="clock">${data.busy}…</${Callout}>`}
    <${Card} title="Strategy health" sub=${rules ? `Live losing streak and drawdown against ${rules.sims.toLocaleString()} simulated runs of each coin's last ${rules.baseline_days} days of backtest trades` : ""}>
      <div class="stack">
        ${watched.length ? html`<div class="grid" style="grid-template-columns:repeat(auto-fill,minmax(min(300px,100%),1fr));gap:12px">${watched.map((s) => html`<${HealthCard} key=${s.tag} s=${s} />`)}</div>`
          : html`<${Empty} icon="target" title=${data ? "No coins are trading" : "Loading…"} body="Switch a coin on in Strategies and it is checked here." />`}
        ${rules && html`<div class="faint" style="font-size:12px;line-height:1.55">A coin is marked unusual when its streak or drawdown shows up in fewer than 1 in ${Math.round(1 / rules.watch)} runs. It is switched off for new entries below ${Math.round(rules.pause * 1000)} in 1,000, after at least ${rules.min_live_trades} trades; open trades keep their stops. ${off.length ? `Off, so not checked: ${off.join(", ")}.` : ""}</div>`}
      </div>
    </${Card}>
    ${data && html`<${CompareCard} data=${data} reload=${load} />`}
  </div>`;
}
