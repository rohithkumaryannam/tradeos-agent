# Strategy research — 2026-12-25: smart trailing stop

`smart_trail_atr` (off by default, `strategies/_smart.py`) gives any strategy
without its own trail a stop that follows the best price instead of a fixed
target. Average return over 180 days on BTC, ETH, SOL and XRP, 1% risk:

| Strategy | Current | 4 x ATR | 8 x ATR |
| --- | ---: | ---: | ---: |
| darkknight_sol | +3.0% | +6.3% | +8.8% |
| time_series_momentum | -10.9% | -2.3% | +2.0% |
| donchian_breakout | -44.6% | -35.9% | -11.9% |
| bb_squeeze_breakout | -58.6% | -40.9% | -36.6% |
| btc_trend_pullback | -51.9% | -27.8% | -40.1% |
| rsi2_connors | -11.3% | -30.1% | -8.3% |
| supertrend | -45.9% | -55.9% | -42.3% |
| ny_4h_orb | -102.4% | -100.0% | -100.1% |
| mean_reversion | -14.5% | -21.0% | -21.1% |
| mean_reversion_scalp | -6.4% | -29.2% | -29.5% |
| btc_bms | -82.6% | -90.8% | -90.8% |
| mastermind | -82.5% | -84.9% | -84.1% |
| ema_crossover | -87.5% | -99.1% | -97.9% |
| range_fakeout_reversal | -17.0% | -89.5% | -74.1% |

One 180-day window with no hold-out: a guide to what to paper test, not proof.

---

# Strategy research — 2026-12-25: Donchian Breakout 15m on XRP

Goal: a smarter exit for Donchian Breakout. Result: **no exit change passed;
filtering the entries did.** Entries and exits were replayed on six coins from
late 2023 or 2024, with 5 bps fee + 2 bps slippage per side.

- Exits tried with the same entries: other targets, break-even, locked profit,
  ATR and channel trailing stops. None beat the fixed 8R target on 4 of 6
  coins to the end of 2025 with a smaller drawdown.
- What passed: take a breakout only with the 4-hour trend (`with_4h_trend`),
  only with a stop at least 0.93% away (`min_stop_pct`), target 20R
  (`fallback_tp_mult`). Chosen on data to the end of 2025.

Through the app's own engine, $10,000, 1% risk, compounding:

| Coin | Current: return / worst DD | Filtered: return / worst DD | Filtered, double costs |
| --- | ---: | ---: | ---: |
| XRP | -74.7% / 80.6% | +24.5% / 35.3% | +4.4% |
| BTC | -84.3% / 88.4% | +31.6% / 40.3% | +17.5% |
| ETH | -61.5% / 79.6% | +50.0% / 43.5% | +22.4% |
| SOL | -30.8% / 57.7% | -13.8% / 56.9% | -31.9% |
| DOGE | -17.7% / 66.3% | +92.2% / 38.2% | +51.3% |
| ADA | -80.7% / 81.0% | +29.4% / 44.3% | -1.5% |

Limits: only 7% of filtered XRP trades win and the longest losing run is 27.
XRP in 2026 is break-even (+0R over 53 trades). The filters are off by default.

---

# Strategy research — 2026-12-15: BTC BMS and setups like it

Goal: BTC BMS made +15% in its first five days on paper. Find out whether that
is skill, and find more setups of its kind: a trend, a price level, a
rejection candle there, a close stop, and winners left to run. Result: **the
+15% was luck, and two related setups are worth paper trading.**

## BTC BMS itself

- The paper result is genuine: replaying the same days gives the same 11 BTC
  trades and +12.3%. Two trades of about 10 times their risk made all of it.
- Over all Delta India history (BTC from December 2023, the others from
  February-April 2024) the same rules lose on every coin. $10,000, 1% risk per
  trade without compounding, 5 bps fee + 2 bps slippage per side. R is the
  amount risked on a trade, PF the profit factor:

