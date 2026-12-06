# IDEA BANK (pre-registered 2026-12-05)

Written by `research/idea_bank.py` and committed **before** any strategy is run on real data. Rules, parameters and grids are read from `research/compose.py` and `config/overnight.yaml`, the code and config the run uses. Nothing here has been tested on real data, and no idea is a recommendation.

Markets: MES, M2K, MYM, MCL, MNQ. Gate profile: TradeDay FastPass 50K End of Day.

## How a strategy is built

A strategy = **entry setup** + up to 2 **context filters** + **exit template** + **sizing and daily risk rules**. It is built in stages on screening data only, and only components that survive a stage are combined in the next. The full set of combinations is never searched.

Common rules for every strategy:

- 1-minute bars. A signal on a bar's close is filled at the next bar's open, with costs ($1.50 per micro round turn, 1 tick of slippage per side, per contract).
- Entries only in the regular session, none in its last 20 minutes. Flat at the session end; nothing is held overnight.
- **ADR** = the average regular-session range of the previous 20 sessions, known before the open. Stops, targets and thresholds are in ADR units so one rule fits every market.
- One position at a time, with a protective stop on every trade.
- Data split per market: first 40% of days screening, next 40% walk-forward validation, last 20% holdout. The holdout is dropped in code before any bar is loaded.

## Trial budget

**Total budget for the run: 1,000 trials across all 5 markets.** It is fixed before Stage A and enforced in code (`research/funnel.py` stops rather than exceed it). Every variant, on every instrument, counts, including every sizing variant. The count is also added to a lifetime ledger (`research/trial_ledger_real.json`) that is never reset; the Deflated Sharpe uses the lifetime total.

| Stage | What is counted | Most it can use |
|---|---|---|
| A | 46 setup variants per market | 230 |
| B | up to 21 single filters + up to 3 filter pairs, for up to 8 survivors | 192 |
| C | 18 exits + 36 sizing / daily-risk settings, for up to 6 survivors | 324 |
| D | removal tests for each finalist | about 30 |
| | **Most the run can use** | **776** |

## Activity floor and speed (Connor's priorities)

- **Activity floor:** a strategy must trade on at least 60% of trading days. Before Stage A, each setup variant's raw signal is counted on screening data (no trade is simulated and no result is seen); a variant whose signal appears on fewer than 60% of days is dropped, is not run and is not a trial. The same floor is applied to trades in Stages A, B and C on screening data and is a gate on validation data.
- **Speed gate:** the evaluation simulation lasts 21 trading days. Not reaching the target in that time is a fail, in every stage that uses the simulator and for the zero-edge baseline.

Dropped before Stage A because they cannot meet the activity floor by construction (not run, not counted):

- `gap_fade gap=0.5`: an opening gap of half an average day's range is a rare event, far below 60% of days.
- `gap_go gap=0.5`: same gap test as gap_fade gap=0.5.
- `extreme_fade k=0.75`: price 0.75 of an average day's range from the open happens on a minority of days.
- `extreme_fade k=1.0`: price a full average day's range from the open happens on a small minority of days.

## Stage A: entry setups

Each setup is run alone with one fixed exit: stop 0.25 ADR, target the same distance, end-of-session exit. No tuning. It is compared with a **matched random baseline**: the same entry times and the same long/short mix, with the direction of each trade drawn at random (30 draws). The table reports the Time Machine counts (how often the target came before the stop, for the setup and for the random baseline), trade frequency, and expectancy before and after costs.

A setup advances only if all of these hold on screening data:

1. at least 150 trades;
2. trades on at least 60% of days;
3. expectancy before costs beats the random baseline by at least 2.0 standard errors;
4. expectancy before costs is positive;
5. the lift is positive in both halves of the screening period;
6. a neighbouring variant (or, for one-variant setups, the same setup on a related instrument) also shows lift of at least 1.0 standard errors, so it is a plateau and not a single point.

At most 8 advance (highest lift first, one variant per setup and instrument).

