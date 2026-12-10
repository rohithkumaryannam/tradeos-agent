# Strategy research — 2026-12-10

Goal: find strategies worth paper testing next to Trend Combo 4H. Result: one
new strategy (`donchian_trend`) and one existing strategy on a slower timeframe
(`time_series_momentum` on 1d) passed, alongside Trend Combo itself. Passing
here earns a paper test, not real money.

## Method

- Data: all Delta India history, no gaps: BTCUSD from 2023-12-29, ETHUSD from
  2024-02-06, SOLUSD from 2024-04-08, in 1h, 4h and 1d candles.
- Engine: the Backtest Lab's `simulate()` with the production risk limits
  (`config.yaml`), $10,000, 1% risk per trade, 5 bps fee + 2 bps slippage per
  side, closed-candle signals, next-open fills, exits by the exchange bracket.
- Each strategy ran on each coin over the full window, then its first and
  second halves separately. Default settings only.
- Pass rule, fixed before any result: full-window return above zero on at least
  2 of 3 coins, average return above zero in both halves, combined profit
  factor of at least 1.2, at least 30 trades, worst drawdown no more than 30%.
  Strategies that passed were re-run with doubled costs (10 + 5 bps per side).
- Sources for the candidates: Zarattini, Pagani and Barbon,
  [Catching Crypto Trends](https://ideas.repec.org/p/chf/rpseri/rp2580.html)
  (2025, daily Donchian trend models); Grayscale,
  [The Trend is Your Friend](https://research.grayscale.com/reports/the-trend-is-your-friend-managing-bitcoins-volatility-with-momentum-signals)
  (2023, 20/100-day moving-average cross); Larry Williams' volatility breakout
  (community write-ups only; no peer-reviewed crypto evidence found).

## Results

Averages across BTC, ETH and SOL. Full windows run from Feb–Apr 2024 to
2026-12-10 (daily Time-Series Momentum needs 300 candles of warm-up, so its
window starts 2024-10-24).

| Strategy | Candles | Return | 1st half | 2nd half | Profit factor | Trades | Worst DD | Doubled costs | Verdict |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| Trend Combo 4H (demo bot) | 4h | +36.0% | +11.3% | +22.8% | 1.96 | 356 | 8.3% | +31.3% | pass |
| Donchian Trend, 20 days, long only | 1d | +5.4% | +4.4% | +1.1% | 1.53 | 71 | 8.4% | +4.8% | pass, weak |
| Donchian Trend, 20 days, long + short | 1d | +14.2% | +0.8% | +13.4% | 1.64 | 147 | 7.7% | +12.8% | pass |
| Time-Series Momentum (existing) | 1d | +9.0% | +2.1% | +6.9% | 2.06 | 84 | 4.4% | +8.5% | pass |
| Ichimoku Trend 9/26/52 | 4h | +21.9% | +20.2% | +2.8% | 1.28 | 316 | 19.9% | 2nd half −2.9% | fail |
| Ichimoku Trend 9/26/52 | 1d | −1.4% | 0.0% | −1.3% | 0.86 | 46 | 7.2% | | fail |
| Volatility Breakout, k 0.5, 5-day filter | 1h | −5.3% | +3.0% | −7.1% | 0.96 | 971 | 20.8% | | fail |

Also failed: Volatility Breakout long only (−3.0%) and without the filter
(−14.9%); a 20/100-day moving-average cross held like spot (−6.6%, SOL −42.7%);
and these existing strategies on 4h or 1d candles: Donchian Breakout, 4h
Time-Series Momentum, Supertrend, BB Squeeze Breakout, RSI-2 and DarkKnight.

Donchian Trend's other lookbacks, run to check the idea holds rather than to
pick a default: 10 days +18.3% (pass), 30 days +4.9% (pass), 60 days +1.2%
(fail, 25 trades); 30 days with shorts +14.8% (pass).

## Limits

- 24 setups were tested, so some passes can be luck. Everything that passed is
  slow trend following, which matches the published evidence; the hourly
  breakout and most 4h strategies failed once costs were paid.
- Trend following lives on a few big moves. Without its 3 best trades, Donchian
  Trend lost money on most coins; Trend Combo stayed profitable on BTC and ETH.
- Donchian Trend with shorts made nearly all of its gain in the 2026 fall (first
  half +0.8%). The paper is long only, so the default stays long only.
- About three years of data with one big rise and one big fall. Funding,
  liquidation and liquidity are not modelled.

## What changed

- New strategy `donchian_trend` (1d; `lookback` 20, `shorts` off).
- Paper Lab allows 60 tests (was 50), for Donchian Trend (long only, and long
  + short) and daily Time-Series Momentum on BTC, ETH and SOL.
- Volatility Breakout and Ichimoku were not added.

---

# Strategy research and implementation — 2026-10-16

Two candidates were selected for transparent rules, published evidence for their
strategy families, and compatibility with this single-venue futures bot. They
are **not the internet's proven best strategies**, and neither guarantees profit.
Parameters were fixed before running the comparison; no parameter search was
performed. The new candidates were not activated on the running account.

## Evidence and limits

- [Liu & Tsyvinski, Risks and Returns of Cryptocurrency](https://www.nber.org/papers/w24877)
  reports a time-series momentum effect in its historical cryptocurrency sample.
  This supports investigating directional momentum; it does not validate our
  hourly horizons, filters, stops, or current Delta execution.
- [Moskowitz, Ooi & Pedersen, Time Series Momentum](https://www.aqr.com/Insights/Research/Journal-Article/Time-Series-Momentum)
  and [Hurst, Ooi & Pedersen, A Century of Evidence on Trend-Following Investing](https://www.aqr.com/insights/research/journal-article/a-century-of-evidence-on-trend-following-investing)
  provide broader historical evidence for trend following. Their markets,
  holding periods, portfolios, and implementations differ from this bot.
- [Corbet et al., The effectiveness of technical trading rules in cryptocurrency markets](https://doras.dcu.ie/25053/)
  studied moving-average and range-breakout rules, with stronger findings for
  moving averages. This is not evidence that our Donchian variant is best.
- [Hudson & Urquhart, Technical trading and cryptocurrencies](https://link.springer.com/article/10.1007/s10479-019-03357-1)
  examined many technical rules, including channel breakouts. Its positive
  historical findings come with a material counterpoint: Bitcoin predictability
  did not survive the paper's out-of-sample period.

These are primary research sources. No influencer win-rate claims were used.
Both selected strategies are trend followers and can lose together in sideways
markets. They do not constitute an independently diversified portfolio.

## Exact implemented rules

### 1. Donchian breakout (`donchian_breakout`)

- Defaults: 1-hour bars; supported alternatives 4h and 1d.
- Long: completed close above the **previous** 55 bars' highest high, above a
  rising EMA200. Short: mirrored conditions below the previous lowest low and
  a falling EMA200. The signal bar is excluded from channel calculations.
- Stop: 2 × ATR14 from the signal close. Target: 3 times the stop distance.
- Strategy exit: long closes below the prior 20-bar low, or short closes above
  the prior 20-bar high. This can exit before the exchange bracket.
- Parameters: `entry_period`, `exit_period`, `trend_period`, `atr_period`,
  `stop_atr`, `reward_r`. Defaults: 55, 20, 200, 14, 2, 3.

### 2. Time-series momentum (`time_series_momentum`)

- Defaults: 1-hour bars; supported alternatives 4h and 1d.
- Long: all price changes across 24, 72, and 168 completed bars exceed +0.5 ATR14,
  with close above EMA200. Short: all changes below −0.5 ATR14 and close below
  EMA200. On hourly data these horizons correspond to 1, 3, and 7 days.
- Stop/target: the same 2 × ATR stop and 3R target.
- Strategy exit: the shortest-horizon change reaches/crosses zero, or close
  crosses the EMA200 against the position. This can exit before the bracket.
- Parameters: `horizons`, `trend_period`, `atr_period`, `min_move_atr`,
  `stop_atr`, `reward_r`. Defaults: [24,72,168], 200, 14, 0.5, 2, 3.

The exact ATR, EMA, horizon, and target choices are engineering defaults, not
parameters proved profitable by the papers. The target distance is a payoff
rule, not a forecast of expected reward. Both strategies reject chasing an entry
more than 0.5 ATR away from the signal close. Sizing and portfolio limits remain
in the shared risk engine. Missing bars and unsupported timeframes block signals.

## Reproduce the comparison

```bash
.venv/bin/python research.py --download --days 180
# Reuse downloaded data (no network):
.venv/bin/python research.py
```

Data: public Delta India perpetual OHLC, downloaded in chunks of at most 1,000
candles per request, without credentials. See the
[Delta historical candle API](https://docs.delta.exchange/#get-historical-ohlc-candles).
The downloader checks contiguous timestamps and the expected total, drops the
unfinished candle, and stores each dataset under `data/research/`. SHA-256 hashes
of the datasets are recorded in `data/strategy_comparison.json`.

Each strategy/market is simulated separately, with $10,000 starting equity,
0.5% planned risk per entry, and a 2× gross leverage limit. The original EMA9/20
strategy is included as a baseline. These settings intentionally differ from
those of the running demo account; these returns are not account forecasts.

Reports include the full sample after a 250-bar warmup and a separate simulation
on the last 30% of bars. Earlier bars supply indicator warmup for that later
simulation; positions and equity are reset at its boundary. This chronological
holdout is a diagnostic, not formal statistical validation. Inspecting it to
choose a market/strategy or to change parameters uses up its independence.

Signals are generated after a bar closes and filled at the **next open**. Costs:
5 basis points fee plus 2 basis points adverse slippage per side, illustrative
assumptions that can be changed with CLI flags. Stops take precedence when both
brackets touch; gap-through stops fill at the opening price. Drawdown is measured
at candle closes, including unrealized P&L and estimated closing fees. Intrabar
drawdown can be larger. Funding, liquidation, available liquidity, and market
impact are not modeled. The separate spot buy-and-hold figure is not risk-matched.

### Observed later-period results

| Market | Donchian net | Momentum net | EMA9/20 baseline net |
| --- | ---: | ---: | ---: |
| BTCUSD | −5.58% | −3.06% | −0.50% |
| ETHUSD | −4.12% | −0.34% | +0.37% |
| SOLUSD | −1.89% | +4.96% | +3.43% |

These figures are from the report produced on 2026-10-16, using the last 30% of
180 days of hourly history. Exact times, trades, drawdown, fees, parameters, and
source hashes are in the JSON report and dashboard Strategy lab. Donchian had
only 20–22 trades per market in this segment. Momentum had 44–57.

**Conclusion:** the test does not establish two profitable strategies. Donchian
lost on all three instruments; momentum was positive only on SOL. Selecting SOL
because of that result would itself introduce selection bias. Forward paper
testing and independent data are needed before treating either as an edge.

## Use in TradeOS

The Strategy lab exposes each candidate with a “Select … · 1h” button. Selection
requires every position to be flat and preserves Paper/Delta Demo and Auto/Manual
mode. It selects the strategy's default hourly timeframe and clears stale chart
and pending-signal state. It does not switch the current bot automatically.

For an isolated paper configuration, set:

```yaml
mode: PAPER
market: { symbol: BTCUSD, resolution: 1h, lookback: 300 }
strategy: { name: donchian_breakout, params: {} }
# Or: strategy: { name: time_series_momentum, params: {} }
```

Replay a plain OHLC JSON array using the shared simulation engine:

```bash
.venv/bin/python run.py --backtest candles.json --symbol BTCUSD \
  --strategy time_series_momentum --resolution 1h --contract-size 0.001 \
  --fee-bps 5 --slippage-bps 2 --report /tmp/momentum.json
```

Changing strategies or restarting while positions exist must not be used as a
way to discard their history or reset loss budgets. Existing production-readiness
limitations documented in README still apply.