| Coin | Trades | Win rate | PF | Average trade | PF before costs |
| --- | ---: | ---: | ---: | ---: | ---: |
| BTC | 2,361 | 20% | 0.26 | -0.53R | 0.94 |
| ETH | 2,141 | 23% | 0.38 | -0.43R | 1.09 |
| SOL | 1,969 | 26% | 0.42 | -0.36R | 0.97 |
| XRP | 1,884 | 26% | 0.45 | -0.35R | 1.09 |
| DOGE | 2,023 | 27% | 0.34 | -0.51R | 0.93 |
| ADA | 1,765 | 27% | 0.39 | -0.53R | 0.94 |

- Before costs the entries break even. Costs then sink it: half of the BTC
  stops are closer than 0.39%, and a round trip costs 0.14%, so a typical
  trade gives up more than a third of its risk before it starts.
- In the replay no 5-day stretch on BTC reached +15%, out of 4,304 (one
  starting every 6 hours).

## The search

- Rules: BMS, order block, fair value gap, liquidity sweep, break and retest,
  supply and demand, pin bar, inside bar, engulfing at the EMA20, change of
  character, and higher low. Long and short, default settings, no tuning.
- Round 1: the 11 rules with 3 exits on 5m, 15m, 30m, 1h and 4h candles, six
  coins pooled, data to the end of 2025 only. 165 setups.
- Round 2 aimed at costs: the same rules, only with the 4-hour trend, only
  with a stop more than 0.93% away (costs at most 15% of the risk), and either
  a 4 x ATR trailing stop or a 10R target. 110 setups.
- Pass rule, fixed before any result: at least 150 trades, profit factor 1.15,
  4 of 6 coins profitable and a weekly t-statistic of 2.5. **None of the 275
  passed.** After costs, the average round 1 trade lost 0.47R on 5m, 0.25R on
  15m, 0.12R on 30m and 0.09R on 1h, and made 0.02R on 4h.
- A looser shortlist, for paper trading only (200 trades, profit factor 1.3,
  4 of 6 coins), left six. Each then got a single look at 2026, which had been
  kept aside. To hold up it needed a profit factor of 1.10, 4 of 6 coins
  profitable and a profit with doubled costs:

| Setup | PF to 2025 | PF 2026 | Trades 2026 | Coins up | |
| --- | ---: | ---: | ---: | ---: | --- |
| BMS 30m, 4h trend, 4 x ATR trail | 1.35 | 1.77 | 197 | 4 of 6 | added: BMS Trend 30m |
| Engulfing at EMA20 4h, swing trail | 1.30 | 1.84 | 216 | 5 of 6 | added: Engulfing Pullback 4H |
| Engulfing at EMA20 5m, 4h trend, 10R | 1.36 | 1.48 | 106 | 5 of 6 | left out, see below |
| BMS 1h, 4h trend, 4 x ATR trail | 1.53 | 0.88 | 90 | 2 of 6 | failed |
| Change of character 4h, 4h trend, 4 x ATR trail | 1.48 | 1.07 | 145 | 3 of 6 | failed |
| Order block 4h, 4h trend, 4 x ATR trail | 1.65 | 0.86 | 121 | 2 of 6 | failed |

- The 5m engulfing setup was left out because DOGE alone made 63% of its 2026
  profit, and a 5m strategy cannot load enough candles to work out the 4h trend.
- Against 60 runs of random entries with the same direction, stop distance and
  exit, BMS Trend beat all 60 and Engulfing Pullback beat 58.

## Results of the two, through the app's own engine

All history, compounding, 1% risk per trade:

| Setup | Coin | Trades | Win rate | PF | Return | Worst DD | Return, double costs | 2026 |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| BMS Trend 30m | BTC | 72 | 38% | 1.47 | +16.0% | 10.2% | +8.9% | +26.1R |
| BMS Trend 30m | ETH | 85 | 36% | 1.70 | +31.0% | 8.6% | +21.5% | +21.0R |
| BMS Trend 30m | SOL | 82 | 30% | 1.72 | +30.7% | 10.3% | +22.5% | +14.2R |
| BMS Trend 30m | XRP | 85 | 29% | 0.88 | -6.2% | 17.6% | -12.5% | -2.1R |
| BMS Trend 30m | DOGE | 78 | 35% | 1.33 | +14.0% | 18.0% | +7.0% | +2.3R |
| BMS Trend 30m | ADA | 115 | 41% | 1.76 | +44.9% | 9.9% | +33.7% | +9.2R |
| Engulfing Pullback 4H | BTC | 100 | 30% | 1.43 | +24.2% | 17.3% | +13.2% | +21.6R |
| Engulfing Pullback 4H | ETH | 104 | 26% | 1.49 | +27.8% | 23.9% | +17.5% | +42.7R |
| Engulfing Pullback 4H | SOL | 88 | 33% | 1.93 | +49.3% | 11.4% | +41.3% | +30.7R |
| Engulfing Pullback 4H | XRP | 90 | 28% | 1.76 | +40.8% | 23.0% | +32.0% | -4.7R |
| Engulfing Pullback 4H | DOGE | 86 | 28% | 1.23 | +9.4% | 20.3% | +4.2% | +3.7R |
| Engulfing Pullback 4H | ADA | 73 | 25% | 1.41 | +17.1% | 12.7% | +13.0% | +12.4R |