| # | Setup | Idea source | Why an edge could exist | Rule | Parameter grid | Trades/day cap |
|---|---|---|---|---|---|---|
| 1 | **Opening range breakout** (`orb`) | GENERAL (classic). Also REPO: day-trader-skill uses a 15-minute opening range; OLD BOT: its research screened an ORB on MNQ with different rules (34 trades, inconclusive) | Overnight orders and news are absorbed in the first minutes; a close outside that range can mark the day's direction. | After the first `range_min` minutes of the regular session, enter in the direction of the first 1-minute close outside that range. | range_min=5; range_min=15; range_min=30; range_min=60 | 1 |
| 2 | **Opening range breakout with volume confirmation** (`orb_vol`) | REPO: day-trader-skill (trader-scanner / trader-entry: 15-minute range, first close beyond it, `--min-volume-x`). Their rule is long-only for stocks; both directions here | A breakout bar that trades more than the opening-range bars shows participation rather than a drift through the level. | 15-minute opening range. Enter with the first 1-minute close outside it whose bar volume is at least `vol_x` times the average volume of the range bars. | vol_x=1.0; vol_x=1.5 | 1 |
| 3 | **Opening range failed breakout** (`orb_fade`) | GENERAL (classic) | Breakouts that fail trap late entrants, whose exits push price back through the range. | After the opening range is set: a close outside it followed by a close back inside. Enter against the failed break. | range_min=15; range_min=30 | 1 |
| 4 | **VWAP reversion** (`vwap_rev`) | GENERAL (classic). Also REPO: Vibe-Trading alpha101 #41 (price vs VWAP); OLD BOT: its research screened a VWAP reversion on MNQ with different rules | Institutions benchmark to VWAP, so stretched prices attract opposing flow. | From 30 minutes into the session: when the close is `z` standard deviations from session VWAP, enter toward VWAP. | z=2.0; z=2.5 | 3 |
| 5 | **VWAP trend pullback** (`vwap_pullback`) | GENERAL (classic) | On trend days VWAP acts as the level where trend participants add. | If the first `trend_min` minutes moved at least 0.10 ADR from the open, enter with that move on the first bar that touches VWAP and closes back on the trend side. | trend_min=60; trend_min=90 | 1 |
| 6 | **Overnight gap fade** (`gap_fade`) | GENERAL (classic overnight/gap behaviour) | Small overnight gaps often fill as the cash session reprices overnight moves made on thin volume. | If the session opens at least `gap` ADR from the prior session close, enter toward the prior close on the first bar. | gap=0.25 | 1 |
| 7 | **Overnight gap continuation** (`gap_go`) | GENERAL (classic overnight/gap behaviour) | Large gaps can reflect real information that the cash session keeps pricing in. | Same gap test as the fade, entered in the direction of the gap. (The mirror image of gap_fade; both count as trials.) | gap=0.25 | 1 |
| 8 | **Prior-day high/low breakout** (`pdh_break`) | GENERAL (classic prior-day level reaction) | Yesterday's extremes are visible to everyone; a break can trigger stops and momentum. | If the session opened inside yesterday's range: enter with the first close above yesterday's high or below its low. | (no parameters) | 1 |
| 9 | **Prior-day high/low rejection** (`pdh_fade`) | GENERAL (classic prior-day level reaction) | Failed probes of yesterday's extremes show the level is defended. | A close beyond yesterday's high or low followed by a close back inside: enter against the probe. | (no parameters) | 1 |
| 10 | **Overnight range breakout** (`on_break`) | GENERAL (classic overnight behaviour) | The overnight range holds the positions built outside cash hours; breaking it forces them to adjust. | During the regular session, enter with the first close above the overnight high or below the overnight low. | (no parameters) | 1 |
| 11 | **Overnight range rejection** (`on_fade`) | GENERAL (classic overnight behaviour) | Overnight extremes often cap the cash session on quiet days. | A close beyond the overnight high or low followed by a close back inside: enter against it. | (no parameters) | 1 |
| 12 | **Time-of-day momentum** (`tod_mom`) | GENERAL (published intraday momentum effect: the first half-hour predicts the last) | Traders who must rebalance or hedge by the close trade in the direction of the morning move. | Enter `last_min` minutes before the session close, in the direction of the move from the prior close to 30 minutes after the open. | last_min=60; last_min=30 | 1 |
| 13 | **Volatility contraction then expansion** (`nr_break`) | GENERAL (classic) | Volatility clusters and cycles: tight ranges build orders on both sides, and the release tends to run. | When the last `box_min` minutes span no more than `k` ADR, enter with the first close outside that box. | box_min=30, k=0.12; box_min=60, k=0.18 | 2 |
| 14 | **Mean reversion after a range extreme** (`extreme_fade`) | GENERAL (classic). Also REPO: Vibe-Trading gtja191 #46/#71 (stretch from the mean) | Moves that already used a large part of a normal day's range run out of new participants. | When price is `k` ADR or more from the session open, enter back toward the open. | k=0.5 | 1 |
| 15 | **Intraday trend (time-series momentum)** (`ts_mom`) | GENERAL (classic trend) | Large orders are worked over hours, so a strong move tends to continue for a while. | When the close is `k` ADR or more away from the close `look_min` minutes ago, enter with the move. | look_min=30, k=0.3; look_min=60, k=0.3 | 3 |
| 16 | **Opening drive** (`open_drive`) | GENERAL (classic time-of-day effect) | A one-sided first five minutes shows urgent order flow that often persists through the morning. | If the first 5 minutes close at least `k` ADR from the open, enter in that direction. | k=0.08; k=0.12 | 1 |
| 17 | **Volume-price divergence** (`vp_div`) | REPO: Vibe-Trading alpha101 #6/#12, qlib158 CORR (price extremes on fading volume) | A new extreme made on shrinking volume lacks participation and is prone to reverse. | From 60 minutes in: when a bar makes a new session high or low while 15-minute average volume is below `vol_ratio` times the 60-minute average, enter against the extreme. | vol_ratio=0.8 | 2 |
| 18 | **Volume climax fade** (`climax_fade`) | REPO: Vibe-Trading qlib158 WVMA / alpha101 #1 (volatility bursts) | A bar with a volume spike and an outsized range often marks forced liquidation that exhausts the move. | From 30 minutes in: when a bar's volume is `k` times its 30-bar average and its range twice the average, enter against that bar's direction. | k=3.0; k=4.0 | 3 |
| 19 | **Buying/selling pressure** (`clv_pressure`) | REPO: Vibe-Trading gtja191 #60 (close location x volume, accumulation/distribution) | Closes that keep landing near bar highs on volume show one side absorbing supply; that pressure tends to persist. | When volume-weighted close location over `win` minutes crosses above +0.25, go long; below -0.25, go short. | win=20; win=60 | 3 |
| 20 | **Run persistence** (`persist`) | REPO: Vibe-Trading alpha101 #9 (follow when recent changes all share a sign) | An unbroken run of same-direction moves marks a trending stretch rather than chop. | When the last `n` five-minute changes all have the same sign, enter in that direction. | n=4; n=5 | 3 |
| 21 | **Short-horizon RSI reversal** (`rsi_rev`) | REPO: Vibe-Trading gtja191 #63 (6-bar RSI; #79/#67 are longer windows) | Several one-sided five-minute changes in a row exhaust short-term liquidity; the next minutes tend to give some back. | Every 5 minutes: RSI of the last `n` five-minute changes (up moves / all moves). At or below `lo`, go long; at or above 100 - `lo`, go short. | n=6, lo=20; n=6, lo=10 | 3 |
| 22 | **Short Bollinger fade** (`boll_fade`) | REPO: Vibe-Trading gtja191 #4 (2-bar mean against the 8-bar mean plus/minus its standard deviation) | A quick push outside a short band is more often a liquidity gap than new information. | Every 5 minutes: if the mean of the last 2 five-minute closes is `k` standard deviations above the mean of the last 8, go short; below, go long. | k=1.0; k=1.3 | 3 |
| 23 | **Rejection wick at a fresh extreme** (`wick_reject`) | REPO: Vibe-Trading qlib158 KLOW2 / KUP2 (wick share of the bar range) | A new local extreme that is pushed back within the same bar, on volume, shows resting orders defending the level. | A 5-minute bar makes the lowest low of the last `n` five-minute bars on above-average volume and its lower wick is at least `wick` of its range: go long. Mirror for highs. | n=12, wick=0.6; n=24, wick=0.6 | 3 |
| 24 | **Range burst continuation** (`burst_go`) | REPO: Vibe-Trading gtja191 #188 (bar range against its recent average; #109 is the ratio form) | A range shock that closes at its extreme shows one side still in control; the mirror hypothesis of the climax fade. | A 5-minute bar's range is `k` times the average of the previous 11 and it closes in its top 20%: go long. Bottom 20%: go short. | k=2.5; k=3.0 | 3 |
| 25 | **High-volume short-term reversal** (`vol_surge_rev`) | REPO: Vibe-Trading alpha101 #7 (same as gtja191 #180) and gtja191 #85 | A move that is large for the last hour and arrives on a volume surge is often a liquidity event that partly reverses. | On a bar with volume above its 20-bar average: if the absolute 7-minute change ranks at or above `rank` among the last 60, enter against that change. | rank=0.9; rank=0.97 | 3 |
| 26 | **Aroon freshness momentum** (`aroon`) | REPO: Vibe-Trading gtja191 #133 (qlib158 IMXD is similar) | When the recent high is much fresher than the recent low, the market is making new highs without new lows: a trending stretch. | Aroon oscillator over `n` minutes (position of the highest high minus position of the lowest low). Crossing above +50: go long; below -50: go short. | n=30; n=60 | 3 |

