# RESEARCH REPORT: unattended run of 2026-12-05

Gate profile: **TradeDay FastPass 50K End of Day** (the only one). Markets: MES, M2K, MYM, MCL, MNQ. The holdout (last 20% of each market's days) was not opened and nothing was computed on it.

## 1. Summary: did anything pass?

**No. Nothing passed, and nothing came close.** 171 entry-setup variants were run on five markets (MES, M2K, MYM, MCL, MNQ) and compared with random direction at the same entry times. Only 2 beat random by the pre-registered margin (the buying/selling pressure setup on M2K and MYM), which is about what chance alone produces from 171 tries. No filter helped either one. One (MYM) reached validation with an expected value of +$38 per attempt on screening data, and on out-of-sample data it lost money: -$884 at 1 contract and -$13,014 at the traded size over 497 days. It passed the 21-day evaluation 24% of the time against 22% for the matched zero-edge baseline, and no funded account survived 60 days. It failed 6 of 9 gates and every stress test. **There is no strategy here to buy an evaluation for.** 323 of the 1,000 trials were used; the holdout was not opened.

## 2. Data bought, cost, data issues, MNQ noise check

| Market | 1-minute data bought | Bars (all contracts) | Cost |
|---|---|---|---|
| MES | 2021-12-01 to 2026-12-01 | 2,630,208 | $9.89 |
| MYM | 2021-12-01 to 2026-12-01 | 2,130,790 | $7.81 |
| M2K | 2021-12-01 to 2026-11-01 | 1,983,778 | $7.30 |
| MNQ | 2021-12-01 to 2026-12-01 | 2,851,321 | $10.63 |
| MCL | 2021-12-01 to 2026-12-01 | 3,473,927 | $16.58 |
| **Total for this run** | | | **$52.21** |

| | USD |
|---|---|
| Databento credits at the start of the project | 61.99 |
| Spent before this run (test month and the feasibility screen) | 0.71 |
| Spent in this run (pre-approved: up to $56) | 52.21 |
| **Total spent** | **52.92** |
| **Credits left** | **9.07** |

Every purchase is listed in `docs/DATA_SPEND.md`. Full data checks: `docs/DATA_CHECKS_2026-12-05.md`.

| Market | Research days | Screening | Validation | Excluded bad days | Holdout (locked, not read) | Rolls in the research days | Bad-tick days |
|---|---|---|---|---|---|---|---|
| MES | 1034 | 498 | 498 | 38 | 259 | 16 | 0 |
| M2K | 1034 | 498 | 497 | 39 | 259 | 16 | 1 |
| MYM | 1034 | 498 | 497 | 39 | 259 | 16 | 1 |
| MCL | 1033 | 516 | 516 | 1 | 258 | 48 | 1 |
| MNQ | 1034 | 498 | 498 | 38 | 259 | 16 | 0 |

**Data issues:**

- **Roll bug, fixed.** On the 5-year files the continuous series stopped rolling after the December 2025 contract (one-digit contract years were read as 2016 and 2017 instead of 2026 and 2027). Fixed, with a regression test, and the series was rebuilt from the stored contracts with no new download. The index micros now show 20 rolls over 5 years and MCL 60, as expected. The affected stretch was inside the holdout period.
- **Excluded days.** 38 or 39 research days per index micro, almost all exchange half days (fewer than 60% of the regular-session bars), and 1 for MCL. They are listed in `docs/DATA_CHECKS_2026-12-05.md`.
- **2025-04-07** was excluded on M2K, MYM and MCL by the bad-tick rule. It was a real news whipsaw, not bad data; the rule was applied as written. It stays in for MES and MNQ.
- **No missing trading days, no zero or negative prices** after back-adjustment (lowest MCL price 13.05), and the first regular-session bar is on time on 99.8% of days or more.
- Databento flagged a few Sunday-evening sessions as "degraded" quality (2021-12-05, 2022-01-02, 2022-11-06 and others it did not list). They were not excluded: the checks above found nothing wrong on research days.
- MCL has 516 screening and 516 validation days against 498 for the index micros, because its half days are kept.

**MNQ noise check** (screening days only; middle stop of 0.25 ADR):

| Market | Median 1-minute range | Median stop | Stop in 1-minute ranges | Costs as share of stop | Days tradable at $200 / $300 / $400 | Verdict |
|---|---|---|---|---|---|---|
| MES | $12.50 | $75 | 6x | 5.3% | 100% / 100% / 100% | feasible |
| M2K | $6.50 | $44 | 7x | 5.6% | 100% / 100% / 100% | feasible |
| MYM | $8.00 | $54 | 7x | 4.6% | 100% / 100% / 100% | feasible |
| MCL | $10.00 | $56 | 6x | 6.2% | 100% / 100% / 100% | feasible |
| MNQ | $20.00 | $124 | 6x | 2.0% | 92% / 100% / 100% | feasible |

## 3. FastPass 50K EOD profile and gates used

Please check these against the plan page.

| FastPass 50K EOD profile | Evaluation | Funded (Sim) |
|---|---|---|
| Price | $99 sale ($248 regular), one-time, no activation fee | - |
| Profit target | $3,000 | none (no milestones) |
| Trailing max drawdown | $2,000, END OF DAY | $2,000, END OF DAY |
| When the floor is checked | at the session close only | at the session close only |
| Drawdown lock at the starting balance | not published: headline = keeps trailing; other reading also reported | same |
| Position limit | 5 contracts (50 micros) | 2 contracts (20 micros), +1 per $2,000 of EOD profit (capped at 5: Claude's pick) |
| Consistency | 45% | 45% |
| Minimum trading days | 3 | 5 to payout |
| Payout rules | - | 5 profitable days of $150+; $250 minimum, $1,500 maximum per cycle; split 80% |
| Daily loss limit | none | none |
| Flat-by time (unchanged) | 15:50 CT; the backtest is flat at the regular-session end | same |

| Gate (every one must be met, strict reading, out-of-sample validation trades) | Value |
|---|---|
| Out-of-sample trades | at least 200 |
| Profit after costs | yes, at 1 contract and at the traded size |
| **Speed gate:** evaluation pass rate | at least 60% within 21 trading days (later = fail) |
| Pass rate above the matched zero-edge baseline | at least 20 points |
| Deflated Sharpe (lifetime trial count) | at least 0.95 |
| PBO | at most 0.5 |
| EV per attempt at $99 | above $0 |
| **Activity floor** | trades on at least 60% of validation days |
| **Recency gate** | profitable after costs over the last 252 validation days |
| Also required | stress tests and the look-ahead check |

| Other settings | Value |
|---|---|
| Costs | $1.50 per micro round turn, 1 tick of slippage per side, per contract |
| Per-trade risk tested | $200, $300, $400 (slippage and commission included) |
| Simulation horizons | evaluation 21 trading days; funded 60 trading days |
| Split | 40% screening, 40% validation, 20% holdout (locked) |
| Trial budget | 1,000 across 5 markets |

## 4. Idea bank audit

The idea bank (`research/IDEA_BANK.md`) was committed before any real-data result existed: 26 entry setups (46 variants), 21 filter states in 10 families, 18 exits, and 36 sizing / daily-risk settings.

| Component | Source |
|---|---|
| setup `orb` (Opening range breakout) | GENERAL (classic). Also REPO: day-trader-skill uses a 15-minute opening range; OLD BOT: its research screened an ORB on MNQ with different rules (34 trades, inconclusive) |
| setup `orb_vol` (Opening range breakout with volume confirmation) | REPO: day-trader-skill (trader-scanner / trader-entry: 15-minute range, first close beyond it, `--min-volume-x`). Their rule is long-only for stocks; both directions here |
| setup `orb_fade` (Opening range failed breakout) | GENERAL (classic) |
| setup `vwap_rev` (VWAP reversion) | GENERAL (classic). Also REPO: Vibe-Trading alpha101 #41 (price vs VWAP); OLD BOT: its research screened a VWAP reversion on MNQ with different rules |
| setup `vwap_pullback` (VWAP trend pullback) | GENERAL (classic) |
| setup `gap_fade` (Overnight gap fade) | GENERAL (classic overnight/gap behaviour) |
| setup `gap_go` (Overnight gap continuation) | GENERAL (classic overnight/gap behaviour) |
| setup `pdh_break` (Prior-day high/low breakout) | GENERAL (classic prior-day level reaction) |
| setup `pdh_fade` (Prior-day high/low rejection) | GENERAL (classic prior-day level reaction) |
| setup `on_break` (Overnight range breakout) | GENERAL (classic overnight behaviour) |
| setup `on_fade` (Overnight range rejection) | GENERAL (classic overnight behaviour) |
| setup `tod_mom` (Time-of-day momentum) | GENERAL (published intraday momentum effect: the first half-hour predicts the last) |
| setup `nr_break` (Volatility contraction then expansion) | GENERAL (classic) |
| setup `extreme_fade` (Mean reversion after a range extreme) | GENERAL (classic). Also REPO: Vibe-Trading gtja191 #46/#71 (stretch from the mean) |
| setup `ts_mom` (Intraday trend (time-series momentum)) | GENERAL (classic trend) |
| setup `open_drive` (Opening drive) | GENERAL (classic time-of-day effect) |
| setup `vp_div` (Volume-price divergence) | REPO: Vibe-Trading alpha101 #6/#12, qlib158 CORR (price extremes on fading volume) |
| setup `climax_fade` (Volume climax fade) | REPO: Vibe-Trading qlib158 WVMA / alpha101 #1 (volatility bursts) |
| setup `clv_pressure` (Buying/selling pressure) | REPO: Vibe-Trading gtja191 #60 (close location x volume, accumulation/distribution) |
| setup `persist` (Run persistence) | REPO: Vibe-Trading alpha101 #9 (follow when recent changes all share a sign) |
| setup `rsi_rev` (Short-horizon RSI reversal) | REPO: Vibe-Trading gtja191 #63 (6-bar RSI; #79/#67 are longer windows) |
| setup `boll_fade` (Short Bollinger fade) | REPO: Vibe-Trading gtja191 #4 (2-bar mean against the 8-bar mean plus/minus its standard deviation) |
| setup `wick_reject` (Rejection wick at a fresh extreme) | REPO: Vibe-Trading qlib158 KLOW2 / KUP2 (wick share of the bar range) |
| setup `burst_go` (Range burst continuation) | REPO: Vibe-Trading gtja191 #188 (bar range against its recent average; #109 is the ratio form) |
| setup `vol_surge_rev` (High-volume short-term reversal) | REPO: Vibe-Trading alpha101 #7 (same as gtja191 #180) and gtja191 #85 |
| setup `aroon` (Aroon freshness momentum) | REPO: Vibe-Trading gtja191 #133 (qlib158 IMXD is similar) |
| filter `regime` (Trend or chop regime) | REPO: claude-trading-skills (market-regime idea; their inputs are cross-asset ratios we do not have, so the efficiency ratio of our own closes is used) |
| filter `vol` (Volatility regime) | REPO: claude-trading-skills (volatility zones; they use VIX, we use our own ADR); Vibe-Trading gtja191 #161 (ATR) |
| filter `tod` (Time-of-day window) | GENERAL (classic time-of-day effect) |
| filter `dow` (Day of week) | GENERAL (classic calendar effect, weak prior) |
| filter `close_loc` (Prior-day close location) | GENERAL (classic). Also REPO: Vibe-Trading close-location factors (gtja191 #2) |
| filter `gap` (Overnight gap size) | GENERAL (classic overnight/gap behaviour) |
| filter `daily_trend` (Daily trend alignment) | REPO: claude-trading-skills (trend stack / exposure rules) |
| filter `on_range` (Overnight range size) | GENERAL (classic overnight behaviour) |
| filter `distribution` (Distribution-day count) | REPO: claude-trading-skills (market-top-detector: O'Neil distribution days, 25-session expiry) |
| filter `index_agree` (Index agreement (breadth proxy)) | REPO: claude-trading-skills (market-breadth idea). Their breadth data is excluded (see the provenance audit), so this uses our own four index micros |

**Repos that contributed nothing to the menu:**

- ProjectX-Trading-Bot (MadeByDiesel): its entries need order-flow delta, which 1-minute OHLCV does not contain.
- last30days-skill: social-sentiment research; no intraday price rule and no point-in-time history.
- TradingAgents: multi-agent stock ratings by LLM; no rule that can be backtested, and LLM calls are barred from the research loop.
- daily_stock_analysis: a Telegram alert pattern for stocks; no strategy logic.
- Kronos: candlestick forecasting model; skipped on Connor's instruction.
- project-x-py, projectx-api, async_rithmic, example-api-trading-strategy: broker/API clients; execution plumbing only.
- nautilus_trader, vectorbt: backtesting engines; no strategy ideas taken.
- propfirm-calculator, prop-firm-sim (LuxAlgo), prop-firm-simulator: prop-rule maths and simulators; used for the simulator design and the cross-check, not for entries.
- pypbo: overfitting statistics; no strategy ideas.
- NinjaTrader8 (MicroTrends), SmartStrategies: NinjaTrader execution frameworks; no strategy ideas.
- TradeNote, trade-journal: trade journals; no strategy ideas.
- NinjaKing (the old bot): contributed exclusions only: its five failed approaches are barred (docs/PRIOR_BOT_REVIEW.md).

**Deferred to a next session (not run, not counted):**

- KDJ J-line reversal (Vibe-Trading gtja191 #28): near-duplicate of `rsi_rev`; one oscillator is enough for this budget.
- Williams accumulation/distribution divergence (gtja191 #3): weaker rationale intraday and overlaps `clv_pressure`.
- Ease-of-movement fade (gtja191 #9): noisy on 1-minute volume; lower-priority rationale.
- Body-to-range conviction filter (alpha101 #101): a bar-shape filter with a low prior; would add 2 filter states per survivor.
- Fade a stretched high above its 20-bar mean (alpha101 #23): overlaps `boll_fade` and `rsi_rev`.
- Rescaled-range / return-skew regime filters (gtja191 #165/#183/#166): the menu already has trend/chop and volatility regimes.
- Two-losses-in-a-row cooldown (claude-trading-skills circuit breaker): would double the Stage C risk grid (36 to 72 settings per survivor) and break the budget.
- Partial exits / scale-outs: the engine models one position with one exit.
- Opening-range midpoint stop (day-trader-skill default): stops here are in ADR units so one rule fits every market; a structure-based stop is a separate exit family.
- Kronos candlestick forecast as an entry filter: skipped on Connor's instruction.

**Dropped for the activity floor before Stage A, by reasoning (not run, not counted):**

- `gap_fade gap=0.5`: an opening gap of half an average day's range is a rare event, far below 60% of days.
- `gap_go gap=0.5`: same gap test as gap_fade gap=0.5.
- `extreme_fade k=0.75`: price 0.75 of an average day's range from the open happens on a minority of days.
- `extreme_fade k=1.0`: price a full average day's range from the open happens on a small minority of days.

**Dropped by the measured activity pre-check** (raw signal on fewer than 60% of screening days; not run, not counted): 59 setup-market combinations.

| Setup | Parameters | Markets dropped (signal days) |
|---|---|---|
| vwap_pullback | trend_min=90 | MES (58%), M2K (59%), MYM (58%), MCL (58%), MNQ (58%) |
| gap_fade | gap=0.25 | MES (53%), M2K (49%), MYM (52%), MNQ (51%) |
| gap_go | gap=0.25 | MES (53%), M2K (49%), MYM (52%), MNQ (51%) |
| pdh_break | - | MES (49%), M2K (54%), MYM (51%), MCL (39%), MNQ (51%) |
| nr_break | box_min=30, k=0.12 | MES (56%), MCL (41%) |
| nr_break | box_min=60, k=0.18 | MES (50%), MYM (55%), MCL (31%), MNQ (58%) |
| open_drive | k=0.08 | MES (52%), MCL (49%), MNQ (56%) |
| open_drive | k=0.12 | MES (32%), M2K (47%), MYM (43%), MCL (32%), MNQ (38%) |
| climax_fade | k=4.0 | MES (54%), MNQ (33%) |
| clv_pressure | win=60 | MES (24%), M2K (43%), MYM (34%), MCL (38%), MNQ (23%) |
| wick_reject | n=24, wick=0.6 | MES (59%), M2K (55%), MCL (46%), MNQ (56%) |
| burst_go | k=2.5 | MES (25%), M2K (20%), MYM (24%), MCL (28%), MNQ (20%) |
| burst_go | k=3.0 | MES (10%), M2K (8%), MYM (11%), MCL (13%), MNQ (10%) |
| orb_vol | vol_x=1.5 | M2K (39%), MYM (53%), MNQ (51%) |
| vwap_rev | z=2.5 | M2K (46%) |
| vwap_pullback | trend_min=60 | MYM (59%), MNQ (60%) |

## 5. Funnel: counts per stage per market, and why things died

- **Trials used in this run:** 323 of the budget of 1,000.
- **Cumulative (lifetime) trial count on this dataset:** 323. The Deflated Sharpe uses this number.

| Market | A: variants in the menu | A: dropped by activity pre-check | A: run | A: advanced | B: entered | B: advanced | C: entered | C: finalists | Validation: entered | Winners |
|---|---|---|---|---|---|---|---|---|---|---|
| MES | 46 | 13 | 33 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| M2K | 46 | 11 | 35 | 1 | 1 | 1 | 1 | 0 | 0 | 0 |
| MYM | 46 | 11 | 35 | 1 | 1 | 1 | 1 | 1 | 1 | 0 |
| MCL | 46 | 10 | 36 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| MNQ | 46 | 14 | 32 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |

| Stage | Entered | Advanced | Died | Reasons for dying (a setup can fail several tests at once) |
|---|---|---|---|---|
| A: entry setups | 171 | 2 | 169 | lift over random below z 2.0 (169); no neighbour with lift (not a plateau) (154); lift not positive in both halves (132); no profit before costs (128) |
| B: context filters | 2 | 2 | 0 | - |
| C: exits, sizing and daily risk | 2 | 1 | 1 | no sizing / daily-risk setting with positive EV on a plateau (21-day evaluation) (1) |
| Validation, stress, prop fit, statistics | 1 | 0 | 1 | profit after costs (1); speed: pass rate 60%+ within 21 trading days (1); 20+ points over zero-edge (1); Deflated Sharpe 0.95+ (1); EV above $0 (1); recency: profitable in the last 12 months (1); stress tests (1) |

### Stage A: entry setups against matched random direction (screening data, 1 contract, fixed 1:1 exit)

Lift = expectancy before costs minus the random-direction baseline, in standard errors (z). Target first / stop first are the Time Machine counts; break-even at this exit is 50% target-first among trades that hit either.

| Market | Setup | Parameters | Trades | Active days | Target first | Stop first | Random: target first | Expectancy before costs | After costs | Lift (z) | Result |
|---|---|---|---|---|---|---|---|---|---|---|---|
| M2K | clv_pressure | win=20 | 1266 | 98% | 45% | 41% | 42% | +$2 | +$1 | 2.33 | **advanced** |
| MYM | clv_pressure | win=20 | 1250 | 98% | 47% | 41% | 43% | +$3 | +$2 | 2.11 | **advanced** |
| MCL | on_break | - | 448 | 87% | 51% | 44% | 46% | +$6 | +$4 | 1.94 | killed: lift over random below z 2.0; no neighbour with lift (not a plateau) |
| MES | persist | n=5 | 712 | 83% | 44% | 36% | 39% | +$4 | +$3 | 1.80 | killed: lift over random below z 2.0 |
| MES | ts_mom | look_min=60, k=0.3 | 1076 | 91% | 47% | 44% | 45% | +$3 | +$2 | 1.66 | killed: lift over random below z 2.0; lift not positive in both halves; no neighbour with lift (not a plateau) |
| MNQ | tod_mom | last_min=60 | 488 | 98% | 23% | 18% | 20% | +$8 | +$6 | 1.63 | killed: lift over random below z 2.0; no neighbour with lift (not a plateau) |
| MES | persist | n=4 | 1109 | 97% | 44% | 40% | 41% | +$3 | +$2 | 1.42 | killed: lift over random below z 2.0 |
| MCL | pdh_fade | - | 318 | 62% | 49% | 44% | 45% | +$5 | +$4 | 1.31 | killed: lift over random below z 2.0; no neighbour with lift (not a plateau) |
| MES | tod_mom | last_min=60 | 488 | 98% | 26% | 24% | 23% | +$2 | +$0 | 1.29 | killed: lift over random below z 2.0; no neighbour with lift (not a plateau) |
| MNQ | orb | range_min=60 | 461 | 93% | 48% | 42% | 45% | +$10 | +$9 | 1.20 | killed: lift over random below z 2.0; no neighbour with lift (not a plateau) |
| MES | orb | range_min=60 | 469 | 94% | 48% | 45% | 44% | +$3 | +$1 | 1.13 | killed: lift over random below z 2.0; no neighbour with lift (not a plateau) |
| MNQ | persist | n=5 | 788 | 88% | 41% | 36% | 39% | +$7 | +$5 | 1.09 | killed: lift over random below z 2.0; no neighbour with lift (not a plateau) |
| M2K | vwap_pullback | trend_min=60 | 315 | 63% | 47% | 39% | 42% | +$3 | +$2 | 1.09 | killed: lift over random below z 2.0; no neighbour with lift (not a plateau) |
| MCL | orb | range_min=30 | 504 | 98% | 50% | 47% | 47% | +$1 | -$0 | 0.88 | killed: lift over random below z 2.0; no neighbour with lift (not a plateau) |
| MYM | aroon | n=30 | 1326 | 98% | 46% | 43% | 44% | +$1 | -$0 | 0.88 | killed: lift over random below z 2.0; no neighbour with lift (not a plateau) |
| MNQ | on_break | - | 474 | 95% | 50% | 46% | 48% | +$7 | +$5 | 0.86 | killed: lift over random below z 2.0; no neighbour with lift (not a plateau) |
| M2K | persist | n=4 | 1151 | 98% | 42% | 40% | 41% | +$1 | -$0 | 0.81 | killed: lift over random below z 2.0; no neighbour with lift (not a plateau) |
| MYM | persist | n=5 | 763 | 86% | 43% | 38% | 40% | +$1 | -$0 | 0.80 | killed: lift over random below z 2.0; no neighbour with lift (not a plateau) |
| M2K | orb_vol | vol_x=1.0 | 366 | 73% | 50% | 45% | 47% | +$2 | +$0 | 0.79 | killed: lift over random below z 2.0; no neighbour with lift (not a plateau) |
| M2K | ts_mom | look_min=60, k=0.3 | 1070 | 94% | 44% | 43% | 43% | +$1 | -$1 | 0.75 | killed: lift over random below z 2.0; no neighbour with lift (not a plateau) |
| MCL | orb | range_min=15 | 505 | 98% | 50% | 48% | 48% | +$1 | -$0 | 0.70 | killed: lift over random below z 2.0; no neighbour with lift (not a plateau) |
| MCL | persist | n=4 | 1187 | 97% | 42% | 41% | 40% | -$0 | -$2 | 0.70 | killed: lift over random below z 2.0; no profit before costs; no neighbour with lift (not a plateau) |
| MNQ | climax_fade | k=3.0 | 463 | 67% | 40% | 35% | 37% | +$6 | +$4 | 0.68 | killed: lift over random below z 2.0; lift not positive in both halves; no neighbour with lift (not a plateau) |
| M2K | orb | range_min=60 | 445 | 89% | 44% | 43% | 43% | +$1 | -$0 | 0.67 | killed: lift over random below z 2.0; no neighbour with lift (not a plateau) |
| MNQ | persist | n=4 | 1175 | 98% | 42% | 41% | 42% | +$3 | +$1 | 0.65 | killed: lift over random below z 2.0; lift not positive in both halves |
| MCL | ts_mom | look_min=60, k=0.3 | 1222 | 94% | 44% | 44% | 42% | -$0 | -$2 | 0.65 | killed: lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| MYM | aroon | n=60 | 1166 | 98% | 43% | 41% | 42% | +$1 | -$1 | 0.63 | killed: lift over random below z 2.0; no neighbour with lift (not a plateau) |
| MYM | orb_vol | vol_x=1.0 | 438 | 88% | 51% | 46% | 48% | +$2 | +$0 | 0.62 | killed: lift over random below z 2.0; no neighbour with lift (not a plateau) |
| MNQ | orb | range_min=5 | 488 | 98% | 50% | 49% | 49% | +$5 | +$3 | 0.61 | killed: lift over random below z 2.0; lift not positive in both halves |
| MNQ | clv_pressure | win=20 | 1229 | 98% | 43% | 42% | 42% | +$3 | +$2 | 0.57 | killed: lift over random below z 2.0; lift not positive in both halves |
| MNQ | on_fade | - | 420 | 84% | 49% | 46% | 47% | +$3 | +$1 | 0.55 | killed: lift over random below z 2.0; no neighbour with lift (not a plateau) |
| M2K | nr_break | box_min=60, k=0.18 | 360 | 64% | 24% | 27% | 25% | +$1 | -$0 | 0.55 | killed: lift over random below z 2.0; lift not positive in both halves; no neighbour with lift (not a plateau) |
| MCL | orb | range_min=5 | 506 | 98% | 50% | 49% | 48% | +$0 | -$1 | 0.55 | killed: lift over random below z 2.0; no neighbour with lift (not a plateau) |
| MNQ | orb_fade | range_min=30 | 425 | 85% | 50% | 46% | 48% | +$4 | +$3 | 0.54 | killed: lift over random below z 2.0; no neighbour with lift (not a plateau) |
| MYM | orb_fade | range_min=15 | 451 | 91% | 49% | 48% | 48% | +$1 | -$1 | 0.52 | killed: lift over random below z 2.0; no neighbour with lift (not a plateau) |
| M2K | orb | range_min=5 | 488 | 98% | 50% | 49% | 48% | -$0 | -$2 | 0.52 | killed: lift over random below z 2.0; no profit before costs; no neighbour with lift (not a plateau) |
| MCL | orb_vol | vol_x=1.0 | 504 | 98% | 49% | 48% | 48% | +$1 | -$1 | 0.51 | killed: lift over random below z 2.0; no neighbour with lift (not a plateau) |
| MCL | clv_pressure | win=20 | 1366 | 98% | 43% | 45% | 43% | -$1 | -$2 | 0.50 | killed: lift over random below z 2.0; no profit before costs; no neighbour with lift (not a plateau) |
| M2K | on_break | - | 481 | 97% | 50% | 47% | 47% | +$0 | -$1 | 0.48 | killed: lift over random below z 2.0; no neighbour with lift (not a plateau) |
| MCL | ts_mom | look_min=30, k=0.3 | 1119 | 91% | 45% | 46% | 45% | -$0 | -$2 | 0.46 | killed: lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| MES | clv_pressure | win=20 | 1224 | 98% | 42% | 44% | 42% | -$1 | -$3 | 0.39 | killed: lift over random below z 2.0; no profit before costs; lift not positive in both halves |
| MES | orb_fade | range_min=15 | 449 | 90% | 48% | 49% | 47% | +$0 | -$1 | 0.39 | killed: lift over random below z 2.0; lift not positive in both halves; no neighbour with lift (not a plateau) |
| MES | aroon | n=60 | 1132 | 98% | 42% | 43% | 42% | -$1 | -$3 | 0.38 | killed: lift over random below z 2.0; no profit before costs; no neighbour with lift (not a plateau) |
| M2K | persist | n=5 | 764 | 87% | 39% | 38% | 37% | -$0 | -$2 | 0.37 | killed: lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| MNQ | ts_mom | look_min=60, k=0.3 | 1099 | 95% | 45% | 43% | 44% | +$2 | +$1 | 0.37 | killed: lift over random below z 2.0; no neighbour with lift (not a plateau) |
| M2K | orb_fade | range_min=30 | 433 | 87% | 47% | 47% | 46% | -$0 | -$2 | 0.37 | killed: lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| MNQ | boll_fade | k=1.3 | 1328 | 98% | 44% | 44% | 43% | -$0 | -$2 | 0.37 | killed: lift over random below z 2.0; no profit before costs; no neighbour with lift (not a plateau) |
| M2K | vol_surge_rev | rank=0.97 | 1037 | 98% | 37% | 37% | 36% | -$0 | -$2 | 0.35 | killed: lift over random below z 2.0; no profit before costs; no neighbour with lift (not a plateau) |
| MES | on_fade | - | 420 | 84% | 45% | 50% | 45% | -$2 | -$4 | 0.34 | killed: lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| MES | orb | range_min=30 | 483 | 97% | 48% | 49% | 47% | -$2 | -$3 | 0.31 | killed: lift over random below z 2.0; no profit before costs; lift not positive in both halves |
| MYM | nr_break | box_min=30, k=0.12 | 400 | 62% | 34% | 36% | 34% | +$0 | -$1 | 0.30 | killed: lift over random below z 2.0; lift not positive in both halves; no neighbour with lift (not a plateau) |
| MYM | persist | n=4 | 1165 | 98% | 43% | 43% | 43% | +$0 | -$1 | 0.27 | killed: lift over random below z 2.0; no neighbour with lift (not a plateau) |
| MYM | on_break | - | 462 | 93% | 48% | 47% | 47% | -$0 | -$2 | 0.26 | killed: lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| M2K | wick_reject | n=12, wick=0.6 | 474 | 73% | 32% | 31% | 30% | -$1 | -$2 | 0.25 | killed: lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| M2K | orb | range_min=30 | 477 | 96% | 48% | 48% | 47% | +$0 | -$1 | 0.23 | killed: lift over random below z 2.0; no neighbour with lift (not a plateau) |
| MCL | gap_go | gap=0.25 | 331 | 64% | 48% | 50% | 47% | -$2 | -$4 | 0.23 | killed: lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| MYM | tod_mom | last_min=60 | 487 | 98% | 24% | 25% | 24% | -$0 | -$2 | 0.22 | killed: lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| MNQ | nr_break | box_min=30, k=0.12 | 385 | 63% | 30% | 32% | 31% | +$0 | -$1 | 0.16 | killed: lift over random below z 2.0; lift not positive in both halves; no neighbour with lift (not a plateau) |
| MNQ | orb | range_min=30 | 479 | 96% | 48% | 48% | 48% | +$1 | -$1 | 0.16 | killed: lift over random below z 2.0; lift not positive in both halves |
| MCL | rsi_rev | n=6, lo=10 | 1110 | 95% | 41% | 42% | 40% | -$2 | -$3 | 0.15 | killed: lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| M2K | rsi_rev | n=6, lo=20 | 1316 | 98% | 43% | 43% | 43% | -$1 | -$2 | 0.15 | killed: lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| MYM | extreme_fade | k=0.5 | 343 | 69% | 44% | 44% | 43% | -$1 | -$3 | 0.14 | killed: lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| MYM | orb_fade | range_min=30 | 442 | 89% | 47% | 49% | 48% | -$0 | -$2 | 0.13 | killed: lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| MYM | orb | range_min=60 | 466 | 94% | 45% | 47% | 45% | -$1 | -$2 | 0.11 | killed: lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| MCL | wick_reject | n=12, wick=0.6 | 489 | 69% | 36% | 39% | 36% | -$2 | -$3 | 0.11 | killed: lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| MYM | wick_reject | n=24, wick=0.6 | 409 | 67% | 35% | 34% | 33% | -$1 | -$2 | 0.10 | killed: lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| MCL | orb_vol | vol_x=1.5 | 496 | 96% | 48% | 49% | 48% | -$0 | -$2 | 0.09 | killed: lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| MYM | ts_mom | look_min=60, k=0.3 | 1083 | 91% | 44% | 46% | 44% | -$1 | -$3 | 0.07 | killed: lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| MCL | aroon | n=30 | 1409 | 98% | 44% | 44% | 43% | -$1 | -$3 | 0.06 | killed: lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| MNQ | orb_fade | range_min=15 | 445 | 89% | 47% | 50% | 47% | -$4 | -$5 | 0.05 | killed: lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| MES | pdh_fade | - | 337 | 68% | 46% | 50% | 46% | -$4 | -$5 | 0.04 | killed: lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| M2K | orb_fade | range_min=15 | 427 | 86% | 47% | 50% | 47% | -$1 | -$2 | 0.04 | killed: lift over random below z 2.0; no profit before costs; no neighbour with lift (not a plateau) |
| MCL | vwap_pullback | trend_min=60 | 340 | 66% | 44% | 50% | 45% | -$2 | -$4 | 0.02 | killed: lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| MES | tod_mom | last_min=30 | 488 | 98% | 14% | 17% | 14% | -$3 | -$4 | 0.01 | killed: lift over random below z 2.0; no profit before costs; lift not positive in both halves |
| MYM | tod_mom | last_min=30 | 487 | 98% | 15% | 16% | 15% | -$1 | -$2 | -0.01 | killed: lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| MYM | wick_reject | n=12, wick=0.6 | 567 | 81% | 37% | 37% | 36% | -$1 | -$2 | -0.04 | killed: lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| MCL | aroon | n=60 | 1181 | 98% | 39% | 41% | 39% | -$2 | -$4 | -0.05 | killed: lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| M2K | orb | range_min=15 | 485 | 97% | 49% | 48% | 49% | +$0 | -$1 | -0.05 | killed: lift over random below z 2.0; lift not positive in both halves; no neighbour with lift (not a plateau) |
| MNQ | vp_div | vol_ratio=0.8 | 381 | 62% | 41% | 44% | 41% | -$5 | -$7 | -0.08 | killed: lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| MYM | vp_div | vol_ratio=0.8 | 494 | 74% | 44% | 46% | 44% | -$1 | -$3 | -0.08 | killed: lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| MCL | persist | n=5 | 728 | 81% | 37% | 41% | 37% | -$2 | -$4 | -0.09 | killed: lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| M2K | tod_mom | last_min=60 | 487 | 98% | 15% | 19% | 16% | -$1 | -$3 | -0.09 | killed: lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| M2K | boll_fade | k=1.3 | 1271 | 98% | 42% | 42% | 41% | -$1 | -$3 | -0.09 | killed: lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| M2K | climax_fade | k=4.0 | 500 | 73% | 31% | 34% | 32% | -$1 | -$3 | -0.12 | killed: lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| MCL | vol_surge_rev | rank=0.9 | 1348 | 98% | 41% | 45% | 42% | -$2 | -$4 | -0.13 | killed: lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| M2K | ts_mom | look_min=30, k=0.3 | 998 | 91% | 45% | 48% | 45% | -$1 | -$3 | -0.15 | killed: lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| MNQ | pdh_fade | - | 346 | 69% | 46% | 48% | 46% | -$4 | -$5 | -0.16 | killed: lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| MCL | vol_surge_rev | rank=0.97 | 1187 | 98% | 37% | 42% | 38% | -$3 | -$4 | -0.16 | killed: lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| MNQ | orb_vol | vol_x=1.0 | 453 | 91% | 49% | 49% | 50% | -$0 | -$2 | -0.17 | killed: lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| MNQ | ts_mom | look_min=30, k=0.3 | 992 | 88% | 46% | 47% | 47% | -$0 | -$2 | -0.18 | killed: lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| MNQ | orb | range_min=15 | 486 | 98% | 48% | 51% | 48% | -$4 | -$6 | -0.21 | killed: lift over random below z 2.0; no profit before costs; lift not positive in both halves |
| MYM | orb | range_min=30 | 480 | 96% | 47% | 50% | 48% | -$2 | -$3 | -0.21 | killed: lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| MYM | ts_mom | look_min=30, k=0.3 | 935 | 83% | 45% | 48% | 46% | -$1 | -$3 | -0.21 | killed: lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| MCL | gap_fade | gap=0.25 | 331 | 64% | 47% | 52% | 48% | -$3 | -$4 | -0.23 | killed: lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| MNQ | wick_reject | n=12, wick=0.6 | 485 | 70% | 34% | 36% | 34% | -$3 | -$5 | -0.24 | killed: lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| MES | aroon | n=30 | 1326 | 98% | 43% | 46% | 44% | -$3 | -$4 | -0.25 | killed: lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| MES | ts_mom | look_min=30, k=0.3 | 952 | 83% | 46% | 49% | 47% | -$3 | -$4 | -0.25 | killed: lift over random below z 2.0; no profit before costs; lift not positive in both halves |
| MES | vwap_pullback | trend_min=60 | 312 | 63% | 42% | 48% | 44% | -$5 | -$7 | -0.26 | killed: lift over random below z 2.0; no profit before costs; lift not positive in both halves |
| MNQ | extreme_fade | k=0.5 | 343 | 69% | 45% | 44% | 45% | -$2 | -$4 | -0.26 | killed: lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| MES | orb_fade | range_min=30 | 438 | 88% | 45% | 51% | 46% | -$4 | -$5 | -0.26 | killed: lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| MNQ | aroon | n=60 | 1125 | 98% | 40% | 42% | 41% | -$3 | -$4 | -0.26 | killed: lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| MYM | vwap_rev | z=2.0 | 1032 | 92% | 44% | 46% | 44% | -$2 | -$4 | -0.31 | killed: lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| M2K | boll_fade | k=1.0 | 1343 | 98% | 43% | 44% | 43% | -$1 | -$3 | -0.32 | killed: lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| M2K | aroon | n=30 | 1303 | 98% | 41% | 44% | 42% | -$1 | -$3 | -0.32 | killed: lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| M2K | climax_fade | k=3.0 | 705 | 88% | 32% | 37% | 34% | -$2 | -$3 | -0.33 | killed: lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| M2K | nr_break | box_min=30, k=0.12 | 438 | 70% | 27% | 29% | 28% | -$1 | -$3 | -0.35 | killed: lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| MYM | vwap_rev | z=2.5 | 549 | 65% | 42% | 46% | 43% | -$3 | -$4 | -0.38 | killed: lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| M2K | pdh_fade | - | 350 | 70% | 45% | 49% | 46% | -$2 | -$4 | -0.41 | killed: lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| MES | vol_surge_rev | rank=0.9 | 1277 | 98% | 41% | 45% | 42% | -$4 | -$6 | -0.42 | killed: lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| MNQ | vol_surge_rev | rank=0.9 | 1244 | 98% | 41% | 42% | 41% | -$3 | -$5 | -0.45 | killed: lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| MCL | orb_fade | range_min=30 | 467 | 91% | 45% | 51% | 46% | -$5 | -$6 | -0.45 | killed: lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| MCL | orb | range_min=60 | 491 | 95% | 44% | 49% | 45% | -$4 | -$5 | -0.47 | killed: lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| M2K | open_drive | k=0.08 | 324 | 65% | 47% | 52% | 49% | -$3 | -$4 | -0.48 | killed: lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| MYM | pdh_fade | - | 354 | 71% | 44% | 50% | 46% | -$3 | -$4 | -0.48 | killed: lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| M2K | aroon | n=60 | 1081 | 98% | 37% | 41% | 39% | -$1 | -$3 | -0.49 | killed: lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| MES | on_break | - | 465 | 93% | 46% | 51% | 47% | -$4 | -$6 | -0.51 | killed: lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| MES | orb_vol | vol_x=1.5 | 362 | 73% | 47% | 51% | 48% | -$4 | -$6 | -0.51 | killed: lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| MNQ | vwap_rev | z=2.0 | 1000 | 92% | 43% | 45% | 44% | -$4 | -$5 | -0.52 | killed: lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| MES | orb_vol | vol_x=1.0 | 478 | 96% | 47% | 50% | 48% | -$5 | -$6 | -0.52 | killed: lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| MCL | climax_fade | k=3.0 | 1132 | 97% | 38% | 43% | 40% | -$3 | -$5 | -0.52 | killed: lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| M2K | on_fade | - | 428 | 86% | 46% | 51% | 48% | -$2 | -$4 | -0.53 | killed: lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| MNQ | tod_mom | last_min=30 | 488 | 98% | 10% | 13% | 11% | -$5 | -$6 | -0.54 | killed: lift over random below z 2.0; no profit before costs; lift not positive in both halves |
| MES | orb | range_min=5 | 488 | 98% | 45% | 52% | 47% | -$6 | -$8 | -0.55 | killed: lift over random below z 2.0; no profit before costs; lift not positive in both halves |
| M2K | vol_surge_rev | rank=0.9 | 1183 | 98% | 38% | 41% | 39% | -$2 | -$3 | -0.55 | killed: lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| M2K | vp_div | vol_ratio=0.8 | 488 | 71% | 41% | 45% | 42% | -$3 | -$5 | -0.57 | killed: lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| MCL | vp_div | vol_ratio=0.8 | 410 | 61% | 37% | 44% | 39% | -$4 | -$6 | -0.60 | killed: lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| MCL | on_fade | - | 403 | 78% | 43% | 50% | 46% | -$4 | -$5 | -0.63 | killed: lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| MNQ | vwap_rev | z=2.5 | 472 | 60% | 43% | 47% | 44% | -$7 | -$9 | -0.63 | killed: lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| M2K | vwap_rev | z=2.0 | 838 | 85% | 40% | 45% | 42% | -$3 | -$4 | -0.64 | killed: lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| MCL | climax_fade | k=4.0 | 863 | 88% | 37% | 41% | 39% | -$3 | -$5 | -0.64 | killed: lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| MNQ | vol_surge_rev | rank=0.97 | 1097 | 98% | 38% | 40% | 39% | -$4 | -$5 | -0.65 | killed: lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| M2K | rsi_rev | n=6, lo=10 | 1096 | 97% | 39% | 42% | 40% | -$2 | -$4 | -0.66 | killed: lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| MES | vp_div | vol_ratio=0.8 | 453 | 70% | 39% | 49% | 41% | -$9 | -$10 | -0.67 | killed: lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| MYM | on_fade | - | 418 | 84% | 45% | 50% | 47% | -$3 | -$5 | -0.67 | killed: lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| MES | orb | range_min=15 | 488 | 98% | 46% | 52% | 48% | -$6 | -$7 | -0.70 | killed: lift over random below z 2.0; no profit before costs; lift not positive in both halves |
| MNQ | aroon | n=30 | 1319 | 98% | 43% | 44% | 44% | -$4 | -$5 | -0.73 | killed: lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| M2K | extreme_fade | k=0.5 | 372 | 75% | 42% | 48% | 44% | -$3 | -$4 | -0.76 | killed: lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| MYM | vol_surge_rev | rank=0.97 | 1164 | 98% | 40% | 43% | 41% | -$3 | -$4 | -0.77 | killed: lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| MES | wick_reject | n=12, wick=0.6 | 533 | 73% | 34% | 41% | 36% | -$6 | -$7 | -0.77 | killed: lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| MES | rsi_rev | n=6, lo=20 | 1322 | 98% | 43% | 47% | 44% | -$5 | -$6 | -0.81 | killed: lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| MCL | orb_fade | range_min=15 | 466 | 90% | 46% | 50% | 48% | -$5 | -$6 | -0.81 | killed: lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| MYM | orb | range_min=15 | 485 | 97% | 47% | 51% | 49% | -$4 | -$5 | -0.86 | killed: lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| MYM | vol_surge_rev | rank=0.9 | 1267 | 98% | 40% | 45% | 42% | -$3 | -$4 | -0.87 | killed: lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| MCL | boll_fade | k=1.3 | 1379 | 98% | 41% | 47% | 43% | -$4 | -$5 | -0.91 | killed: lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| MYM | rsi_rev | n=6, lo=20 | 1306 | 98% | 42% | 47% | 44% | -$3 | -$5 | -0.95 | killed: lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| MCL | boll_fade | k=1.0 | 1426 | 98% | 42% | 49% | 44% | -$4 | -$6 | -0.96 | killed: lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| MES | vol_surge_rev | rank=0.97 | 1174 | 98% | 39% | 45% | 41% | -$6 | -$7 | -1.00 | killed: lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| MCL | vwap_rev | z=2.5 | 835 | 84% | 41% | 49% | 44% | -$5 | -$7 | -1.04 | killed: lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| MCL | rsi_rev | n=6, lo=20 | 1376 | 98% | 41% | 47% | 43% | -$4 | -$5 | -1.04 | killed: lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| MNQ | boll_fade | k=1.0 | 1363 | 98% | 43% | 47% | 45% | -$6 | -$7 | -1.07 | killed: lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| MES | extreme_fade | k=0.5 | 333 | 67% | 40% | 49% | 44% | -$9 | -$10 | -1.10 | killed: lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| MNQ | rsi_rev | n=6, lo=20 | 1326 | 98% | 41% | 46% | 43% | -$8 | -$9 | -1.13 | killed: lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| MYM | open_drive | k=0.08 | 302 | 61% | 44% | 55% | 48% | -$6 | -$8 | -1.18 | killed: lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| MCL | tod_mom | last_min=30 | 502 | 97% | 12% | 16% | 12% | -$5 | -$7 | -1.18 | killed: lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| MYM | orb | range_min=5 | 488 | 98% | 44% | 54% | 48% | -$6 | -$8 | -1.26 | killed: lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| MYM | boll_fade | k=1.0 | 1343 | 98% | 42% | 48% | 44% | -$4 | -$5 | -1.27 | killed: lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| MYM | rsi_rev | n=6, lo=10 | 1143 | 97% | 40% | 46% | 42% | -$4 | -$5 | -1.30 | killed: lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| MYM | climax_fade | k=3.0 | 856 | 91% | 38% | 44% | 41% | -$4 | -$5 | -1.33 | killed: lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| MES | vwap_rev | z=2.5 | 603 | 71% | 40% | 50% | 44% | -$8 | -$9 | -1.40 | killed: lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| MES | boll_fade | k=1.3 | 1316 | 98% | 40% | 49% | 43% | -$7 | -$9 | -1.43 | killed: lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| MYM | boll_fade | k=1.3 | 1316 | 98% | 40% | 48% | 43% | -$4 | -$6 | -1.43 | killed: lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| MES | vwap_rev | z=2.0 | 1095 | 96% | 41% | 49% | 43% | -$7 | -$9 | -1.46 | killed: lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| MCL | extreme_fade | k=0.5 | 355 | 69% | 41% | 51% | 45% | -$7 | -$9 | -1.46 | killed: lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| MES | climax_fade | k=3.0 | 676 | 81% | 35% | 45% | 38% | -$8 | -$10 | -1.47 | killed: lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| MCL | vwap_rev | z=2.0 | 1274 | 97% | 42% | 49% | 45% | -$5 | -$6 | -1.51 | killed: lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| MES | rsi_rev | n=6, lo=10 | 1124 | 97% | 38% | 46% | 42% | -$7 | -$9 | -1.52 | killed: lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| M2K | tod_mom | last_min=30 | 487 | 98% | 6% | 11% | 8% | -$4 | -$5 | -1.70 | killed: lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| MYM | climax_fade | k=4.0 | 584 | 77% | 35% | 44% | 38% | -$6 | -$7 | -1.72 | killed: lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| MES | boll_fade | k=1.0 | 1357 | 98% | 41% | 49% | 44% | -$8 | -$9 | -1.94 | killed: lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| MNQ | rsi_rev | n=6, lo=10 | 1115 | 98% | 37% | 45% | 40% | -$13 | -$15 | -2.24 | killed: lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |
| MCL | tod_mom | last_min=60 | 504 | 98% | 16% | 26% | 20% | -$8 | -$9 | -2.27 | killed: lift over random below z 2.0; no profit before costs; lift not positive in both halves; no neighbour with lift (not a plateau) |

### Stage B: context filters (screening data)

EV = expected value per FastPass attempt (21-day evaluation, then 60 funded days) at $300 risk per trade.

| Market | Setup | No filter: trades / active days / after-cost expectancy / EV | Filters that helped | Filters rejected for the activity floor | Chosen | Chosen: trades / active / expectancy / EV / eval pass | Result |
|---|---|---|---|---|---|---|---|
| M2K | clv_pressure (win=20) | 1266 / 98% / +$1 / -$4 | none | 8 | none | 1266 / 98% / +$1 / -$4 / 11% | **advanced** |
| MYM | clv_pressure (win=20) | 1250 / 98% / +$2 / $18 | none | 7 | none | 1250 / 98% / +$2 / $18 / 12% | **advanced** |

### Stage C: exits, sizing and daily risk rules (screening data)

| Market | Setup | Filters | Chosen exit | EV on the exit plateau | Chosen sizing and daily risk rules | EV | Eval pass in 21 days | Blown / timed out | Avg contracts (eval / funded) | Pass rate with 120 days (information) | Result |
|---|---|---|---|---|---|---|---|---|---|---|---|
| M2K | clv_pressure (win=20) | none | bracket (stop=0.15, rr=2.0) | -$15 | risk per trade $400; daily profit cap $900; daily loss stop none; payout reserve $0 | $1 | 28% | 67% / 5% | 13.6 / 13.6 | 28% | killed: no sizing / daily-risk setting with positive EV on a plateau (21-day evaluation) |
| MYM | clv_pressure (win=20) | none | bracket (stop=0.15, rr=2.0) | $27 | risk per trade $400; daily profit cap $900; daily loss stop none; payout reserve $0 | $38 | 34% | 65% / 2% | 12.0 / 12.0 | 30% | **finalist** |

## 6. Finalists that met every gate

**None passed.**

## 7. Near-misses (NOT winners)

**NOT A WINNER. Failed: profit after costs, speed: pass rate 60%+ within 21 trading days, 20+ points over zero-edge, Deflated Sharpe 0.95+, EV above $0, recency: profitable in the last 12 months, stress tests.**

### MYM: Buying/selling pressure

- **Entry:** When volume-weighted close location over `win` minutes crosses above +0.25, go long; below -0.25, go short. Parameters: win=20.
- **Filters:** none.
- **Exit:** bracket (stop=0.15, rr=2.0).
- **Sizing and daily risk rules:** risk per trade $400; daily profit cap $900; daily loss stop none; payout reserve $0.
- **Out-of-sample (validation, walk-forward):** 1236 trades (2.49 per day), active on 100% of days, win rate 37%, annualised Sharpe -0.31.
- **Size used:** average 10.9 contracts in the evaluation, 10.9 at the funded limit. Result after costs: -$13,014 at evaluation size, -$13,108 at funded size, -$884 at 1 contract.
- **Recency (last 12 months of validation):** -$2,130 on 551 trades.

| FastPass 50K EOD two-stage simulation | Headline: floor keeps trailing (strict) | Floor locks at the starting balance |
|---|---|---|
| **Evaluation pass % within 21 trading days** | **24%** | 25% |
| Passing within 10 / 15 / 21 days | 14% / 20% / 24% | 14% / 21% / 25% |
| Median days to pass (of those that pass) | 9 | 10 |
| Blow rate / not passed by day 21 | 70% / 6% | 68% / 7% |
| Intraday dip to the floor during the evaluation (information) | 77% of attempts | 75% |
| Pass % if such a dip failed the account (information) | 21% | 22% |
| Funded survival % over 60 days, at funded size | 0% | 4% |
| Funded accounts with at least one payout | 27% | 28% |
| Expected payout per funded account (trader's share, 60 days) | $370 | $664 |
| Funded trades cut by the funded size limit | 1% | 0% |
| Intraday dip to the floor while funded (information) | 100% of accounts | 98% |
| **EV per attempt (at $99)** | **-$11** | +$66 |

- **With 120 trading days instead of 21 (information only, fails Connor's speed rule):** pass rate 28%, median 10 days to pass.
- **Matched zero-edge baseline (21 days):** passes 22% of the time; this strategy is +1 points from it.
- **Deflated Sharpe:** 0.00 with 323 lifetime trials. **PBO:** 0.27.
- **Look-ahead check (bars and breadth inputs):** passed.
- **FLAG: does not work at the funded size limits** (it loses money there or rarely reaches a payout).

| Gate (strict reading) | Met? |
|---|---|
| 200+ out-of-sample trades | yes |
| profit after costs | **no** |
| speed: pass rate 60%+ within 21 trading days | **no** |
| 20+ points over zero-edge | **no** |
| Deflated Sharpe 0.95+ | **no** |
| PBO 0.50 or less | yes |
| EV above $0 | **no** |
| activity: trades on 60%+ of days | yes |
| recency: profitable in the last 12 months | **no** |

| Stress test (validation data, evaluation size) | Trades | Result after costs | Still profitable? |
|---|---|---|---|
| 2x slippage | 1374 | -$41,586 | **no** |
| +$1 commission per round turn | 1376 | -$38,571 | **no** |
| entries delayed one bar | 1375 | -$17,142 | **no** |
| best 5% of trading days removed | - | -$61,770 | **no** |
| same rules on MES | 1307 | -$19,007 | **no** |
| same rules on MNQ | 1284 | -$6,174 | **no** |
| same rules on M2K | 1370 | -$37,632 | **no** |

| Removal test: component removed | Trades | Result after costs | EV | Keep it? |
|---|---|---|---|---|
| nothing (strategy as chosen in Stage C) | 1376 | -$22,149 | -$24 |  |
| profit target (stop and end-of-session exit only) | 1076 | -$3,585 | -$85 | **no: not worse without it** |
| daily risk rules (profit cap, daily stop, payout reserve) | 1376 | -$22,149 | -$44 | yes: worse without it |

- **LuxAlgo prop-firm-sim cross-check:** not run (only finalists that meet every gate are cross-checked).

### Killed in Stage C on screening data (NOT winners; never reached validation)

| Market | Setup | Filters | Exit | Best setting | Eval pass in 21 days | EV | Pass rate with 120 days (information; fails the speed rule) |
|---|---|---|---|---|---|---|---|
| M2K | clv_pressure (win=20) | none | bracket (stop=0.15, rr=2.0) | risk per trade $400; daily profit cap $900; daily loss stop none; payout reserve $0 | 28% | +$1 | 28% |

## 8. Everything decided during the run without you

You said: take the more conservative option, log it, continue. These are **my picks, not your decisions**; you can
overturn any of them. The full list with reasons is in `docs/DECISIONS_NEEDED.md` under "Made during unattended run
2026-12-05" (28 numbered items). The ones most likely to matter:

| # | What I picked | Why it matters |
|---|---|---|
| 1 | Intraday dips are not a gate, as you instructed, but every pass rate is shown beside the pass rate "if a dip failed the account" | On 2026-12-01 TradeDay's help centre was recorded as saying an intraday dip below the level fails an End of Day account. If that is right, the second number is the real one |
| 5 | Funded size scaling (+1 contract per $2,000) counts profit left in the account after payouts, and stops at 5 contracts | Neither detail is published; both are the stricter reading |
| 7 | Size = the most contracts whose stop-out (stop + exit slippage + commission) fits the risk cap; a trade is skipped if one contract already costs more | This is how "per-trade max risk, slippage included" was turned into code |
| 8 | "Only works at evaluation size" = loses money at the funded limit, or more than 25% of funded trades are cut by the limit and fewer than half of funded accounts reach a payout | My definition of your flag |
| 11 to 13 | Activity = share of days with a trade at the traded size; recency = last 252 validation days; profit gate at 1 contract and at the traded size | How your new gates were measured |
| 14, 15 | Filters and exits are ranked at $300 risk; Stage C tests $200 / $300 / $400 with daily profit cap none / $900 / $1,350, daily loss stop none / $600, payout reserve $0 / $1,000 | The grid is mine; you gave the risk levels |
| 16, 17 | Trades-per-day caps raised to 3 on the continuous-signal setups; four variants dropped by reasoning because they cannot trade on 60% of days | Changes to the menu, made before any real-data result |
| 18 | Outside breadth data excluded; a breadth proxy from our own four index micros used instead | The only free breadth history found is marked not point-in-time by its own source |
| 19 | Six ideas from the alpha library added, ten deferred to a next session | To stay inside the 1,000-trial budget |
| 20 | Stage D removes filters that do not earn their place; exit features and daily risk rules are tested and reported but not swapped | The walk-forward is built on the chosen exit |
| 23 | Bought all five markets at 5 years for $52.21 | Under your $56 pre-approval; the MCL fallback was not needed |
| 24, 25 | Bad-day rules: half days, holes over 30 minutes and bad ticks are excluded. 2025-04-07 was excluded on three markets by the bad-tick rule although it was a real news whipsaw | One day; I applied the rule as written rather than adjust it by hand |
| 26 | Data checks ran on research days only. The roll-adjusted series was built over the whole file, and one summary line I printed (bar count, last date, lowest adjusted price per market) covered the whole file | No strategy, signal or return was computed on holdout bars |
| 27 | Fixed a roll bug found on the 5-year files and rebuilt the series from the stored contracts | The series had stopped rolling after the December 2025 contract. No new download |
| 28 | Repaired the spend ledger after I ran a `git stash` while the download was still writing it | My mistake. Rebuilt from both copies and checked; please compare with the portal |

## 9. Housekeeping for you

1. **Rotate the old Tradovate API secret.** It is in the git history of the old bot at `reference/NinjaKing` (found
   on 2026-12-01; names only are in `docs/PRIOR_BOT_REVIEW.md`). Rotate it in Tradovate; the old repo's history
   cannot be trusted to stay private. I did not touch it.
2. **Fix line 1 of `.env`.** I checked the shape only, not the values: line 1 is an 18-character line of text with
   spaces and no `=` sign, so it is not a `NAME=value` line. That is what makes every run print "python-dotenv could
   not parse statement starting at line 1". Put a `#` in front of it or delete it. Lines 2 to 4 are fine
   (`DATABENTO_API_KEY` is set; the two Telegram values are empty).
3. **Compare the spend ledger with the Databento portal.** The ledger says $52.92 spent in total ($0.71 before this
   run, $52.21 in it) and $9.07 of the $61.99 credits left. These are Databento's own estimates taken just before
   each download, so the portal is the final word. Two reasons to check: the hung request from 2026-12-02 (about
   $0.015, never recorded), and the ledger repair in item 28 above. The credits expire about 2027-01-13.
4. **Back PropKilla up to a PRIVATE GitHub repo.** I did not push anything or create anything. Checked first:
   - `.env`, `data/store/` and `reference/` are gitignored (confirmed with `git check-ignore`), and none of them is
     tracked. `reference/README.md` and `.env.example` (empty values) are tracked on purpose.
   - No path that should be private was ever committed (108 distinct paths in the whole history).
   - A scan of the whole history for key-shaped strings (Databento keys, tokens, passwords, private keys) found none.
   - There is no git remote configured yet.

   Steps:
   1. On github.com: New repository, name `PropKilla`, **Private**, and do not add a README, licence or
      `.gitignore` (the repo already has them).
   2. In the project folder: `git remote add origin https://github.com/<your-username>/PropKilla.git`
   3. `git push -u origin main`
   4. On the repo page, check that it says Private and that there is no `.env`, no `data/store` and no
      `reference/` folder beyond its README.
   5. Later backups: `git push`.

   The bought market data (`data/store/`, about 60 MB per market) is **not** in git and so is not backed up by
   this. It cost $52.92 and the ledger refuses to buy a range twice, so copy that folder somewhere safe as well.

## 10. Recommended next steps

**Holdout test: no finalist qualifies.** Nothing met the gates, so there is nothing to test on the holdout. I
recommend keeping it locked. That is your decision.

**Do not buy an evaluation on the strength of this run.** The honest reading of the evidence:

- **The simple intraday setups in this menu show no edge on these five micros after costs.** Of 171 variants, 43
  made money before costs and 23 after costs on screening data, and only 2 beat random direction by 2 standard
  errors. Chance alone would give about 4.
- **Your speed rule is very demanding at these risk levels.** $3,000 in 21 trading days at $200 to $400 of risk per
  trade needs roughly 8 to 15 units of risk in net profit in a month. The matched zero-edge baseline passes about
  22% of the time in 21 days; the one finalist passed 24%, and 28% with 120 days. More time did not rescue it.
- **Under the strict drawdown reading, the funded stage is the harder half.** With the floor trailing forever and
  payouts shrinking the cushion, a strategy with no real edge at $400 risk per trade blew every funded account
  within 60 days. Whether the floor locks at the starting balance matters a great deal for funded value, and it is
  still unpublished.

Options, for you to choose from (my recommendation first):

1. **Ask TradeDay two questions before spending more research time** (recommended, costs nothing): does an
   intraday dip below the floor fail an End of Day account, and does the funded floor stop trailing at the starting
   balance? Both change the funded value of any strategy by a lot. In this run 77% of the finalist's evaluation
   attempts dipped to the floor intraday at least once.
2. **Run the deferred ideas and a different family of ideas with the 677 trials left.** The deferred list is in
   section 4. Ideas this menu did not cover: longer holds (overnight or multi-day, if a plan allows them),
   event-day rules (FOMC, CPI, month-end), cross-market signals between the index micros, and volatility-scaled
   position sizing. Every new trial adds to the lifetime count of 323, which raises the bar the Deflated Sharpe sets.
3. **Reconsider the speed gate.** A 21-day limit at $200 to $400 of risk rewards variance more than edge. If you
   would accept 40 to 60 trading days, lower-variance strategies become viable. Note that this would not have
   changed this run's result.
4. **Stop here and keep the money.** $9.07 of data credits are left and no evaluation fee has been spent.

Nothing in this run needs an urgent decision. The items that do need you are in section 9.
