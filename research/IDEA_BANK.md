# IDEA BANK (pre-registered)

Written by `research/idea_bank.py` and committed **before** any strategy is run on real data. Rules, parameters and grids are read from `research/compose.py` and `config/overnight.yaml`, the code and config the run uses. Nothing here has been tested on real data, and no idea is a recommendation.

## How a strategy is built

A strategy = **entry setup** + up to 2 **context filters** + **exit template** + **daily risk rules**. It is built in stages on screening data only, and only components that survive a stage are combined in the next. The full set of combinations is never searched.

Common rules for every strategy:

- 1-minute bars. A signal on a bar's close is filled at the next bar's open, with costs.
- Entries only in the regular session, none in its last 20 minutes. Flat at the session end; nothing is held overnight.
- **ADR** = the average regular-session range of the previous 20 sessions, known before the open. Stops, targets and thresholds are in ADR units so one rule fits every market.
- One position at a time, with a protective stop on every trade.

## Trial budget

**Total budget for the run: 1,000 trials.** It is fixed before Stage A and enforced in code (`research/funnel.py` stops rather than exceed it). Every variant, on every instrument, counts, and the Deflated Sharpe uses the number actually run.

| Stage | What is counted | Most it can use |
|---|---|---|
| A | 34 setup variants per instrument | 34 x instruments (204 with 6 instruments) |
| B | 17 single filters + up to 3 filter pairs, for up to 8 survivors | 160 |
| C | 16 exits + 72 daily-risk settings, for up to 6 survivors | 528 |
| D | removal tests for each finalist | about 24 |

If the instrument count would push Stage A past what is left for the later stages, the run stops and says so.

## Stage A: entry setups

Each setup is run alone with one fixed exit: stop 0.25 ADR, target the same distance, end-of-session exit. No tuning. It is compared with a **matched random baseline**: the same entry times and the same long/short mix, with the direction of each trade drawn at random (30 draws). The table reports how often the target came before the stop (the Time Machine count), and expectancy before and after costs.

A setup advances only if all of these hold on screening data:

1. at least 150 trades;
2. expectancy before costs beats the random baseline by at least 2.0 standard errors;
3. expectancy before costs is positive;
4. the lift is positive in both halves of the screening period;
5. a neighbouring variant (or, for one-variant setups, the same setup on a related instrument) also shows lift of at least 1.0 standard errors, so it is a plateau and not a single point.

At most 8 advance (highest lift first, one variant per setup and instrument).

