# Idea bank, Round 3 Track A (pre-registered 2026-12-06, before any Round 3 result)

Connor ordered Round 3 on 2026-12-06. Track A is a **book of low-frequency strategies** on the same 5 years of
1-minute data (MES, M2K, MYM, MCL, MNQ), TradeDay FastPass 50K End of Day. No data is bought for Track A. This file
was committed before any Round 3 backtest was run on real data. The code is `research/round3.py` (menu),
`research/round3_run.py` (stages) and `research/book.py` (the book on one account); the settings are
`config/round3.yaml`. Nothing in them changes after Stage A starts.

**What changed from Round 2 (Connor):** the rule "at least 1 trade per trading day on average" now applies to the
**book** (all strategies on one account), not to each strategy. A component is judged on edge alone. Every other
gate is unchanged.

**What counts as a trial:** one parameter set on one market. Every exit and every book sizing setting counts too.
All trials go to the lifetime ledger (`research/trial_ledger_real.json`, 570 before this round) and the Deflated
Sharpe uses the lifetime total.

## 1. Trial allocation (fixed now; not moved between stages)

Connor allowed up to 250 trials for Track A (430 of the lifetime 1,000 were left).

| Stage | What | Trials |
|---|---|---|
| A | every candidate below, once: setup x variant x market | 138 |
| C | 10 exits for each Stage A survivor, at most 6 survivors | up to 60 |
| K | the book: 12 sizing and daily-risk settings, one book | up to 12 |
| | **Allocated** | **210** |
| | Left unused on purpose | 40 |
| | **Track A budget** | **250** |

## 2. The stages

- **Stage A (screening data): the Time Machine test, unchanged except for activity.** Each candidate alone with one
  fixed exit (a stop and an equal target). It is compared with a matched random baseline: the same entry bars with
  the direction drawn at random, 30 times. A candidate advances only if all of these hold: 80 or more trades
  (was 150; a setup that trades once a week has about 100 screening trades); lift over random of 2 standard errors
  or more; profit before costs; lift positive in both halves of the screening data; a neighbour also shows lift of
  1 standard error or more (another variant on the same market, or the same setup on a related market). At most 6
  advance (a book holds at most 6), one variant per setup and market, best lift first.
  **There is no activity pre-check and no activity rule for a component.**
  - Fixed exits: stop 0.25 ADR for the Round 1 and Round 2 candidates and for `pwh_break`, `nday_break` and
    `eia_mom` (as registered in those rounds); stop 0.10 ADR for `x_leader` (as in Round 2); stop 0.50 ADR for the
    two ideas that enter at the open and are meant to be held for hours (`streak_rev`, `d_a12`).
- **Stage C (screening data): exits.** 10 exits: 4 brackets (stop 0.25 or 0.50 ADR x reward 1.0 or 2.0), 3
  hold-to-close exits (stop 0.25 / 0.50 / 0.75 ADR), 3 time exits (stop 0.25 ADR, 30 / 60 / 120 minutes). The exit
  is chosen on a plateau: its score is the lower of its own daily Sharpe after costs and the average of its
  neighbours'. No exit with a positive plateau score and profit after costs = the candidate is rejected.
  **No context filters** (a selective setup filtered again has too few trades to judge) and **no per-component
  sizing** (sizing is chosen once, for the book).