## Stage B: context filters

For Stage A survivors only. Each filter is tested alone; the best helping filter from each of up to three filter families is then tested in pairs. A strategy has at most 2 filters.

- A filter is rejected if it leaves fewer than 100 screening trades or pushes trading below 60% of days.
- A filter helps only if it raises both the two-stage FastPass score (expected value per attempt, 21-day evaluation, $300 risk per trade) and expectancy after costs.
- A setup is killed here if no allowed version is profitable after costs.
- At most 6 advance, ranked by expected value per attempt.

| Filter | Idea source | Why it could matter | States tested |
|---|---|---|---|
| **Trend or chop regime** (`regime`) | REPO: claude-trading-skills (market-regime idea; their inputs are cross-asset ratios we do not have, so the efficiency ratio of our own closes is used) | Breakout and trend setups should work better after trending days, fades after choppy days. | Efficiency ratio of the last 5 daily closes: `trend` = 0.4 or higher, `chop` = below 0.4. |
| **Volatility regime** (`vol`) | REPO: claude-trading-skills (volatility zones; they use VIX, we use our own ADR); Vibe-Trading gtja191 #161 (ATR) | The same setup behaves differently when ranges are expanding or contracting. | ADR compared with its own 250-day median: `high` = above, `low` = at or below. |
| **Time-of-day window** (`tod`) | GENERAL (classic time-of-day effect) | Liquidity and participation differ by session phase. | `morning` = first 2 hours, `midday` = next 2.5 hours, `afternoon` = the rest. |
| **Day of week** (`dow`) | GENERAL (classic calendar effect, weak prior) | Mondays digest weekend news and Fridays see position squaring. | `skip_mon` = no trades on Monday, `skip_fri` = no trades on Friday. |
| **Prior-day close location** (`close_loc`) | GENERAL (classic). Also REPO: Vibe-Trading close-location factors (gtja191 #2) | A close near the prior day's extreme shows who controlled the close. | `with` = longs only after a close in the top third of yesterday's range and shorts only after a close in the bottom third; `against` = the reverse. |
| **Overnight gap size** (`gap`) | GENERAL (classic overnight/gap behaviour) | Gap days have a different intraday character from flat opens. | `small` = the open is within 0.25 ADR of the prior close; `large` = 0.25 ADR or more. |
| **Daily trend alignment** (`daily_trend`) | REPO: claude-trading-skills (trend stack / exposure rules) | Trading with the daily trend should help continuation setups and hurt fades. | `with` = longs only when yesterday's close is above its 20-day average, shorts only below; `against` = the reverse. |
| **Overnight range size** (`on_range`) | GENERAL (classic overnight behaviour) | A wide overnight range means much of the day's move may already be done. | `large` = overnight range at least 0.5 ADR; `small` = less. |
| **Distribution-day count** (`distribution`) | REPO: claude-trading-skills (market-top-detector: O'Neil distribution days, 25-session expiry) | A cluster of down days on rising volume marks institutional selling and a more fragile tape. | Distribution day = the session closes down 0.2% or more on higher regular-session volume than the day before. Count over the previous 25 sessions: `heavy` = 4 or more, `light` = fewer. |
| **Index agreement (breadth proxy)** (`index_agree`) | REPO: claude-trading-skills (market-breadth idea). Their breadth data is excluded (see the provenance audit), so this uses our own four index micros | Moves that most index futures share are broad; a move in one index alone is more likely noise. | Index micros only. `with` = longs only while at least 3 of MES, MNQ, MYM, M2K trade above their own session open on that minute, shorts only while at least 3 trade below; `against` = the reverse. |

## Stage C: exits, sizing and daily risk rules

For Stage B survivors only. The score is the FastPass two-stage simulation (evaluation within 21 trading days, then 60 funded days) under the strict reading, at $300 risk per trade. An exit is chosen only on a **plateau**: its score is the lower of its own result and the average of its neighbours in the grid. An exit that drops trading below the activity floor cannot be chosen.

| Exit template | Rule | Grid |
|---|---|---|
| `bracket` | Fixed stop and fixed target. Stop = `stop` ADR; target = `rr` times the stop. | stop=0.15, rr=1.0; stop=0.15, rr=1.5; stop=0.15, rr=2.0; stop=0.25, rr=0.5; stop=0.25, rr=1.0; stop=0.25, rr=1.5; stop=0.25, rr=2.0; stop=0.35, rr=0.5; stop=0.35, rr=1.0; stop=0.35, rr=1.5; stop=0.35, rr=2.0 |
| `trail` | Stop = `stop` ADR, no target. Once the trade is one stop-distance ahead at a bar close, the stop trails one stop-distance behind each close. | stop=0.2; stop=0.3 |
| `time` | Stop = `stop` ADR, no target. Exit after `hold_min` minutes if still open. | stop=0.25, hold_min=30; stop=0.25, hold_min=60; stop=0.25, hold_min=120 |
| `session` | Stop = `stop` ADR, no target. Exit at the end of the session. | stop=0.25; stop=0.35 |

Partial exits are **not tested**: the engine models one position with one exit.

Sizing and daily risk rules, tested on the chosen exit and built for FastPass 50K EOD (45% consistency, $3,000 in 21 trading days or fewer, 5 profitable days of $150 per payout, $1,500 payout cap, funded limit of 2 contracts plus 1 per $2,000 of end-of-day profit):

| Rule | Values |
|---|---|
| **Risk per trade** (contracts = the most whose stop-out, slippage and commission included, costs no more than this; a trade is skipped if one contract already costs more) | ['$200', '$300', '$400'] |
| Contract limit | evaluation: 50 micros; funded: 20 micros, plus 10 per $2,000 of end-of-day profit left in the account, capped at 50 |
| Daily profit cap (stop for the day after this much profit) | ['none', '$900', '$1350'] |
| Daily loss stop (stop for the day after losing this much) | ['none', '$600'] |
| Payout reserve (profit left in the funded account at each payout) | ['$0', '$1000'] |

The sizing plateau rule: a setting's score is the lower of its own expected value and the average of the next risk level down and up. A strategy is killed if no setting has positive expected value on a plateau.

## Validation, removal tests and stress (validation data only)

- **Stage D removal tests:** each filter and each exit feature is removed one at a time, and the daily risk rules as a group. A filter whose removal does not make out-of-sample results worse is dropped from the strategy; the other results are reported.
- **Walk-forward:** the validation period is cut into 4 folds. Each fold trades the plateau member (chosen exit or a neighbour) that did best on all earlier data.
- **Stress:** 2x slippage; +$1 commission per round turn; entries delayed one bar; best 5% of days removed; the same rules on the related index micros (MES, MNQ, MYM, M2K).
- **Look-ahead check** on every finalist, including its daily and breadth filters: trades on the first 60% of days must be identical when all later data, on this market and on the other index micros, is removed.
- **Prop fit:** 2,000 Monte Carlo runs of the two-stage FastPass 50K EOD simulation: evaluation within 21 trading days, then 60 funded days at the funded size limits. The drawdown floor is checked and trailed at the session close only. How often equity dipped to the floor inside a trade is reported as information, not as a gate. Both drawdown-lock readings are reported; the headline is the strict one (the floor keeps trailing). A 120-day evaluation is simulated for information only.
- **Statistics:** Deflated Sharpe with the lifetime trial count, PBO across the exit grid, and the matched zero-edge baseline on the same 21-day horizon.

## Gates (`config/thresholds.yaml`; never changed mid-run)

A winner must meet every gate on out-of-sample validation trades under the strict reading:

- at least 200 out-of-sample trades;
- profit after costs, at 1 contract and at the traded size;
- **speed:** simulated evaluation pass rate of 60% or more within 21 trading days;
- pass rate at least 20 points above the matched zero-edge baseline;
- Deflated Sharpe of 0.95 or more;
- PBO of 0.5 or less;
- expected value per attempt above $0 (at the $99 fee);
- **activity:** trades on at least 60% of validation days;
- **recency:** profitable after costs over the most recent 252 validation days (12 months).

It must also pass the look-ahead check and the stress tests. Anything that misses a gate is a near-miss and is reported as **not a winner**.

## Provenance audit

Every setup and filter above names its source: REPO (a reference repo), OLD BOT (the old bot review) or GENERAL (general knowledge or published literature).

- Of 36 components, 20 cite a reference repo, 20 cite general knowledge and 2 cite the old bot review (a component can cite more than one).

What the mined sources added:

- **day-trader-skill.** Added the opening-range scanner rule as `orb_vol`. The Time Machine method is the Stage A measurement: how often the target comes before the stop, and how often neither is hit, against break-even (50% at the 1:1 Stage A exit) and against random direction at the same entry times. Their version resamples the last 60 days of bars; ours replays every screening day, and like theirs counts a bar that touches both as the stop.
- **claude-trading-skills.** Added `distribution` (computable from our own bars) and `index_agree` (a breadth proxy from our own four index micros). **Their breadth data is excluded:** the S&P 500 breadth CSV covers our window (from 2016) but the skill itself marks it as not point-in-time and not survivorship-free, and nothing shows it was published before the bar it would be used on. VIX zones, cross-asset regime ratios (RSP/SPY, HYG/LQD, yield curve) and the FMP-based top detector need outside data that this run may not buy. The drawdown circuit breaker's daily-loss halt is the Stage C daily loss stop; its two-losses-in-a-row cooldown is on the deferred list.
- **Vibe-Trading alpha library (478 factors).** 12 not already in the menu survive as single-instrument time-series signals; 6 are added (`rsi_rev`, `boll_fade`, `wick_reject`, `burst_go`, `vol_surge_rev`, `aroon`) and the rest are deferred below. Excluded: about 125 whose signal is a cross-sectional rank across stocks; about 22 that need sector or market-cap data; about 8 that need a benchmark or factor returns; 20 fundamentals; about 30 that need 100 to 250-bar windows (daily horizon); about 25 that are raw price or volume levels, not signals; about 120 duplicates (the same operator at five windows, or gtja191 copies of alpha101); about 10 nested composites with no clear meaning for one instrument.
- **prop-firm-zero-edge.** Informs the exits. With no edge, a small target against a larger stop (0.3:1) passes most often (27% against 20% at 1:1 and 14% at 2:1), but the paper shows that gain comes from the larger position, which our per-trade risk cap removes. With an edge the ranking reverses (2:1 is best at +5 points of edge). So the exit grid spans 0.5:1 to 2:1: the 0.5:1 brackets are added for the frequent-modest-wins goal, and Stage C must show a plateau, not a single ratio. No zero-edge account passed more than about 30% of the time, which is why a gate compares the pass rate with the matched zero-edge baseline.

Reference repos that contributed nothing to the menu:

| Repo | Why |
|---|---|
| ProjectX-Trading-Bot (MadeByDiesel) | its entries need order-flow delta, which 1-minute OHLCV does not contain |
| last30days-skill | social-sentiment research; no intraday price rule and no point-in-time history |
| TradingAgents | multi-agent stock ratings by LLM; no rule that can be backtested, and LLM calls are barred from the research loop |
| daily_stock_analysis | a Telegram alert pattern for stocks; no strategy logic |
| Kronos | candlestick forecasting model; skipped on Connor's instruction |
| project-x-py, projectx-api, async_rithmic, example-api-trading-strategy | broker/API clients; execution plumbing only |
| nautilus_trader, vectorbt | backtesting engines; no strategy ideas taken |
| propfirm-calculator, prop-firm-sim (LuxAlgo), prop-firm-simulator | prop-rule maths and simulators; used for the simulator design and the cross-check, not for entries |
| pypbo | overfitting statistics; no strategy ideas |
| NinjaTrader8 (MicroTrends), SmartStrategies | NinjaTrader execution frameworks; no strategy ideas |
| TradeNote, trade-journal | trade journals; no strategy ideas |
| NinjaKing (the old bot) | contributed exclusions only: its five failed approaches are barred (docs/PRIOR_BOT_REVIEW.md) |

## Deferred to a next session (not run, not counted)

| Idea | Why deferred |
|---|---|
| KDJ J-line reversal (Vibe-Trading gtja191 #28) | near-duplicate of `rsi_rev`; one oscillator is enough for this budget |
| Williams accumulation/distribution divergence (gtja191 #3) | weaker rationale intraday and overlaps `clv_pressure` |
| Ease-of-movement fade (gtja191 #9) | noisy on 1-minute volume; lower-priority rationale |
| Body-to-range conviction filter (alpha101 #101) | a bar-shape filter with a low prior; would add 2 filter states per survivor |
| Fade a stretched high above its 20-bar mean (alpha101 #23) | overlaps `boll_fade` and `rsi_rev` |
| Rescaled-range / return-skew regime filters (gtja191 #165/#183/#166) | the menu already has trend/chop and volatility regimes |
| Two-losses-in-a-row cooldown (claude-trading-skills circuit breaker) | would double the Stage C risk grid (36 to 72 settings per survivor) and break the budget |
| Partial exits / scale-outs | the engine models one position with one exit |
| Opening-range midpoint stop (day-trader-skill default) | stops here are in ADR units so one rule fits every market; a structure-based stop is a separate exit family |
| Kronos candlestick forecast as an entry filter | skipped on Connor's instruction |

## Excluded

- Everything under `previously_failed` in `config/strategies.yaml` (the old bot's sweep / fair-value-gap entry, ATR sweep, EMA bounce, AI trade gate and chart-vision filter).
- Ideas that need data this run does not have: order book or order-flow delta, outside breadth data, VIX, cross-asset ratios, news, options.
- MGC (Connor). Stocks, ETFs and crypto.
- The holdout (last 20% of each instrument's days). The code drops it before any bar is loaded.
