# Idea bank, Round 2 (pre-registered 2026-12-06, before any Round 2 result)

Connor ordered Round 2 on 2026-12-06: new strategy types on the same 5 years of data (MES, M2K, MYM, MCL, MNQ),
TradeDay FastPass 50K EOD, 677 trials left of the lifetime 1,000. This file was committed before any Round 2
backtest was run on real data. The code is `research/round2.py`; the run settings are `config/round2.yaml`.
Nothing in either file changes after Stage A starts.

**What counts as a trial:** one parameter set on one market. A setup with 2 variants on 5 markets costs 10 trials.
Every filter, exit, sizing setting and removal test counts too. All of it is added to the lifetime ledger
(`research/trial_ledger_real.json`, 323 before this round) and the Deflated Sharpe uses the lifetime total.

## 1. Gates and rules for this round

| Item | Value | From |
|---|---|---|
| Account | TradeDay FastPass 50K EOD: $3,000 target, $2,000 end-of-day trailing drawdown, 45% consistency, 3 minimum days, 50 micros; funded 20 micros +10 per $2,000 of profit, 5 days of $150+ per payout, $250 to $1,500 per payout, 80/20 | Connor |
| Intraday dip to the drawdown floor | **Hard fail**, evaluation and funded | Connor 2026-12-06 |
| Drawdown lock at the starting balance | Unknown: both readings reported, headline = strict (keeps trailing) | Connor |
| Speed gate | 60% or more of simulated evaluations pass within **39 trading days**; later = fail | Connor 2026-12-06 |
| Activity gate | **1 trade per trading day or more on average** on validation data | Connor 2026-12-06 |
| Recency gate | profitable after costs on the last 12 months of validation data | Connor |
| Other gates | 200+ out-of-sample trades, profit after costs, pass rate 20 points above the matched zero-edge baseline, Deflated Sharpe 0.95+ (lifetime trials), PBO 0.50 or less, positive EV at $99 | `config/thresholds.yaml` |
| Costs | $1.50 per micro round turn, 1 tick of slippage per side | Connor |
| Sizing | per-trade risk $200 / $300 / $400 including slippage; evaluation up to 50 micros; funded at the funded limit | Connor |
| Data split | first 40% of days screening, next 40% validation, last 20% holdout (locked, never loaded) | Connor |
| Closed | Round 1's 26 setups (46 variants) and their filter and exit combinations: not retested, not tweaked | Connor |

## 2. Trial allocation (fixed now; a family's unused trials are not moved to another family)

One Stage A survivor needs 45 more trials to finish: Stage B 11 (8 filter states and up to 3 pairs), Stage C 28
(16 exits and 12 sizing settings), Stage D up to 6. Each family's cap is its Stage A cost plus whole runs of 45.