| # | Setup | Idea source | Why an edge could exist | Rule | Parameter grid | Trades/day cap |
|---|---|---|---|---|---|---|
| 1 | **Opening range breakout** (`orb`) | classic; day-trader-skill (Time Machine ORB) | Overnight orders and news are absorbed in the first minutes; a close outside that range can mark the day's direction. | After the first `range_min` minutes of the regular session, enter in the direction of the first 1-minute close outside that range. | range_min=5; range_min=15; range_min=30; range_min=60 | 1 |
| 2 | **Opening range failed breakout** (`orb_fade`) | classic | Breakouts that fail trap late entrants, whose exits push price back through the range. | After the opening range is set: a close outside it followed by a close back inside. Enter against the failed break. | range_min=15; range_min=30 | 1 |
| 3 | **VWAP reversion** (`vwap_rev`) | classic; Vibe-Trading alpha101 #41 (price vs VWAP) | Institutions benchmark to VWAP, so stretched prices attract opposing flow. | From 30 minutes into the session: when the close is `z` standard deviations from session VWAP, enter toward VWAP. | z=2.0; z=2.5 | 2 |
| 4 | **VWAP trend pullback** (`vwap_pullback`) | classic | On trend days VWAP acts as the level where trend participants add. | If the first `trend_min` minutes moved at least 0.10 ADR from the open, enter with that move on the first bar that touches VWAP and closes back on the trend side. | trend_min=60; trend_min=90 | 1 |
| 5 | **Overnight gap fade** (`gap_fade`) | classic overnight/gap behaviour | Small overnight gaps often fill as the cash session reprices overnight moves made on thin volume. | If the session opens at least `gap` ADR from the prior session close, enter toward the prior close on the first bar. | gap=0.25; gap=0.5 | 1 |
| 6 | **Overnight gap continuation** (`gap_go`) | classic overnight/gap behaviour | Large gaps can reflect real information that the cash session keeps pricing in. | Same gap test as the fade, entered in the direction of the gap. (The mirror image of gap_fade; both count as trials.) | gap=0.25; gap=0.5 | 1 |
| 7 | **Prior-day high/low breakout** (`pdh_break`) | classic prior-day level reaction | Yesterday's extremes are visible to everyone; a break can trigger stops and momentum. | If the session opened inside yesterday's range: enter with the first close above yesterday's high or below its low. | (no parameters) | 1 |
| 8 | **Prior-day high/low rejection** (`pdh_fade`) | classic prior-day level reaction | Failed probes of yesterday's extremes show the level is defended. | A close beyond yesterday's high or low followed by a close back inside: enter against the probe. | (no parameters) | 1 |
| 9 | **Overnight range breakout** (`on_break`) | classic overnight behaviour | The overnight range holds the positions built outside cash hours; breaking it forces them to adjust. | During the regular session, enter with the first close above the overnight high or below the overnight low. | (no parameters) | 1 |
| 10 | **Overnight range rejection** (`on_fade`) | classic overnight behaviour | Overnight extremes often cap the cash session on quiet days. | A close beyond the overnight high or low followed by a close back inside: enter against it. | (no parameters) | 1 |
| 11 | **Time-of-day momentum** (`tod_mom`) | published intraday momentum effect (first half-hour predicts the last) | Traders who must rebalance or hedge by the close trade in the direction of the morning move. | Enter `last_min` minutes before the session close, in the direction of the move from the prior close to 30 minutes after the open. | last_min=60; last_min=30 | 1 |
| 12 | **Volatility contraction then expansion** (`nr_break`) | classic | Volatility clusters and cycles: tight ranges build orders on both sides, and the release tends to run. | When the last `box_min` minutes span no more than `k` ADR, enter with the first close outside that box. | box_min=30, k=0.12; box_min=60, k=0.18 | 1 |
| 13 | **Mean reversion after a range extreme** (`extreme_fade`) | classic; Vibe-Trading gtja191 #46/#71 (stretch from the mean) | Moves that already used most of a normal day's range run out of new participants. | When price is `k` ADR or more from the session open, enter back toward the open. | k=0.75; k=1.0 | 1 |
| 14 | **Intraday trend (time-series momentum)** (`ts_mom`) | classic trend; regime filters from claude-trading-skills are tested in Stage B | Large orders are worked over hours, so a strong move tends to continue for a while. | When the close is `k` ADR or more away from the close `look_min` minutes ago, enter with the move. | look_min=30, k=0.3; look_min=60, k=0.3 | 2 |
| 15 | **Opening drive** (`open_drive`) | classic time-of-day effect | A one-sided first five minutes shows urgent order flow that often persists through the morning. | If the first 5 minutes close at least `k` ADR from the open, enter in that direction. | k=0.08; k=0.12 | 1 |
| 16 | **Volume-price divergence** (`vp_div`) | Vibe-Trading alpha101 #6/#12, qlib158 CORR (price extremes on fading volume) | A new extreme made on shrinking volume lacks participation and is prone to reverse. | From 60 minutes in: when a bar makes a new session high or low while 15-minute average volume is below `vol_ratio` times the 60-minute average, enter against the extreme. | vol_ratio=0.8 | 1 |
| 17 | **Volume climax fade** (`climax_fade`) | Vibe-Trading qlib158 WVMA / alpha101 #1 (volatility bursts) | A bar with a volume spike and an outsized range often marks forced liquidation that exhausts the move. | From 30 minutes in: when a bar's volume is `k` times its 30-bar average and its range twice the average, enter against that bar's direction. | k=3.0; k=4.0 | 2 |
| 18 | **Buying/selling pressure** (`clv_pressure`) | Vibe-Trading gtja191 #60 (close location x volume, accumulation/distribution) | Closes that keep landing near bar highs on volume show one side absorbing supply; that pressure tends to persist. | When volume-weighted close location over `win` minutes crosses above +0.25, go long; below -0.25, go short. | win=20; win=60 | 2 |
| 19 | **Run persistence** (`persist`) | Vibe-Trading alpha101 #9 (follow when recent changes all share a sign) | An unbroken run of same-direction moves marks a trending stretch rather than chop. | When the last `n` five-minute changes all have the same sign, enter in that direction. | n=5 | 2 |

## Stage B: context filters

For Stage A survivors only. Each filter is tested alone; the best helping filter from each of up to three filter families is then tested in pairs. A strategy has at most 2 filters.

- A filter is dropped if it leaves fewer than 100 screening trades.
- A filter helps only if it raises both the two-stage FastPass score (expected value per attempt) and expectancy after costs.
- A setup is killed here if no allowed version is profitable after costs.
- At most 6 advance, ranked by expected value per attempt.