All coins together: BMS Trend made +0.24R per trade over 517 trades (profit
factor 1.48), Engulfing Pullback +0.33R over 541 (1.53).

## Limits

- **Selection.** Both come from 275 tries and a shortlist rule that was
  loosened after nothing met the first one. Some of their result is luck.
- **2026 was a falling market.** Shorts made 72% of BMS Trend's 2026 gain and
  all of Engulfing Pullback's, whose longs lost 18.7R. Neither has been seen
  in a long rise with out-of-sample data.
- **Few big trades.** Without its 5 best trades BMS Trend keeps +56R of +124R,
  and Engulfing Pullback +35R of +178R.
- **Long losing runs.** Only 35% and 28% of trades win. The longest run of
  losses on one coin was 17 and 14.
- **Neighbours.** BMS Trend still makes money with a 2.5 to 6 x ATR trail and
  a closest stop of 0 to 1.5%, but not on 15m candles, and not in 2026 on 1h.
- They are slower than BTC BMS: about 3 trades per coin per month.
- Funding, liquidation and liquidity are not modelled.

## What changed

- New strategies `bms_trend` (30m) and `engulfing_pullback` (4h), on the shared
  base in `strategies/_rules.py`. A rule there can now place its own stop price.
- When a strategy runs on a timeframe other than the demo bot's own, the bot
  now loads as many candles as that strategy needs. BMS Trend needs 3,202.

---

# Strategy research — 2026-12-15: published rules, profit factor 3 screen

Goal: find 50+ published strategies with a profit factor of at least 3 and
paper trade them. Result: **30 setups passed, not 50.** They are in
`data/paper_presets.json`, and the Paper Lab adds them in one click. Passing
here is a filter on the past, not proof: read the limits below before
trusting any of them.

## Method

