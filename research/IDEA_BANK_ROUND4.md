# Idea bank, Round 4 (pre-registered 2026-12-07, before any Round 4 result)

Connor's instruction of 2026-12-07: **"Exhaust all free strategy options before giving up."** Round 4 tests what
is left that costs nothing: ideas that Rounds 1 to 3 could not test with the tools they had. Same 5 years of
1-minute data (MES, M2K, MYM, MCL, MNQ), same account (TradeDay FastPass 50K End of Day), same gates. No data is
bought. This file was committed before any Round 4 backtest was run on real data. The code is `research/round4.py`
(menu) and `research/round4_run.py` (pairs and the run); the stages are Round 3's (`research/round3_run.py`); the
settings are `config/round4.yaml`. Nothing in them changes after Stage A starts.

**What was looked at before this file was written:** only how often each raw signal fires on screening days
(`uv run python -m research.round4_run --counts`). No trade was simulated and no profit or loss was read. The
counts were used for one thing: to pick thresholds that give 80 or more screening signals (one threshold was moved:
`vix_spike` 0.10 had 71 signal days, so 0.08 with 98 is registered instead).

## 1. Why these ideas were not tested before

| Gap in Rounds 1 to 3 | What Round 4 adds |
|---|---|
| The Stage A test compares a setup with the same entries in a random **direction**. A long-only rule looks the same as its own baseline, so long-only ideas were dropped ("Connor's call") | Baselines that keep the direction and move the **timing** (section 3). This opens overnight drift, turn of the month, options-expiry week and VIX spikes |
| "Data we do not have" (VIX, yields) | Free public daily series: the VIX close from CBOE and the 10-year Treasury yield from treasury.gov. No key, no paid API |
| Time exits counted bars, and overnight minutes without a trade have no bar | An exit by the clock, so an overnight trade ends when it should |
| Two-leg spread trades were "not built" in Rounds 2 and 3 | Three index pairs as synthetic instruments with both legs' costs |
| Daily trend was only ever a filter | The sign of the daily trend as the direction of an intraday trade |

## 2. Trial allocation (fixed now; not moved between stages)

282 of the lifetime 1,000 trials were left (718 used).

| Stage | What | Trials |
|---|---|---|
| A | every candidate below, once: setup x variant x market | 70 |
| C | up to 10 exits for each Stage A survivor, at most 6 survivors | up to 60 |
| K | the book: 12 sizing and daily-risk settings, one book | up to 12 |
| | **Round 4 budget** | **142** |
| | Left unused on purpose | 140 |

The 140 are kept because the draft order-flow idea bank (`docs/ORDER_FLOW_IDEA_BANK_DRAFT.md`) needs 135 if Connor
ever buys that data. Spending them now would close that door for nothing: every idea Claude judged worth a trial is
in the 70 below.

## 3. The stages (Round 3's, with two additions)

Stages A, C, V and K, the component gates and the book gates are exactly those of
`research/IDEA_BANK_ROUND3.md` section 2 and `config/thresholds.yaml`. The activity rule (1 trade a day) applies to
the book. The two additions:

- **Baselines for one-sided setups.** If every trade of a setup is in the same direction, Stage A and the
  "beats random" gate on validation data use:
  - *random minute*: the same days and the same direction, with the entry minute drawn at random from the minutes
    the setup could have used (any regular-session minute for a setup that enters at the open; any minute from
    17:00 CT that leaves room for the hold for an overnight setup);
  - *random day*: the same clock minute and direction on days drawn at random. Used only when the setup fires on
    fewer than 90% of days (otherwise there are no "other days").
  30 draws each. The setup's z is the **lower** of the two. In words: a long-only rule must beat simply being long
  at other times and on other days by 2 standard errors. Two-sided setups keep the random-direction baseline.
- **Clock exits.** Overnight setups leave `hold` minutes after the entry by the clock (stop 0.50 ADR in Stage A).
  Their Stage C menu is 9 exits: stop 0.25 / 0.50 / 0.75 ADR x hold 0.5 / 1 / 1.5 times the registered hold, with
  grid neighbours. All other setups use Round 3's 10 exits.

Stage A fixed exits: stop 0.50 ADR with an equal target for ideas entered at the open and held for hours (`tom`,
`opex`, `d_trend`, `vix_spike`, `vix_div`, `yld_shock`), as for Round 3's open-entry ideas; stop 0.25 ADR with an
equal target for `wk_gap_fade`, `wk_gap_go` and `pair_rev`; the clock exit for `on_drift` and `on_dip`.