| # | Family | Code key | Setups | Stage A trials | Full runs paid for | Cap, all stages |
|---|---|---|---|---|---|---|
| 1 | Cross-market (index micros) | `xmkt` | 5 | 52 | 2 | 142 |
| 2 | Cross-sectional ranking | `xsec` | 6 | 45 | 1 | 90 |
| 3 | Sessions | `sess` | 4 | 40 | 1 | 85 |
| 4 | Scheduled events | `event` | 0 (filter only) | 0 | 0 | 0 |
| 5 | Intraday momentum | `imom` | 1 | 10 | 1 | 55 |
| 6 | Regime switching | `regime` | 2 | 20 | 1 | 65 |
| 7 | Time Machine | (method) | the Stage A test | 0 | 0 | 0 |
| 8 | Machine learning | `ml` | 1 (8 configurations) | 40 | 2 | 130 (Connor's cap: 150) |
| 9 | Kronos | `kronos` | 1 | 8 | 1 short run of 21 | 30 (Connor's cap) |
| 10 | Other documented effects | `other` | 1 | 10 | 1 | 55 |
| | **Allocated** | | **21 setups** | **225** | **10** | **652** |
| | Left unallocated on purpose (cannot pay for one more run) | | | | | 25 |
| | **Round 2 budget** | | | | | **677** |

- **A survivor starts only if its family can pay for its whole run.** Survivors are taken in order of Stage A lift
  (z). If a family's cap has no room for another full run, the next survivor of that family is stopped after
  Stage A and reported as "passed Stage A, not started (cap)". It is never called a winner. This rule exists so
  that trials are not spent on half-finished candidates.
- Kronos's cap of 30 cannot pay for a full run, so its survivor (at most one) gets a short run: no filters, the 16
  exits, the 3 risk sizes only, 2 removal tests.
- A setup that the activity pre-check drops costs nothing, so a family may use fewer Stage A trials than listed.

## 3. The funnel (same as Round 1, with the new gates)

- **Stage A (screening data): the Time Machine test.** Each setup alone with one fixed exit: a stop and an equal
  target. For every setup the funnel reports trades per day, expectancy before and after costs, how often the
  target is hit before the stop, and the same numbers for a **matched random baseline**: the same entry bars with
  the direction drawn at random, 30 times. A setup advances only if all of these hold: 150 or more trades; 1 or
  more trades per day; lift over random of 2 standard errors or more; profit before costs; lift positive in both
  halves of the screening data; a neighbouring variant also shows lift (1 standard error or more). At most 8
  advance, one variant per setup and market.
  - Before a setup is run, the most trades a day its raw signals could produce is counted (no P&L). Below 1.0 it
    is dropped and is not a trial.
  - Fixed exit: stop 0.25 ADR for most setups (as in Round 1); stop 0.10 ADR for ideas whose horizon is minutes
    (`x_catchup`, `x_leader`, `x_spread_rev`, `periodicity`, `ml`, `kronos`). ADR = average regular-session range
    of the previous 20 sessions.
  - A setup with one variant uses the same setup on a related market as its neighbour (any other market if it has
    no related group).
- **Stage B:** up to 2 context filters. Menu (8 states): `event:avoid`, `persist:trend`, `persist:revert`, time of
  day (morning, midday, afternoon), volatility (high, low). A filter is kept only if it raises both the simulated
  EV and the net expectancy and still leaves 100 trades and 1 trade per day. At most 6 advance.
- **Stage C:** 16 exits (9 brackets: stop 0.10 / 0.20 / 0.30 ADR x reward 1.0 / 1.5 / 2.0; 2 trailing stops; 3 time
  exits of 15 / 30 / 60 minutes; 2 hold-to-close), chosen on a plateau (the exit must be good next to its
  neighbours). Then 12 sizing and daily-risk settings: risk $200 / $300 / $400 x daily profit cap none / $1,350 x
  payout reserve $0 / $1,000, scored with the FastPass simulator (39-day evaluation, intraday dip = fail).
- **Stage D and validation (validation data):** removal tests, walk-forward over the exit plateau, the activity,
  recency and speed gates, stress (2x slippage, +$1 commission, entries 1 bar late, best 5% of days removed, same
  rules on related markets), look-ahead check (the same trades must come out when all later data, including other
  markets' data, is removed), two-stage Monte Carlo under both drawdown-lock readings, zero-edge baseline on the
  same horizons, Deflated Sharpe with the lifetime trial count, PBO. Finalists are cross-checked with LuxAlgo
  prop-firm-sim.

## 4. The ideas

Every rule uses only data known at the close of the signal bar; the trade is filled at the next bar's open.
"ADR units" means divided by that market's ADR. All setups allow 3 trades a day unless stated.

### Family 1: cross-market (MES, MNQ, MYM, M2K only)

Why an edge could exist: the four index futures price almost the same thing. When one lags or runs ahead for a few
minutes, arbitrageurs pull it back. At 1-minute resolution most of that is gone, so the honest prior is "small and
eaten by costs". It is tested because Round 1 never used more than one market at a time.
Only one leg is traded: the market being tested. MCL is left out of this family (no pricing link to the indices).

| Setup | Source | Rules | Variants | Trials |
|---|---|---|---|---|
| `x_catchup` | lead-lag literature; Connor's list | Gap = average k-minute return of the other three indices minus this one's (ADR units). When the gap is `z` trailing standard deviations (previous 5 sessions) or more, trade this market in the direction that closes it | k=5 z=2.0; k=5 z=2.5; k=15 z=2.0 | 12 |
| `x_leader` | lead-lag literature; Connor's list (does one move first?) | A named leader (MNQ or MES) makes a k-minute move of 2.5 trailing standard deviations and this market has done less than half of it: follow the leader. Not offered to the leader itself | leader MNQ or MES x k=1 or 3 | 12 |
| `x_spread_rev` | pairs trading: claude-trading-skills `pair-trade-screener` (enter at z above 2.0), vectorbt `PairsTrading` example | This market's session move minus the other three's average (ADR units). When it is `z` rolling standard deviations from its rolling mean over `win` minutes, fade it | win=60 z=2.0; win=120 z=2.0; win=60 z=2.5 | 12 |
| `x_div_fade` | intermarket divergence; Connor's list | This market closes at a new session high (low) after the first 30 minutes while none of the other three is within `near` ADR of its own high (low): fade the unconfirmed break | near=0.05; 0.10 | 8 |
| `x_conf_break` | same | Same break, but at least 2 of the other three are within `near` ADR of their own extreme: follow the confirmed break | near=0.05; 0.10 | 8 |

### Family 2: cross-sectional ranking (all 5 markets)

Why an edge could exist: relative strength and relative reversal are well documented across stocks. Here the
cross-section is 5 names, 4 of them nearly the same asset, so most rankings will just separate MCL from the index
block or pick the noisiest index. Expectation: weak. Each market is tested alone: it trades only when it is ranked
first or last. Checks are every 30 minutes (every 15 for the alpha translations).

| Setup | Source | Rules | Variants | Trials |
|---|---|---|---|---|
| `xs_mom` | cross-sectional momentum (Vibe-Trading `academic/carhart_mom.py` describes z-score ranking for long-short) | Rank the 5 markets by `look`-minute return in ADR units. Long if this one is best, short if worst | look=30; 90 | 10 |
| `xs_rev` | short-term reversal; alpha101 #33 `rank(-1*(1-open/close))` reduces to this on a 30-minute bar | The mirror: short the best, long the worst | look=30; 90 | 10 |
| `xs_voladj` | volatility-adjusted ranking; Connor's list | Score = `look`-minute change divided by its own realised volatility over the window. Long the best, short the worst | look=60; 120 | 10 |
| `xs_a38` | Vibe-Trading `zoo/alpha101/alpha_038.py:42` | `(-1*rank(ts_rank(close,10))) * rank(close/open)` on trailing 15-minute bars. Long the highest value, short the lowest | bar=15 | 5 |
| `xs_a34` | Vibe-Trading `zoo/alpha101/alpha_034.py:42` | `rank((1-rank(stddev(returns,2)/stddev(returns,5))) + (1-rank(delta(close,1))))` on 15-minute bars, with the return in ADR units in place of `delta(close,1)` | bar=15 | 5 |
| `xs_a2` | Vibe-Trading `zoo/alpha101/alpha_002.py:42` | `-1*correlation(rank(delta(log(volume),2)), rank((close-open)/open), 6)` on 15-minute bars | bar=15 | 5 |

**Which Vibe-Trading alphas translate and which do not** (library: `reference/Vibe-Trading/agent/src/factors/zoo/`,
MIT licence; all alphas there are declared daily):

| Group | Examples | Translates? |
|---|---|---|
| Scale-free cross-sectional alphas | alpha101 #33, #38, #2; gtja191 #185 | Yes. #38 and #2 are in the menu; #33 is `xs_rev` at 30 minutes; #185 is a magnitude with no direction (not a signal alone) |
| Alphas with one price-level term that can be turned into a return | alpha101 #34, #10, #8, #18, #22, #40; gtja191 #8 | With changes. #34 is in the menu with returns; the others were left out to keep the trial count down |
| Alphas that rank raw price or volume levels | alpha101 #3, #4, #13, #15, #16, #50; gtja191 #16, #36 | No. MYM is always the highest price and MCL the lowest, so the rank never changes |
| Industry-neutralised | alpha101 #48, #58, #59, #63, #67, #69, #70, #100 | No. With 4 index futures and crude, "industry" is just equities against oil |
| Market cap or dollar-volume size | alpha101 #56, #25; gtja191 #163 | No. They would rank contract size |
| Long volume averages or 200+ bar sums | alpha101 #19, #37, #39, #61, #71; gtja191 #39 | No. On intraday bars the windows run across sessions and overnight gaps |
| Factor or benchmark regressions, turnover | gtja191 #30, #75, #149, #181, #182, #70, #95, #132 | No. Data we do not have |
| Not cross-sectional at all | all of qlib158; most gtja191 indicator alphas | Not ranking alphas. Six of them were Round 1 setups and are closed |
| Close to closed Round 1 ideas | alpha101 #17, #43, #35; gtja191 #48, #67, #79, #109, #142, #180 | Left out (volume-surge, RSI and range-burst relatives) |

### Family 3: sessions (all 5 markets; entries allowed in Globex hours)

Why an edge could exist: liquidity and participants change at 02:00 CT (London) and at the US open. Sessions are
fixed by clock: Asia 17:00 to 02:00 CT, London 02:00 CT to the regular-session open. European daylight-saving
weeks are not adjusted. Overnight fills are assumed to cost the same 1 tick as daytime fills, which is optimistic
for M2K, MYM and MCL; the 2x slippage stress covers part of that. These setups allow 2 trades a day.

| Setup | Source | Rules | Variants | Trials |
|---|---|---|---|---|
| `asia_break` | session-range breakouts (FX practice); Connor's list | In London hours, a close beyond the Asia-session range by `buf` ADR: go with it | buf=0; 0.05 | 10 |
| `asia_fade` | same | In London hours, after price has closed beyond the Asia range by `buf` ADR or more, a close back inside the range: fade the failed break | buf=0; 0.05 | 10 |
| `handoff_mom` | session handoffs; Connor's list | At 02:00 CT trade in the direction of the Asia session's move; at the US open trade in the direction of the London session's move; only if that session moved more than `k` ADR | k=0; 0.10 | 10 |
| `handoff_rev` | same | The mirror: trade against the previous session's move | k=0; 0.10 | 10 |

### Family 4: scheduled events

Calendars: `config/events/macro.csv` (FOMC decision days from federalreserve.gov; CPI and Employment Situation days
from the BLS yearly schedules, cross-checked with ALFRED and the BLS page for the autumn-2025 shutdown) and
`config/events/eia.csv` (EIA Weekly Petroleum Status Report days from the EIA archive index). All dates were
published before the day, so using them is not look-ahead.

No standalone event setup is in the menu: see the drops below. The family is tested as the Stage B filter
`event:avoid`: no entries on CPI, jobs-report and FOMC days for the index micros, and none on EIA report days for
MCL. Its trials are charged to the family of the setup it filters.

### Family 5: intraday momentum

| Setup | Source | Rules | Variants | Trials |
|---|---|---|---|---|
| `noise_break` | Zarattini, Aziz and Barbon (2024), "Beat the Market: An Effective Intraday Momentum Strategy for S&P500 ETF (SPY)" | "Noise area" = open plus or minus `mult` x the average absolute move from the open at this minute of the session over the last 14 sessions (upper band anchored at the higher of today's open and yesterday's close, lower band at the lower). At each half hour, a close outside the area: go with it | mult=1.0; 1.5 | 10 |

Why an edge could exist: the paper reports that moves beyond what is normal for that time of day tend to continue
(dealers hedging, trend followers). It is different from Round 1's momentum setups because the threshold depends
on the time of day and on recent days, not on a fixed distance.

### Family 6: regime switching (all 5 markets)

Why an edge could exist: Round 1 tested trend setups and reversal setups separately and both died. If markets
alternate between trending and ranging states and the state can be read in time, one rule that switches could
work where each half fails. The regime is decided only from data available at the decision.

| Setup | Source | Rules | Variants | Trials |
|---|---|---|---|---|
| `rs_intra` | claude-trading-skills `market-environment-analysis` (trending or range-bound, given there without numbers); numbers are Claude's | Every 30 minutes after the first hour: efficiency ratio of the session so far (net move divided by the sum of absolute 5-minute moves). At or above `er_hi` = trend day: follow the session move. At or below `er_lo` = range day: fade a close 1 standard deviation or more from session VWAP. In between: no trade | er_hi=0.30 er_lo=0.12; er_hi=0.40 er_lo=0.08 | 10 |
| `rs_daily` | claude-trading-skills `crypto-regime-analyzer/scripts/calculators/drawdown_vol_calculator.py` (30-day realised volatility, bottom and top third of the past year) | Regime known before the open. `rv`: 30-day realised volatility in the top third of its last 250 days = trend, bottom third = range. `er`: 5-day efficiency ratio 0.5 or more = trend, 0.25 or less = range. Every 30 minutes, a 60-minute move of 0.15 ADR or more is followed in a trend regime and faded in a range regime | gate=rv; er | 10 |

Not usable from claude-trading-skills: the macro regime detector, VIX buckets, breadth, credit, yield and sector
inputs (data we do not have); its follow-through-day and moving-average stack rules are daily signals with no
intraday trade.

### Family 7: Time Machine (reference/day-trader-skill, MIT)

Used as the Stage A method, not as a strategy. The skill replays a setup on past sessions and counts
target-first, stop-first and neither, with the stop checked before the target, then compares
target / (target + stop) with the break-even rate 1 / (1 + R). Our Stage A does the same on every screening day
with real bars (not resampled bars), and adds the matched random baseline that the skill lacks. With an equal stop
and target the break-even rate is 50%. The skill's labels are reported: under 5 points from break-even = coin
flip, 5 to 15 = leans, 15 or more = strong. They are information; the advance rule is the one in section 3.

### Family 8: machine learning (cap 150 trials)

One model type: scikit-learn `HistGradientBoostingClassifier`, predicting whether the close `h` minutes ahead is
above the current close. Decisions every 5 minutes from 30 minutes after the open.

- **Features (`own`):** returns over 1, 5, 15, 30 and 60 minutes; session move; position in the session range;
  session range; VWAP z-score; gap; distance to yesterday's close, high and low; realised volatility over 15 and 60
  minutes; volume ratios; 15-minute close-location pressure; minute of session; day of week; overnight range;
  5-day efficiency ratio; volatility regime. **`cross`** adds the 5, 15 and 60-minute returns of the other four
  markets and the catch-up gap against the other indices.
- **Walk-forward:** blocks of 60 trading days. Each block is predicted by a model fitted on all earlier days
  except the last one before the block (embargo). Labels never cross a session, so that gap also purges them. The
  first 120 days are never traded. No model ever sees a day it predicts.
- **Signal:** long when the prediction is in the top 15% of all earlier out-of-sample predictions, short in the
  bottom 15% (for the first block, of the model's predictions on its own training days).
- **Configurations (each is a trial on each market):** feature set `own` or `cross` x horizon 15 or 30 minutes x
  model `shallow` (depth 3, 150 trees, learning rate 0.05) or `deep` (depth 6, 300 trees, learning rate 0.03).
  8 x 5 markets = 40 trials. Later stages for this family stay inside the cap of 150.

Why an edge could exist: a model can combine weak effects that no single rule shows. Why it may not: the same
weak effects failed alone in Round 1, and tree models overfit intraday noise easily. The look-ahead check reruns
the whole walk-forward with later data removed.

### Family 9: Kronos (cap 30 trials)

`kronos` (reference/Kronos, MIT; Kronos-mini, 4.1M parameters, weights from HuggingFace `NeoQuasar/Kronos-mini`
and `NeoQuasar/Kronos-Tokenizer-2k`, run locally on the CPU, no API). At each half hour of the regular session the
model is given the previous 240 five-minute bars and forecasts the next 6. Trade the direction of the forecast
close `h` bars ahead when the forecast move is 0.05 ADR or more. Index micros only, screening data.
Variants: h=3 (15 minutes); h=6 (30 minutes). 8 trials.

- **Skip rule, fixed now:** a timed probe of 200 forecasts runs first. If the projected time for the screening
  forecasts is over 2 hours, the sample count drops from 3 to 1; if it is still over 2 hours, or the model cannot
  be installed, the family is skipped and logged.
- **Known weakness:** Kronos was pre-trained on market data that may include our screening period, so a good
  screening result would not be trusted without validation.

### Family 10: other documented effects

| Setup | Source | Rules | Variants | Trials |
|---|---|---|---|---|
| `periodicity` | Heston, Korajczyk and Sadka (2010), "Intraday Patterns in the Cross-section of Stock Returns" | At the end of each half hour, take the next half hour's return over the previous `days` sessions. If its t-statistic is 1 or more in either direction, trade that direction | days=10; 30 | 10 |

Why it is new: Round 1 had no setup that uses the same clock time on earlier days. Also from the reference repos,
as Stage B filter states: `persist` (variance ratio of 15-minute to 1-minute changes over 240 minutes; 1.1 or more
= trending, 0.9 or less = reverting), standing in for the Hurst gate of nautilus_trader's `hurst_vpin_directional`
example (its VPIN half needs trade-side data we do not have).

## 5. Dropped before testing (not run, not trials)

| Idea | Why it was dropped |
|---|---|
| Globex range breakout or fade at the US open | Closed: Round 1 setups `on_break` and `on_fade` |
| First 30 minutes predicts the last 30 or 60 minutes | Closed: Round 1 setup `tod_mom`. Also 1 trade a day at most |
| Mid-session continuation (session move at set times) | A re-threshold of Round 1's `ts_mom` and the mirror of `extreme_fade`: a tweak of closed setups |
| Opening gap by size and direction | One trade a day at most, and only on gap days: cannot average 1 trade a day. Round 1 `gap_fade` and `gap_go` are closed |
| CPI, jobs report and FOMC day trades | About 32 days a year: cannot average 1 trade a day. TradeDay also liquidates positions around tier-1 news, so a trade held through the release cannot be taken live |
| EIA crude inventory trade on MCL | One report a week: cannot average 1 trade a day |
| Trading two legs of a spread | Both legs would have to fit the per-trade risk cap together; one leg is tested first. A two-leg version would be a Round 3 question |
| Cross-market setups on MCL | No pricing link between crude and the equity indices |
| Volatility squeeze breakout (daily_stock_analysis `bollinger_squeeze`) | A relative of Round 1's `nr_break` |
| Signed-volume trend breakout (ProjectX-Trading-Bot "MNQ Delta Trend") | A relative of Round 1's volume-surge and range-burst setups; no licence on the repo |
| Smart-money sweep and fair-value-gap entries, EMA bounce, initial-balance fade, last-half-hour momentum | The old bot's approaches (NinjaKing), kept out by Connor's 2026-12-01 decision |
| Order-book imbalance, VPIN, market making (nautilus_trader examples) | Need order-book or trade-side data |
| Circuit breaker "stop after 2 losing trades" (claude-trading-skills) | A daily risk rule, not an entry. Left out of the sizing grid to keep its cost at 12 trials |
| Macro regime, VIX, breadth, sector rotation (claude-trading-skills) | Data we do not have |
| TradingAgents, last30days-skill | No rule-based intraday signal |

## 6. Honest expectations

About 225 Stage A tests at a 2-standard-error bar will let a few setups through by luck alone (the plateau and
both-halves rules cut that, but not to zero). Validation data, the Deflated Sharpe with about 1,000 lifetime trials
and the zero-edge comparison are there to catch them. A setup that passes Stage A is a candidate, nothing more.