- **Stage V (validation data): component gates.** Walk-forward over the exit plateau in 4 folds gives the
  out-of-sample trades. A component survives only if **every** one of these holds:
  1. 100 or more out-of-sample trades (fewer cannot be judged);
  2. **beats the random baseline on validation data**: the Stage A test repeated on validation days only, lift of 2
     standard errors or more;
  3. profit after costs out of sample, at one contract and at $300 risk per trade;
  4. recency: profit after costs on the last 252 validation days;
  5. stress: still profitable with 2x slippage, with +$1 commission, with entries one bar late, with the best 5% of
     days removed, and on at least one related market where the rule applies;
  6. look-ahead check: the same trades when all later data (own and other markets') is removed;
  7. Deflated Sharpe 0.95 or more with the **lifetime** trial count;
  8. PBO 0.50 or less over the 10 exits.
  A component that fails any of them is rejected. It is never put in a book to add trades.
- **Stage K: the book.** Built only from surviving components, at most 6, across markets. Components are taken in
  order of Deflated Sharpe; one is left out if its daily P&L correlates above 0.70 with one already in the book.
  All components trade the **same account**:
  - each trade is sized by its own stop (per-trade risk $200 / $300 / $400, slippage included);
  - **combined position limit**: a new trade only gets the contracts still free under the account limit (50 micros
    in the evaluation; the funded limit of 20 micros plus 10 per $2,000 of profit applies to the whole open
    position);
  - trades open at the same time are merged and their worst excursions are **added**, as if every open trade were at
    its worst point at the same moment (the conservative side for a trailing drawdown);
  - shared $2,000 end-of-day trailing drawdown, an intraday dip to the floor = fail, 45% consistency.
  The 12 sizing and daily-risk settings (risk $200 / $300 / $400 x daily profit cap none / $1,350 x payout reserve
  $0 / $1,000) are scored on screening data and the choice is then tested on the validation out-of-sample trades.
  **Book gates** (all from `config/thresholds.yaml`, strict reading): an average of 1 trade or more per trading
  day; 200 or more out-of-sample trades; profit after costs; 60% or more of simulated evaluations passed within 39
  trading days; pass rate 20 points above the matched zero-edge book; positive EV per attempt at $99; recency;
  Deflated Sharpe 0.95 or more (lifetime trials). Funded survival and payouts over 60 trading days at the funded
  size limits are reported.
- **If no component survives, there is no book.** The report says so.
- The holdout (last 20% of every market's days) is dropped in code before any bar is loaded. It is not opened.

## 3. Candidates (a): dropped before testing in Rounds 1 and 2, for activity only

None of these was ever run: the pre-check counted their raw signals, saw fewer than the activity floor and dropped
them (not a trial). The exact setup, variant and market triples were read from the two Stage A result files
(`precheck_dropped` rows) and from the "dropped before testing" lists. A test in `tests/test_round3.py` checks that
no candidate was ever tested. Rules are in `research/IDEA_BANK.md` and `research/IDEA_BANK_ROUND2.md` and are not
changed. A variant that WAS tested on a market stays closed on that market.

| Setup | From | Variant | Markets | Trials |
|---|---|---|---|---|
| `vwap_pullback` | Round 1 pre-check | trend_min=90 | all 5 | 5 |
| `vwap_pullback` | Round 1 pre-check | trend_min=60 | MYM, MNQ | 2 |
| `gap_fade` | Round 1 pre-check | gap=0.25 | MES, M2K, MYM, MNQ | 4 |
| `gap_go` | Round 1 pre-check | gap=0.25 | MES, M2K, MYM, MNQ | 4 |
| `pdh_break` | Round 1 pre-check | (none) | all 5 | 5 |
| `nr_break` | Round 1 pre-check | box 30 min, k=0.12 | MES, MCL | 2 |
| `nr_break` | Round 1 pre-check | box 60 min, k=0.18 | MES, MYM, MCL, MNQ | 4 |
| `open_drive` | Round 1 pre-check | k=0.08 | MES, MCL, MNQ | 3 |
| `open_drive` | Round 1 pre-check | k=0.12 | all 5 | 5 |
| `climax_fade` | Round 1 pre-check | k=4.0 | MES, MNQ | 2 |
| `clv_pressure` | Round 1 pre-check | win=60 | all 5 | 5 |
| `wick_reject` | Round 1 pre-check | n=24, wick=0.6 | MES, M2K, MCL, MNQ | 4 |
| `burst_go` | Round 1 pre-check | k=2.5; k=3.0 | all 5 | 10 |
| `orb_vol` | Round 1 pre-check | vol_x=1.5 | M2K, MYM, MNQ | 3 |
| `vwap_rev` | Round 1 pre-check | z=2.5 | M2K | 1 |
| `gap_fade`, `gap_go` | Round 1, dropped by construction | gap=0.5 | all 5 | 10 |
| `extreme_fade` | Round 1, dropped by construction | k=0.75; k=1.0 | all 5 | 10 |
| `x_leader` | Round 2 pre-check | leader MNQ, k=1 or 3 | MES | 2 |
| `x_leader` | Round 2 pre-check | leader MES, k=1 or 3 | M2K, MYM, MNQ | 6 |
| `x_div_fade` | Round 2 pre-check | near=0.05 | MES, MYM, MNQ | 3 |
| `x_div_fade` | Round 2 pre-check | near=0.10 | MES, M2K, MYM, MNQ | 4 |
| `xs_mom`, `xs_rev` | Round 2 pre-check | look=90 | MES | 2 |
| `xs_voladj` | Round 2 pre-check | look=60; 120 | MES | 2 |
| `noise_break` | Round 2 pre-check | mult=1.5 | all 5 | 5 |
| `eia_mom` | Round 2, dropped before testing ("one report a week") | w=5; w=15 | MCL | 2 |
| | | | **Total (a)** | **105** |

Notes on (a):
- `noise_break` mult=1.5 is the wider-band sibling of the Round 2 near-miss (MNQ, mult=1.0). The 1.0 variant was
  tested and stays closed; the 1.5 variant was never run on any market, so Connor's rule makes it eligible. It is
  listed here so nobody reads a result from it as "the near-miss, re-tuned".
- `eia_mom` had no rule in Round 2 (the idea was dropped before one was written). The rule registered now: **MCL
  only, on standard-schedule EIA petroleum report days** (Wednesdays; the 39 holiday-moved weeks are left out
  because their release time could not be verified). `w` minutes after the 09:30 CT release, if price has moved
  0.05 ADR or more from the last close before it, follow the move. One trade a day. The entry is after the
  release, so nothing is held through it. Why an edge could exist: the inventory surprise is repriced over minutes,
  not instantly, in the micro contract. Honest prior: weak; about 100 screening trades.

## 4. Candidates (b): new selective setups

All four use **daily** information that is complete before the session opens, and trade at most once a day. Round
1 and Round 2 conditioned almost everything on intraday bars; multi-day structure was only used as a filter.

| Setup | Source | Rules | Why an edge could exist | Variants | Markets | Trials |
|---|---|---|---|---|---|---|
| `streak_rev` | General knowledge: short-term reversal of index returns after one-sided runs (the "consecutive down days" pattern of the short-term mean-reversion literature). Not from a repo | `n` lower regular-session closes in a row: long from the open. `n` higher closes in a row: short from the open. Decided on the first bar of the session | After a run of down days, forced and late sellers are done and dip buyers step in; equity indices have shown short-horizon reversal for decades. The short side is weaker (indices drift up) | n=3; n=4 | MES, MNQ, MYM, M2K | 8 |
| `d_a12` | Repo: Vibe-Trading `zoo/alpha101/alpha_012.py` (`sign(delta(volume,1)) * (-1 * delta(close,1))`), MIT. The formula is the repo's; the daily bar, the size threshold and the entry at the open are ours | Only after a day whose close-to-close move was `k` ADR or more. If that day's volume was higher than the day before: fade the move. If lower: follow it. Entered from today's open | A big move on rising volume looks like capitulation or a blow-off (reversal); a big move on falling volume has not drawn in the other side yet (continuation) | k=0.5; k=0.75 | all 5 | 10 |
| `pwh_break` | General knowledge: weekly levels (prior-week high and low). Not from a repo | The session opened inside last week's regular-session range and a 1-minute bar closes beyond it: go with the break | Weekly extremes are watched by swing traders and are where stops collect; a break is a multi-day event. Different level set from Round 1's prior-day levels | (none) | all 5 | 5 |
| `nday_break` | General knowledge: Donchian channel breakout (the turtle rule), applied intraday. Not from a repo | The session opened inside the range of the previous `n` regular sessions and a 1-minute bar closes beyond it: go with the break | A new multi-week high or low on a day that opened inside the range starts a trend day more often than a random bar does. The intraday-only hold captures the first day of the trend, not the trend | n=10; n=20 | all 5 | 10 |
| | | | | | **Total (b)** | **33** |

**Stage A total: 105 + 33 = 138 trials.**

### What the reference repos gave this round

| Repo | Result |
|---|---|
| Vibe-Trading alpha library | `d_a12` (alpha101 #12 on daily bars). The other daily alphas either rank a cross-section of stocks, need data we do not have, or fire every day (not selective) |
| claude-trading-skills | Follow-through-day and market-top detectors are daily regime calls with a handful of signals a year: too few trades to judge. The pairs screener was Round 2's `x_spread_rev` (tested, closed) |
| day-trader-skill | Its selective scanner ideas are gap size (candidates `gap_fade` / `gap_go` at 0.5 ADR above) and relative volume on an opening-range break (`orb_vol` 1.5 above) |
| nautilus_trader, vectorbt, ProjectX-Trading-Bot | No new selective intraday rule that is not already tested or a relative of a closed setup |
| NinjaKing (the old bot) | Excluded by Connor's 2026-12-01 decision |

## 5. Dropped before testing (not run, not trials)

| Idea | Why it was dropped |
|---|---|
| CPI, jobs report and FOMC day trades | TradeDay liquidates positions around tier-1 news, so the trade cannot be taken live; and about 32 days a year is about 65 screening trades, below the 80 needed |
| Turn-of-the-month long (last and first days of the month) | Long only. The matched baseline (same bars, random direction) cannot separate a long-only rule from the index's upward drift, so the Time Machine test has no power. Needs a different baseline; Connor's call |
| Last-half-hour momentum on big days (hedging-demand effect) | The old bot's approach list includes last-half-hour momentum (kept out by Connor); Round 1 `tod_mom` is closed |
| Opening-range breakout after a narrow-range day (NR4 / NR7) | Round 1 `orb` plus a new filter = a tweak of a closed setup |
| Failed break of the prior-week high or low (fade) | A sweep-and-reclaim entry: too close to the old bot's sweep approach; Round 1 `pdh_fade` is closed |
| Relative-volume opening drive (first 30 minutes on high volume) | A relative of the "mid-session continuation" idea Round 2 dropped as a tweak of `ts_mom` |
| Inside-day breakout | Round 1 `pdh_break` (a candidate above) with a filter |
| Follow-through day, distribution-day short bias | A few signals a year |
| Two-leg spread trades | Not built: both legs would have to fit one per-trade risk cap. Unchanged from Round 2 |
| Anything using order flow | Track B: pilot data only, no strategy conclusions this round |

## 6. Honest expectations

- 138 tests at a 2-standard-error bar will let about 3 through Stage A by luck alone. The both-halves and
  neighbour rules cut that, not to zero.
- Low-frequency components have few trades, so every statistic is noisier than in Rounds 1 and 2. A component with
  150 out-of-sample trades needs a large edge to reach a Deflated Sharpe of 0.95 against about 780 lifetime trials.
  The most likely outcome is that no component survives and no book is built.
- A component that passes Stage A, or that is profitable out of sample but fails a gate, is a near-miss. It is not
  a winner and it does not go in a book.