The holdout (last 20% of every market's days) is dropped in code before any bar is loaded. Pairs are built from
the legs' research bars, and the outside series are cut at the last research day, so the holdout period of no
series is read. It is not opened.

## 4. The candidates (70 tests)

Every rule uses only data known at the close of the signal bar; the trade is filled at the next bar's open. One
trade a day unless stated. "Index" = MES, MNQ, MYM, M2K.

### Overnight (index; entries in Globex hours)

| Setup | Source | Rule | Why an edge could exist | Variants | Trials |
|---|---|---|---|---|---|
| `on_drift` | Boyarchenko, Larsen and Whelan, "The Overnight Drift" (New York Fed staff report): US equity futures earn most of their return overnight, concentrated around the European open. General knowledge, not a repo | Long at the clock time `t0`, out `hold` minutes later | Dealers who absorbed the US close's order imbalance lay it off when European liquidity arrives. Known weakness: published in 2020; such effects fade | t0 01:00 CT, hold 120 min (the European-open window); t0 17:00 CT, hold 840 min (the whole night, out about 07:00 CT, before the 07:30 CT US data releases) | 8 |
| `on_dip` | Same paper: the drift is larger after a sell-off in the US session | Long at 01:00 CT for 120 minutes, only if the previous regular session closed `k` ADR or more below the one before | Same mechanism, stronger when dealers are long inventory after a down day | k=0.25; k=0.40 | 8 |

### Calendar (index; long only, from the regular-session open)

| Setup | Source | Rule | Why an edge could exist | Trials |
|---|---|---|---|---|
| `tom` | Turn-of-the-month effect (Lakonishok and Smidt 1988; Ogden 1990). General knowledge | Long on the last weekday of a month and the first three weekdays of the next (weekday calendar, holidays ignored, so the days are known in advance) | Month-end pension, salary and fund flows. Dropped in Round 3 only because the baseline could not judge a long-only rule | 4 |
| `opex` | Options-expiry-week effect (Stivers and Sun 2013). General knowledge | Long Monday to Friday of the week holding the third Friday | Hedging flows as large monthly options decay. Honest prior: weak and probably gone | 4 |

### Daily trend sign (all 5)

| Setup | Source | Rule | Why an edge could exist | Variants | Trials |
|---|---|---|---|---|---|
| `d_trend` | Time-series momentum (Moskowitz, Ooi and Pedersen 2012), held intraday only because the account must be flat every afternoon. General knowledge | Yesterday's close above the close `n` sessions earlier: long from today's open. Below: short | Trends in futures persist for weeks. Known weakness: most of a trend's return is earned overnight, which this account cannot hold | n=20; n=60 | 10 |

### Free outside data (index; from the regular-session open)

A value dated D is used only on trading days after D. VIX closes at 15:15 CT; the Treasury publishes the yield
curve the same afternoon. Live trading would need these two numbers each morning from a source TradeDay accepts
(NinjaTrader can chart the VIX index and 10-year note futures; not checked).

| Setup | Source | Rule | Why an edge could exist | Variants | Trials |
|---|---|---|---|---|---|
| `vix_spike` | Volatility risk premium and short-term reversal after fear spikes. General knowledge | Long when the last VIX close is (1 + k) times the average of the 10 closes before it, or more | A jump in implied volatility marks forced hedging; the days after tend to pay for carrying risk | k=0.05; k=0.08 | 8 |
| `vix_div` | VIX and index divergence, a common practitioner signal. General knowledge | Yesterday VIX and the index both rose: short. Both fell: long | VIX rising in a rally = protection being bought into strength; VIX falling in a decline = no fear, selling is orderly | (none) | 4 |
| `yld_shock` | Cross-asset momentum from bonds to stocks (slow diffusion of rate news). General knowledge | Yesterday's change in the 10-year yield was `k` or more times the standard deviation of the 20 changes before it. Yield up: short. Yield down: long | In 2022 to 2025 equities repriced with rates; a large rate move may not be fully absorbed the same day. Known weakness: the sign of the stock-bond link changes between regimes | k=0.75; k=1.25 | 8 |

### The Sunday reopen (all 5; entry at the first bar of the week)

| Setup | Source | Rule | Why an edge could exist | Trials |
|---|---|---|---|---|
| `wk_gap_fade` | Weekend-gap behaviour. General knowledge. Different event from Round 1's daily gap (regular-session open against the prior close) | The week's first bar opens above the last close of the previous week: short. Below: long | Thin Sunday-evening liquidity overreacts to weekend news | 5 |
| `wk_gap_go` | The mirror | Same gap, traded in its direction | Weekend news is real information that Asia keeps pricing | 5 |

Both are counted as trials. Slippage is assumed to be the usual 1 tick; on a Sunday evening that is optimistic.

### Two-leg pairs (three pairs; regular session; up to 3 trades a day)

A pair is traded as one position: long the pair = long leg A and short leg B. Contract counts are fixed and make
the legs roughly equal in dollars: **MNQ_MES** = 2 MNQ against 3 MES, **MYM_MES** = 3 MYM against 2 MES,
**M2K_MES** = 3 M2K against 1 MES.

- Costs are both legs': $1.50 per contract and 1 tick on every contract per side ($7.50 commission and $9.50
  slippage a round turn for MNQ_MES at one unit).