| Filter | Idea source | Why it could matter | States tested |
|---|---|---|---|
| **Trend or chop regime** (`regime`) | claude-trading-skills (market-regime detection) | Breakout and trend setups should work better after trending days, fades after choppy days. | Efficiency ratio of the last 5 daily closes: `trend` = 0.4 or higher, `chop` = below 0.4. |
| **Volatility regime** (`vol`) | claude-trading-skills (volatility zones); Vibe-Trading gtja191 #161 (ATR) | The same setup behaves differently when ranges are expanding or contracting. | ADR compared with its own 250-day median: `high` = above, `low` = at or below. |
| **Time-of-day window** (`tod`) | classic time-of-day effect | Liquidity and participation differ by session phase. | `morning` = first 2 hours, `midday` = next 2.5 hours, `afternoon` = the rest. |
| **Day of week** (`dow`) | classic calendar effect (weak prior) | Mondays digest weekend news and Fridays see position squaring. | `skip_mon` = no trades on Monday, `skip_fri` = no trades on Friday. |
| **Prior-day close location** (`close_loc`) | classic; Vibe-Trading close-location factors (gtja191 #2) | A close near the prior day's extreme shows who controlled the close. | `with` = longs only after a close in the top third of yesterday's range and shorts only after a close in the bottom third; `against` = the reverse. |
| **Overnight gap size** (`gap`) | classic overnight/gap behaviour | Gap days have a different intraday character from flat opens. | `small` = the open is within 0.25 ADR of the prior close; `large` = 0.25 ADR or more. |
| **Daily trend alignment** (`daily_trend`) | claude-trading-skills (trend stack / exposure rules) | Trading with the daily trend should help continuation setups and hurt fades. | `with` = longs only when yesterday's close is above its 20-day average, shorts only below; `against` = the reverse. |
| **Overnight range size** (`on_range`) | classic overnight behaviour | A wide overnight range means much of the day's move may already be done. | `large` = overnight range at least 0.5 ADR; `small` = less. |

## Stage C: exits and daily risk rules

For Stage B survivors only. The score is the FastPass two-stage simulation (evaluation, then funded payouts) under the strict reading, sized so one stop-out costs about $150. An exit is chosen only on a **plateau**: its score is the lower of its own result and the average of its neighbours in the grid.

| Exit template | Rule | Grid |
|---|---|---|
| `bracket` | Fixed stop and fixed target. Stop = `stop` ADR; target = `rr` times the stop. | stop=0.15, rr=1.0; stop=0.15, rr=1.5; stop=0.15, rr=2.0; stop=0.25, rr=1.0; stop=0.25, rr=1.5; stop=0.25, rr=2.0; stop=0.35, rr=1.0; stop=0.35, rr=1.5; stop=0.35, rr=2.0 |
| `trail` | Stop = `stop` ADR, no target. Once the trade is one stop-distance ahead at a bar close, the stop trails one stop-distance behind each close. | stop=0.2; stop=0.3 |
| `time` | Stop = `stop` ADR, no target. Exit after `hold_min` minutes if still open. | stop=0.25, hold_min=30; stop=0.25, hold_min=60; stop=0.25, hold_min=120 |
| `session` | Stop = `stop` ADR, no target. Exit at the end of the session. | stop=0.25; stop=0.35 |

Partial exits are **not tested**: they need at least 2 contracts per trade, and the engine models one position with one exit. They are listed as a later idea, not counted as tried.

Daily risk rules, tested on the chosen exit and designed around FastPass's 45% consistency rule and its 5 x $150 profitable-day payout rule:

| Rule | Values |
|---|---|
| Contracts per trade (micros) | [1, 2, 3, 5, 8, 12] |
| Contracts per trade (full-size) | [1, 2] |
| Daily profit cap (stop for the day after this much profit) | ['none', '$600', '$1000'] |
| Daily loss stop (stop for the day after losing this much) | ['none', '$400'] |
| Payout reserve (profit left in the funded account at each payout) | ['$0', '$1000'] |

The size plateau rule: a setting's score is the lower of its own expected value and the average of the next size down and up. A strategy is killed if no setting has positive expected value on a plateau.

## Validation, removal tests and stress (validation data only)

- **Walk-forward:** the validation period is cut into 4 folds. Each fold trades the plateau member (chosen exit or a neighbour) that did best on all earlier data.
- **Stage D removal tests:** each filter and each exit feature is removed one at a time. A component is kept only if removing it makes out-of-sample results worse.
- **Stress:** 2x slippage; +$1 commission per round turn; entries delayed one bar; best 5% of days removed; the same rules on related instruments. A look-ahead check runs on every finalist.
- **Prop fit:** 2,000 Monte Carlo runs of the two-stage FastPass 50K simulation with intraday excursions, under the strict and generous readings, 120 trading days allowed for the evaluation and 120 for the funded stage.
- **Statistics:** Deflated Sharpe with the full trial count, PBO across the exit grid, and the matched zero-edge baseline.

## Gates (from `config/thresholds.yaml`, unchanged)

A winner must meet every gate on out-of-sample validation trades under the strict reading:

- at least 200 out-of-sample trades (a strategy whose filters cut it below this is flagged, not excused);
- profit after costs;
- simulated evaluation pass rate of 60% or more;
- pass rate at least 20 points above the matched zero-edge baseline;
- Deflated Sharpe of 0.95 or more;
- PBO of 0.5 or less;
- expected value per attempt above $0 (at the $99 fee).

It must also pass the look-ahead check and the stress tests. Anything that misses a gate is a near-miss and is reported as **not a winner**.

## Excluded

- Everything under `previously_failed` in `config/strategies.yaml` (the old bot's sweep / fair-value-gap entry, ATR sweep, EMA bounce, AI trade gate and chart-vision filter).
- Ideas that need data this run does not have: order book, cross-market spreads, news, options.
- The holdout (last 20% of each instrument's days). The code drops it before any bar is loaded.