- Sources: well-known published rule sets (books, journals, practitioner
  research). Each strategy file names its source. Background reading:
  [Catching Crypto Trends](https://ideas.repec.org/p/chf/rpseri/rp2580.html)
  (Zarattini, Pagani and Barbon, 2025);
  [The Seasonality of Bitcoin](https://quantpedia.com/the-seasonality-of-bitcoin/)
  (Quantpedia); a test of almost 15,000 crypto rules,
  [Annals of Operations Research](https://link.springer.com/article/10.1007/s10479-019-03357-1)
  (2019); the day-of-week effect,
  [Caporale and Plastun](https://econpapers.repec.org/RePEc:eee:finlet:v:31:y:2019:i:c:p:78-92)
  (2019); and an out-of-sample warning,
  [Robust Edge or Backtest Illusion?](https://enigma.or.id/index.php/economy/article/download/133/208/).
- Candidates: 27 new rule sets, plus the 6 existing strategies that run on
  1h, 4h or 1d candles (Donchian Trend, Time-Series Momentum, Trend Combo
  4H, Donchian Breakout, DarkKnight SOL and SMA-50 Trend). The rule sets
  are Turtle 20/10 and 55/20; moving-average crosses 20/100, 50/200, 5/150,
  price/50 and price/200; Keltner and Bollinger breakouts; MACD; ADX/DMI;
  Parabolic SAR; Aroon; Hull MA; KAMA; Chandelier; Heikin-Ashi; Vortex; TRIX;
  Elder Impulse; absolute momentum over 14, 30 and 60 candles; OBV; CCI; IBS;
  crash rebound; Bollinger reversion; Connors' down-streak and Double Seven;
  stochastic pullback; Raschke's Holy Grail; the 21:00-23:00 UTC Bitcoin
  session; and the Monday hold. Each ran with its published default settings
  only, with no tuning.
- Grid: every candidate on BTC, ETH, SOL, XRP, DOGE and ADA, on 1h, 4h and
  1d candles where supported, long only and long + short. That is 1,236
  backtests.
- Engine: the same `simulate()` the Backtest Lab and Paper Lab use, with
  all Delta India history (BTC from 2023-12-29, the others from Feb-Apr 2024),
  $10,000, 1% risk per trade, 5 bps fee + 2 bps slippage per side,
  closed-candle signals, next-open fills and exits like the demo account.
  Daily setups start as soon as their own warm-up allows instead of after
  300 candles, so they get the full window.
- Pass rule, fixed before any result: profit factor of at least 3, at least
  10 trades, profitable in both halves of the window, and a profit factor of
  at least 2 with doubled costs (10 + 4 bps).

## Results

- Of 1,171 backtests with at least 10 trades: 470 (40%) lost money (profit
  factor under 1), 134 had a profit factor of 2 or more, and 46 had 3 or
  more. 30 of those 46 also passed the halves and doubled-cost checks.
- The typical strategy is far below 3: the median profit factor of each
  strategy across coins and timeframes is 0.7 to 1.8. Donchian Trend 1.84,
  Trend Combo 4H 1.60 and TRIX 1.41 lead.
- Never reached a pass: MACD, ADX/DMI, Parabolic SAR, KAMA, Vortex, OBV,
  IBS, Bollinger reversion, down-streak, Double Seven, stochastic pullback,
  Holy Grail, the evening session (median profit factor 0.72 after costs),
  the Monday hold (0.94), and the existing strategies other than Donchian
  Trend. Their modules were not added.

The 30 setups that passed, with profit factor (PF) measured on all history;
"without best 3" is the net profit in dollars without the 3 best trades:

| Setup | Coin | Candles | PF | Trades | Return | 1st half | 2nd half | Worst DD | PF, double costs | Without best 3 |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Turtle 55/20 L+S | XRP | 1d | 10.02 | 10 | +27.1% | +18.0% | +7.8% | 7.7% | 9.84 | +89 |
| Momentum 60 | XRP | 1d | 8.84 | 34 | +32.5% | +31.7% | +0.6% | 11.9% | 8.31 | -186 |
| Donchian 20 | XRP | 1d | 8.37 | 16 | +64.5% | +61.4% | +1.9% | 17.5% | 8.04 | -506 |
| Turtle 20/10 | XRP | 1d | 8.36 | 11 | +52.2% | +50.9% | +0.9% | 9.9% | 8.19 | -594 |
| Bollinger Breakout | XRP | 1d | 8.05 | 14 | +28.7% | +27.6% | +0.9% | 5.6% | 7.86 | -228 |
| Crash Rebound | ETH | 4h | 7.79 | 16 | +3.5% | +2.6% | +0.9% | 0.9% | 6.93 | +156 |
| CCI Trend | XRP | 1d | 7.35 | 30 | +22.3% | +19.4% | +2.4% | 1.8% | 6.87 | +141 |
| Keltner Breakout L+S | XRP | 1d | 6.68 | 12 | +25.5% | +22.6% | +2.4% | 6.2% | 6.56 | -222 |
| TRIX Trend L+S | ETH | 1d | 6.53 | 12 | +15.1% | +10.4% | +5.0% | 3.6% | 6.42 | +529 |
| Turtle 20/10 | DOGE | 1d | 5.30 | 11 | +18.2% | +17.6% | +0.5% | 5.4% | 5.18 | -262 |
| MA price vs 200 L+S | XRP | 1d | 4.94 | 13 | +20.7% | +18.2% | +2.0% | 18.2% | 4.84 | -480 |
| MA price vs 50 | XRP | 1d | 4.89 | 29 | +30.7% | +29.8% | +0.6% | 10.6% | 4.71 | -788 |
| Turtle 55/20 L+S | ETH | 1d | 4.88 | 14 | +15.2% | +10.2% | +3.4% | 3.6% | 4.75 | +354 |
| Chandelier Breakout | SOL | 1d | 4.77 | 15 | +4.6% | +3.1% | +1.4% | 1.5% | 4.50 | +45 |
| Heikin-Ashi Trend L+S | DOGE | 1d | 4.10 | 17 | +5.2% | +4.9% | +0.3% | 1.6% | 3.90 | -126 |
| Momentum 60 L+S | ETH | 1d | 4.07 | 20 | +8.6% | +2.2% | +6.4% | 1.8% | 3.85 | +93 |
| Turtle 20/10 L+S | DOGE | 1d | 4.01 | 26 | +24.1% | +18.4% | +4.7% | 5.5% | 3.92 | +186 |
| Turtle 20/10 L+S | XRP | 1d | 3.96 | 27 | +50.1% | +42.3% | +5.5% | 9.9% | 3.87 | -757 |
| Bollinger Breakout L+S | DOGE | 1d | 3.88 | 29 | +19.2% | +15.4% | +2.9% | 2.8% | 3.79 | +217 |
| MA 5/150 L+S | XRP | 1d | 3.84 | 15 | +19.0% | +16.3% | +3.1% | 14.8% | 3.79 | -655 |
| Momentum 60 L+S | ADA | 1d | 3.84 | 20 | +16.1% | +10.6% | +6.1% | 6.9% | 3.77 | -91 |
| Donchian 10 | XRP | 1d | 3.83 | 41 | +107.1% | +95.9% | +5.3% | 14.9% | 3.64 | -1,356 |
| Crash Rebound | XRP | 4h | 3.42 | 21 | +4.5% | +4.4% | +0.1% | 1.2% | 3.25 | +187 |
| MA 20/100 L+S | ETH | 1d | 3.30 | 15 | +10.5% | +4.2% | +6.2% | 3.4% | 3.24 | +122 |
| Turtle 55/20 | XRP | 4h | 3.22 | 42 | +125.6% | +109.6% | +7.6% | 22.0% | 3.10 | -3,587 |
| Elder Impulse L+S | XRP | 1d | 3.20 | 66 | +30.9% | +29.3% | +1.1% | 8.8% | 3.07 | -668 |
| Elder Impulse L+S | SOL | 1d | 3.09 | 65 | +14.9% | +3.5% | +10.8% | 2.0% | 2.94 | +622 |
| Aroon Trend L+S | DOGE | 1d | 3.06 | 18 | +13.0% | +9.2% | +3.5% | 4.2% | 3.02 | -196 |
| Turtle 55/20 L+S | BTC | 1d | 3.04 | 15 | +11.5% | +4.2% | +7.0% | 3.8% | 2.93 | -206 |
| Hull Trend L+S | XRP | 1d | 3.02 | 23 | +19.8% | +25.0% | +1.4% | 8.7% | 2.95 | -943 |

## Limits

- **Selection.** 30 passes out of 1,236 tries (2.4%) is roughly what luck
  alone produces when you scan this many fat-tailed trend systems. Expect
  most of them to paper trade at a profit factor well under 3. Paper trading
  is how to find out which, if any, are real.
- **One coin, one rally.** 16 of the 30 trade XRP, and most of their profit
  is the same November 2024 - January 2025 rise. BTC passed only once
  (Turtle 55/20, profit factor 3.04).
- **Fading.** The median return was +17.8% in the first half and +2.7% in the
  second half. The second halves only just passed.
- **Few big trades.** 18 of the 30 lose money without their 3 best trades.
  Daily setups average under 20 trades in nearly 3 years.
- Funding, liquidation and liquidity are not modelled. Paper Lab prices are
  Delta's real market, but the demo account trades on testnet.

## What changed

- 13 new strategy modules on a shared base (`strategies/_rules.py`): ATR
  stop, optional Chandelier trail, closed candles, and exits that act even
  when an exchange stop is resting.
- `data/paper_presets.json` holds the 30 setups and their backtest numbers.
  The Paper Lab's "Researched strategies" card, or
  `POST /api/paper-lab/presets`, starts every preset that is not running yet.
- The Paper Lab allows 100 tests (was 60). Tests on the same coin and
  timeframe now share one candle download per cycle: 90 tests made 8
  requests per cycle against Delta's live API.

---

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