- A pair has a bar only for minutes in which both legs traded. Its high and low are the higher and lower of its
  open and close, because the legs' own highs and lows do not happen together. So a stop on a pair is checked at
  bar opens and closes, and is filled at the stop level plus slippage. A real bot would exit both legs at market a
  moment later, so stop fills are somewhat optimistic.
- The account limit counts every contract: 50 micros = 10 units of MNQ_MES or MYM_MES, 12 of M2K_MES.
- If a pair ever reached the book, the book code must first be taught to count its contracts per leg. Stage K
  stops with an error in that case, to be fixed before any book result is read.

| Setup | Source | Rule | Why an edge could exist | Variants | Trials |
|---|---|---|---|---|---|
| `pair_rev` | Pairs trading (claude-trading-skills `pair-trade-screener`, vectorbt `PairsTrading`): the two-leg version that Rounds 2 and 3 deferred | The pair's dollar value is `z` standard deviations above its mean over the last `win` regular-session minutes: short the pair. Below: long | With both legs on, market direction cancels and only the relative move is left. Honest prior: the relative move of two indices is mostly real information; and the one-leg version (`x_spread_rev`) showed nothing in Round 2 | win=60 z=2.0; win=120 z=2.0 | 6 |

**Stage A total: 8 + 8 + 4 + 4 + 10 + 8 + 4 + 8 + 10 + 6 = 70 trials.**

Neighbour rule: as before. A setup with one variant uses the same setup on a related market (another index, or
another pair).

## 5. Dropped before testing (not run, not trials)

| Idea | Why it was dropped |
|---|---|
| Any setup tested in Rounds 1 to 3, with a new threshold, filter or exit | Closed by Connor's rule. The four Stage A near-misses and the noise-area breakout are not re-tuned |
| Holding for days (swing, trend following, carry) | The account must be flat every afternoon (TradeDay liquidates at 15:50 CT) |
| Pre-FOMC drift, CPI and jobs-report trades | TradeDay liquidates around tier-1 news; about 8 to 32 days a year is too few to judge |
| Pre-holiday long | About 9 days a year |
| Day-of-the-week rules | No mechanism Claude can state; five weekdays x two directions per market would be a search, not a hypothesis |
| VIX term structure (VIX against 3-month VIX) | Backwardation lasts a few weeks a year: under 80 screening signals expected. Not downloaded |
| Commitments of Traders positioning | A weekly signal with a horizon of weeks; cannot be held |
| Dollar index, credit spreads | The free official series are published with a lag (weekly release), so a rule on them could not be traded the next morning |
| MCL around the 13:30 CT settlement | The MCL session in `config/instruments.yaml` ends at 13:30 CT, where positions are flattened |
| A second machine-learning pass with new features | The family was tested in Round 2 (40 trials) and is closed; a new feature list is a tweak |
| Anything from the 3 months of M2K tick data | Connor's rule: no strategy conclusions from the pilot; and 3 months is too short |
| Options-positioning (gamma) levels, news or sentiment feeds | Paid data, or LLM or paid API calls inside the research loop, both ruled out |
| Averaging down, grids, martingale sizing | Trade management, not an edge; it raises the chance of touching the trailing drawdown |
| A book built from near-misses | Never (Connor) |

## 6. Honest expectations

- 70 tests at a 2-standard-error bar let about 1 or 2 through Stage A by luck alone.
- After 718 trials with fewer Stage A passes than chance predicts, the base rate for a new idea is low. The
  overnight drift is the best-documented effect in this list and the most likely to show lift; it is also small
  per trade (a few dollars per micro before costs of about $4), so costs may take all of it.
- The Deflated Sharpe gate as implemented asks for a Sharpe ratio of about 4 a year (see the Round 3 report). No
  realistic component clears it. That gate is not changed here; the "textbook spread" version is reported beside
  it as information, as in Round 3.
- A component that passes Stage A, or that is profitable out of sample but fails a gate, is a near-miss. It is not
  a winner and it does not go in a book. If no component survives, there is no book and the report says so.
