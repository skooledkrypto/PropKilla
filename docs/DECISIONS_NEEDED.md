# DECISIONS NEEDED

Nothing below has been decided. Every item is a config value with a labelled placeholder so the code can run.
Changing a placeholder never needs a code change. When Connor decides, record it in the Decisions log in `CLAUDE.md`.

The research report on real data is the main evidence for D1 to D5. It does not exist yet: the only run so far
used synthetic data, which has no edge by construction and says nothing about any market or strategy.

## Strategy and market

### D1. Markets / instruments
- **Where:** `config/research.yaml` → `markets`; specs in `config/instruments.yaml`.
- **Options:** MNQ, MES, MYM, M2K, MGC, MCL (all six run by default), or others added to `instruments.yaml`.
- **Trade-offs:** more markets = more chances for one to look good by luck (the trial count rises, the Deflated
  Sharpe gets stricter). Tick value sets how finely risk can be sized against a $1,000 drawdown: one MNQ tick is
  $0.50, one MCL tick is $1.00, one MES tick is $1.25.
- **Settles it:** the ranked report on real data, compared against the zero-edge columns; plus which markets the
  chosen firm permits.

### D2. Strategy type
- **Where:** `config/strategies.yaml` (`enabled`, `params`, `grid`).
- **Options built as test subjects:** opening range breakout, VWAP reversion, trend with regime filter. Others can
  be added by writing one class in `research/strategies/`.
- **Trade-offs:** none of the three is a recommendation and none was tuned. Each added strategy or grid value
  raises the trial count.
- **Settles it:** out-of-sample trades ≥ threshold, Deflated Sharpe, PBO, sensitivity plateau, and pass rate well
  above the matched zero-edge baseline.

### D3. Timeframe, session, entry window
- **Where:** `config/research.yaml` → `data.bar_minutes`, `engine.flatten_time`; `config/instruments.yaml` →
  `rth_start` / `rth_end`; each strategy's `entry_start` / `entry_end`.
- **Options:** 1-minute bars (default, most accurate fills) or coarser; RTH only or including overnight.
- **Trade-offs:** the fill model is conservative, and the bias grows with bar size (a 5-minute bar touches both
  stop and target more often, and the stop always wins). Coarser bars therefore understate results.
- **Settles it:** research on real data at 1 minute; parity check against NinjaTrader on the chosen bar size.

### D4. Parameter grids and how much to search
- **Where:** `config/strategies.yaml` → `grid`.
- **Trade-offs:** a wider search finds better-looking results and makes each one less believable. Every variant
  is counted in `research/variant_ledger.json` and feeds the Deflated Sharpe.
- **Settles it:** Connor's call on search budget before looking at results, not after.

### D5. Position size (contracts per trade)
- **Where:** each strategy's `qty` in `config/strategies.yaml`.
- **Trade-offs:** this is the main lever on pass rate AND blow rate. Too small and an evaluation times out (on
  synthetic data the 1-contract random baseline almost never reached the target in 60 days); too large and one
  bad day ends the account. It interacts with D8 (contract limit) and D9 (drawdown type).
- **Settles it:** the prop simulator's pass / blow / timeout split at several sizes, per firm profile.

## Firm

### D6. Prop firm
- **Where:** `config/firms/*.yaml`; `config/research.yaml` → `firms`.
- **Options:** TradeDay (25K intraday and EOD profiles built from the plan page), MFFU, FundedNext Futures,
  Tradeify (templates with UNVERIFIED numbers). Topstep is ruled out.
- **Trade-offs:** see hard constraints in `CLAUDE.md`. Tradeify needs a sole-ownership proof and forbids using
  the bot elsewhere. TradeDay gives no API access and bans third-party bots (ours is self-built).
- **Already settled (2026-12-01):** TradeDay has confirmed local automation (Connor's previous account).
- **Deferred (Connor, 2026-12-01):** fees, payouts and why the earlier MFFU and TradeDay accounts ended. These
  wait until a strategy passes the research gates. No firm spending before then.
- **Settles it:** research results; then the simulator's EV per firm once fees are verified.

### D7. Plan, account size, drawdown type
- **Where:** one YAML per plan in `config/firms/`.
- **Options:** e.g. TradeDay 25K Intraday vs End of Day; larger sizes need new YAML files.
- **Trade-offs:** intraday trailing drawdown trails open profit, so a trade that runs up and comes back can fail
  the account while closing green. EOD trailing only moves on the closing balance. EOD plans usually cost more.
- **Settles it:** the strategy's intra-trade excursions (MAE, intra-trade swing) from research, run through both
  profiles side by side. The report already does this.

### D8. Unverified firm values
**Four TradeDay rules are no longer blocking (Connor, 2026-12-01).** They are config options under
`unknown_rules` in `config/firms/tradeday_25k_*.yaml`, each with a strict and a generous value. The simulator
runs both, the report shows them side by side, gates are judged on the strict reading, and a strategy that
only passes under the generous reading is flagged.
| Rule | Strict | Generous |
|---|---|---|
| Contract limit unit | 2 micros | 2 minis (20 micros) |
| Drawdown lock at starting balance | floor keeps trailing | floor stops at the starting balance |
| Intraday dip below the EOD floor (EOD plan) | fails the account | only the close counts |
| Flat-by time | 15:10 CT (placeholder) | 15:50 CT (placeholder) |

The two flat-by times are placeholders for Connor to set. Flat-by changes the backtest's trades, so it is not
re-simulated: with the engine flattening at 15:00 both readings give the same result. If
`engine.flatten_time` is ever set later than the strict time, those rows fail a flat-by gate under the strict
reading and are flagged.

Everything else marked `UNVERIFIED` in the firm YAMLs is **deferred until a strategy passes the gates**:
| Value | Why it matters |
|---|---|
| TradeDay contract limit unit (2 minis or 2 micros) | A factor of 10 in allowed size. Code reads `unconfirmed` the strict way (2 micros). |
| Does the trailing floor lock at the start balance? | Changes how much room a profitable account has. |
| EOD plans: is the floor enforced intraday or only at the close? (`eod_breach_check`) | Decides whether an intraday dip fails the account. |
| Daily loss limit (none shown for TradeDay) | Extra way to fail. |
| Evaluation fee, billing period, reset fee, activation fee | Drives cost per pass and EV. All current values are guesses. |
| Funded rules: drawdown, payout buffer, minimum days, split, payout frequency, caps | Drives the funded half of EV. All guesses. |
| Flatten-by time | Engine `flatten_time` must be at or before it. |
| MFFU / FundedNext / Tradeify: every number | Templates only. |

## Costs and thresholds

### D9. Cost assumptions
- **Where:** `config/costs.yaml`.
- **Placeholders (the proposals in `CLAUDE.md`):** $1.50 per micro round turn, 1 tick slippage per side, limits
  need 1 tick of trade-through, 0 ticks slippage on targets.
- **Settles it:** the firm's real commission schedule; then the journal's live-vs-backtest report, which measures
  real slippage in ticks.

### D10. Pass/fail thresholds for a strategy
- **Where:** `config/thresholds.yaml`.
- **Placeholders:** ≥ 200 OOS trades, OOS profit after costs, MC pass rate ≥ 60%, pass rate ≥ 20 points above the
  matched zero-edge baseline, Deflated Sharpe ≥ 0.95, PBO ≤ 0.50, EV > 0.
- **Trade-offs:** looser gates let luck through; stricter gates may reject everything. The report shows which
  gate each row fails, so the cost of each gate is visible.

### D11. Budget cap
- **Where:** `config/thresholds.yaml` → `budget_cap_usd` (currently `null`; nothing enforces it yet).
- **Settles it:** Connor. Compare with the report's "cost per pass" and its confidence interval.

### D12. Validation settings
- **Where:** `config/research.yaml` → `validation`.
- **Placeholders:** 20% holdout, walk-forward 60 days train / 20 days test, selection by Sharpe.
- **Trade-offs:** longer training windows are steadier and leave fewer OOS trades. The holdout can only be used
  once honestly; `--unlock-holdout` logs every use.

### D13. Prop simulator settings
- **Where:** `config/research.yaml` → `prop_sim`.
- **Placeholders:** 1,000 simulations, 60 trading days per evaluation attempt, 60 days funded horizon, single-day
  resampling (`block_days: 1`).
- **Trade-offs:** the horizon decides what counts as a timeout and how many monthly fees an attempt costs.
  `block_days > 1` keeps losing streaks together and is more pessimistic.

## Live bot

### D14. Kill-switch settings (bot's own limits)
- **Where (research):** `config/research.yaml` → `prop_sim.overlay`. **Where (live):** strategy properties in
  NinjaTrader, group "PropKilla 2 - Kill switch".
- **Options:** daily profit cap (proposal: 25% of target, to stay under a 30% consistency rule), own daily loss
  stop, drawdown buffer, max trades per day, entry cutoff.
- **Trade-offs:** a profit cap protects the consistency rule and slows the evaluation. A larger drawdown buffer
  stops earlier and wastes usable room. Set the same values in research and live, or the simulation is of a
  different bot.

### D15. Live platform and connection
- **Options:** NinjaScript in NinjaTrader 8 (built here; NinjaTrader 8.1.8.1 is already installed on this PC),
  on a Tradovate or Rithmic connection, or another firm-supported platform (would need a rewrite).
- **Settles it:** the chosen firm's supported platforms and whether its connection passes the sim checklist in
  `live/ninjascript/README.md`.

### D16. Reconciler settings
- **Where:** strategy properties, group "PropKilla 3 - Reconciler".
- **Placeholders:** 2 s grace for transient mismatches, 10 s in-flight timeout, 5 s exit timeout before
  `Account.Flatten`, account-position check on.
- **Trade-offs:** a short grace period risks false incidents on a slow connection (each one flattens and disables
  the bot); a long one leaves a real fault unprotected for longer. Tune from the sim run on the firm's connection.

### D17. News handling
- **Where:** strategy properties, group "PropKilla 4"; calendar CSV maintained by Connor.
- **Options:** block entries only, or also flatten inside windows; fail closed when the calendar is stale, or not.
- **Trade-offs:** there is no automatic calendar source (a web feed would be a second moving part). A stale
  calendar with fail-closed on means no trades; with it off, news is silently ignored.
- **Settles it:** the chosen firm's news rules for evaluation and funded accounts.

### D18. Second safety layer (Risk Guardian AddOn)
- **Options:** run it beside the bot's own kill switch, or not.
- **Settles it:** its licence, and whether the chosen firm allows it (see `CLAUDE.md`).

### D19. Research tooling
- **Built:** Python + Databento loader + own event-driven backtester.
- **Alternatives not built:** NautilusTrader (LGPL), vectorbt (Commons Clause licence) for faster screening.
- **Settles it:** Connor, after seeing whether the current runner is fast and trustworthy enough (a full
  6-market synthetic run takes about a minute).

### D20. Roll handling for continuous contracts
- **Where:** `config/research.yaml` → `data.roll`.
- **Options:** roll on volume crossover or N days before expiry; back-adjust by difference, ratio, or not at all.
- **Trade-offs:** difference adjustment keeps point P&L right and distorts percentage moves on long histories;
  no adjustment leaves fake gaps at rolls that a strategy can "trade".

### D21. Sim-account gate before buying an evaluation
- **Proposal in `CLAUDE.md`:** a sim run with zero reconciler incidents first. Length of that run is not set.

### D22. Data spend and data source
- **Where:** `config/data_spend.yaml` (`project_cap_usd`, currently not set); running total in `docs/DATA_SPEND.md`.
- **Estimates (Databento, 1-minute, ending 2026-12-01, per-contract data as the loader buys it):**

| Market | 1 year | 3 years | 5 years |
|---|---|---|---|
| MNQ | $2.25 | $6.57 | $10.63 |
| MES | $2.06 | $6.00 | $9.89 |
| MYM | $1.60 | $4.67 | $7.81 |
| M2K | $1.53 | $4.46 | $7.42 |
| MGC | $4.62 | $11.05 | $15.61 |
| MCL | $4.45 | $10.31 | $16.58 |
| **All six** | **$16.52** | **$43.05** | **$67.93** |

- **Trade-offs:** five years of all six costs more than the $61.99 of credits. One year cannot reach the 200-trade
  gate for a one-trade-a-day strategy (about 140 out-of-sample days). Credits expire about 2027-01-13.
- **Free alternative found in the old bot's archive:** already-paid 1-minute data for ES, NQ, RTY, YM, GC, CL from
  2024-01-01 to 2026-08-20. Limits: full-size contracts (same prices as the micros, different liquidity), front-month
  continuous with no roll adjustment, Eastern time without a zone, ends in August. Needs an importer.
- **Settles it:** Connor.

### D23. Expected-value gate
- **Options:** keep EV > 0 as a hard gate, or report it only until payout rules are verified.
- **Trade-offs:** evaluation fees are now from the plan page ($99 regular, $39.60 sale, no activation fee), but the
  funded half of EV (payout rules) is still a guess, so a hard gate can pass or fail a strategy on made-up numbers.
- **Settles it:** Connor. Also which fee EV should use (the code uses the regular $99).

### D24. Overnight run blanks (2026-12-02)
- **Where:** `config/overnight.yaml` (`split`), `config/research.yaml` (the lock), and the data purchase.
- **Needed:** data budget in dollars, years of 1-minute history, screening/validation split, and the lock.
- **Evidence and Claude's recommendation:** `docs/RESEARCH_REPORT_2026-12-02.md`, section 7 (5 years of MES, MYM,
  M2K and MCL for $41.70; 45% screening / 35% validation / 20% holdout).
- **Also to confirm:** simulator horizons (120 / 120 trading days) and whether MNQ stays excluded by the
  feasibility screen.
- **Settles it:** Connor.

## Made during unattended run 2026-12-05

Connor was away and said: take the more conservative option, log it here, continue. Every item below is
**Claude's pick, not Connor's decision.** Connor can overturn any of them; the affected results would need a re-run.

### Profile and simulator
1. **Intraday dips on an End of Day account.** Connor's instruction: the floor is checked only at the close, and
   intraday dips are information only. Note for Connor: on 2026-12-01 TradeDay's help centre was recorded as saying
   an intraday dip below the level still fails the account. The report therefore shows, beside every pass rate, the
   pass rate **if a dip did fail the account** (`pass_rate_no_dip`), so both readings are visible. The gate uses
   Connor's reading.
2. **Disabled, not deleted:** `config/firms/tradeday_25k_intraday.yaml` was moved to `config/firms/disabled/`. No
   QuickPay profile existed. The three unverified 50K templates and the 25K EOD profile stay (none is an intraday
   plan and none is used by this run).
3. **Minimum trading days = 3** is now fixed (it was simulated as 3 or 0 before).
4. **Payout consistency basis** (45% of profit since the last payout, or of all profit) is still not published. It
   stays a two-reading rule; the headline is the stricter one (since the last payout).
5. **Funded size scaling (+1 contract per $2,000 of EOD profit).** Modelled on profit left in the account at the
   previous close (after payouts), and capped at the evaluation limit of 5 contracts. Neither detail is published;
   both picks are the stricter ones.
6. **What the drawdown does after a payout** is not published. Unchanged from before: the floor does not move
   down, so a payout shrinks the cushion (the stricter reading).
7. **Per-trade risk sizing.** Contracts = the most whose stop-out costs no more than the risk cap, where a
   stop-out = stop distance + 1 tick of exit slippage + commission, per contract. If one contract already costs
   more than the cap, the trade is skipped (so MNQ always respects the caps). Size is then cut to the stage's
   contract limit.
8. **"Only works at evaluation size" flag.** Raised when the validation trades lose money at the funded limit, or
   when more than 25% of funded trades are cut by the funded limit and fewer than half of funded accounts reach a
   payout.
9. **Information-only 120-day evaluation.** Simulated beside the 21-day one so near-misses that would pass with
   more time can be listed. It is never a gate.
10. **Old runner tests.** `tests/test_runner.py` used the intraday profile; it now uses the 25K EOD profile only.
    The lock test now sets the flag to false itself, because the real flag is true.

### Gates
11. **Activity floor** is measured as the share of trading days with at least one trade taken at the traded size
    (a trade skipped by the risk cap does not count).
12. **Recency gate** uses the last 252 trading days of validation data as "the most recent 12 months".
13. **Profit gate** requires profit after costs both at 1 contract and at the traded size.

### Idea bank and funnel
14. **Screening score risk level:** Stages B and C rank filters and exits at $300 risk per trade (the middle of
    Connor's range). All three risk levels are then tested in Stage C.
15. **Stage C daily risk grid:** daily profit cap none / $900 / $1,350 (45% of the target); daily loss stop none /
    $600; payout reserve $0 / $1,000. With 3 risk levels that is 36 settings per survivor, each counted as a trial.
16. **Changes to setups that were already in the menu** (made before any real-data run): trades-per-day caps raised
    to 3 for the continuous-signal setups (VWAP reversion, intraday trend, climax fade, pressure, run persistence)
    and to 2 for two others, for Connor's speed goal; `persist` gains an n=4 variant; `extreme_fade` now tests 0.5
    ADR only.
17. **Dropped before Stage A for the activity floor, by reasoning:** gap fade and gap continuation at 0.5 ADR,
    range-extreme fade at 0.75 and 1.0 ADR. A measured pre-check then drops any variant whose raw signal appears on
    fewer than 60% of screening days (no trade simulated, not a trial).
18. **Outside breadth data is excluded.** The only free breadth history found (claude-trading-skills' S&P 500
    breadth CSV) covers the window but is marked not point-in-time by its own skill, so it cannot be shown to be
    published before the bar it would be used on. A breadth proxy from our own four index micros is used instead.
19. **Six Vibe-Trading alphas added, ten ideas deferred** to a next-session list for the 1,000-trial budget. The
    list and reasons are in `research/IDEA_BANK.md`.
20. **Stage D pruning.** Connor: keep only components whose removal makes out-of-sample results worse. Filters that
    fail this are removed from the strategy. Exit features and the daily risk rules are tested and reported the
    same way, but not swapped, because the walk-forward and plateau checks are built on the chosen exit.
21. **Random baseline replays are not trials.** The 30 random-direction replays per setup in Stage A are a
    measuring stick, not strategy variants, and are not counted (unchanged from the earlier pre-registration).
22. **The Stage A baseline is random direction at the setup's own entry times**, not random entry times. It isolates
    the direction call, which is what the setup claims to add.

### Data (Part 3)
23. **Bought all five markets at 5 years.** Fresh estimates came to $52.21 for what was not already owned, under the
    $56 pre-approval, so the MCL 3-year fallback was not needed. Nothing was bought twice (the M2K month from
    2026-12-02 was skipped).
24. **Bad-day rules.** A research day is excluded if it has fewer than 60% of its regular-session bars, a hole of more
    than 30 minutes inside the regular session, or a bad tick (a one-bar jump of more than half an average day's
    range that is 80% undone within 2 bars). The thresholds were set before looking at any strategy result. Effects:
    38 or 39 days per index micro (almost all exchange half days) and 1 for MCL. MCL's half days keep 73% of its
    regular session, so they stay in.
25. **2025-04-07 was excluded on M2K, MYM and MCL by the bad-tick rule, but it was a real news whipsaw, not bad
    data.** The rule was applied as written rather than adjusted by hand. One day; it stays in for MES and MNQ.
26. **Data checks ran on research days only.** Holdout bars were not checked for quality; that is deferred until
    Connor opens the holdout. Two mechanical things did touch the whole files: building the roll-adjusted series,
    and one summary line Claude printed after rebuilding it (bar count, last date and lowest adjusted price per
    market). No strategy, return or signal was computed on holdout bars.
27. **Roll bug fixed, series rebuilt from the stored contracts (no new download).** One-digit contract years were
    resolved against the first year of the data, so on a 5-year file the series stopped rolling after the December
    2025 contract. A regression test was added. The affected stretch was inside the holdout period.
28. **Spend ledger repaired.** Claude ran a `git stash` while the download was still writing the ledger, which split
    the purchase records across two copies. The ledger was rebuilt from both and checked: 6 one-minute purchases,
    $52.92 spent in total, $9.07 of credits left. Connor should compare with the Databento portal.

### Research and report (Parts 4 and 5)
29. **No LuxAlgo cross-check was run**, because no strategy met the gates. Running it needs `pnpm install` in the
    reference repo (third-party packages from the internet), which was not worth doing for a strategy that lost
    money out of sample.
30. **Stage A was restarted once** to run it detached with a per-market checkpoint (the first launch would have
    been cut off by a 10-minute limit). Trials are recorded by content, so nothing was counted twice and no rule
    changed between the two launches.
31. **Nothing was done with the 677 unused trials.** The pre-registered menu was run once, as registered. Adding
    ideas after seeing results would have broken the pre-registration, so the deferred list waits for Connor.

## Made during unattended run 2026-12-06 (Round 2)

Connor was away. Each item is Claude's conservative pick, not Connor's decision. Connor can overturn any of them.

### Part 1: rules and gates
32. **Intraday-dip rule applied to both readings.** Connor made the dip a hard fail. The profile had no "generous"
    reading for it, and none was added: strict and generous now differ only in the drawdown lock (and the payout
    consistency basis). Conservative because no reported number relaxes the rule.
33. **"At or below the floor" fails.** TradeDay's wording is "never fall below"; the simulator fails the account when
    equity touches the floor exactly (equity <= floor). The stricter of the two readings.
34. **Intraday equity is measured from each trade's worst point (MAE) on 1-minute bars**, with the stop assumed to
    fill one tick worse. Equity between bars is not seen. A gap through a stop is modelled at the next bar's open.
35. **Activity gate measured on trades actually taken at evaluation size** (trades skipped because one contract
    already exceeds the risk cap do not count), divided by ALL validation trading days, including days with no trade.
36. **Activity pre-check changed to match the new gate.** Before a setup is run, the most trades a day its raw signals
    could give (signal bars per day, capped at its trades-per-day limit) is computed with no P&L. Below 1.0 = dropped,
    not a trial. This is the "structurally cannot average 1 trade a day" test in numbers.
37. **Round 1's run config (`config/overnight.yaml`) is kept as a record and can no longer be run** (its 21-day
    horizon does not match the gate file). Not edited to 39 days, so Round 1's numbers stay reproducible in git only.
38. **The live kill switch (C#) was not changed.** It already treats an end-of-day account as failed the moment
    equity reaches the floor intraday (it has no close-only mode), so it was already on the strict side.

### Part 2: idea bank (all fixed before any Round 2 result)
39. **Ideas that cannot average 1 trade a day were dropped before testing, as instructed.** That removed every
    standalone event trade (CPI, jobs report, FOMC, EIA), the opening-gap study and the last-half-hour trade. The
    event family is tested only as the filter `event:avoid`. If Connor wants those ideas tested, the activity gate
    has to allow a book of several low-frequency setups (a Round 3 question).
40. **Two items on Connor's Round 2 list were already Round 1 setups and were NOT retested** (his rule: closed, no
    retests): the Globex range breakout/fade at the US open (`on_break`, `on_fade`) and the first 30 minutes
    predicting the last 30 (`tod_mom`).
41. **"Mid-session continuation" was dropped as a tweak** of Round 1's `ts_mom` and `extreme_fade`. The intraday
    momentum family is represented by the noise-area breakout only.
42. **Trial allocation: 652 of the 677 allocated, 25 left unused.** Each family got its Stage A cost plus whole runs
    of 45 trials (2 runs for cross-market and ML, 1 for the others). ML was given 130, under Connor's cap of 150.
    A Stage A survivor starts only if its family can pay for its whole run. Unused trials are not moved between
    families.
43. **Kronos short run.** A cap of 30 cannot pay for a full run after 8 Stage A trials, so a Kronos survivor would
    get no filters, 16 exits, 3 risk sizes and 2 removal tests (21 trials).
44. **The random baseline is "same entry bars, random direction"** (as in Round 1), not random entry times. It keeps
    time of day, volatility and trade count identical, so it is the stricter test of the signal's direction.
45. **Stage A fixed exit:** stop 0.25 ADR with an equal target (Round 1's), except a 0.10 ADR stop for the six ideas
    whose horizon is minutes. Chosen before any result.
46. **Cross-market: one leg only, index micros only.** MCL is not in family 1. Two-leg spread trades were not built.
47. **Event calendars:** FOMC from federalreserve.gov, CPI and jobs reports from the BLS yearly schedules
    (cross-checked with ALFRED), EIA days from the EIA archive index. EIA release times before 2026 could not be
    verified, so the whole day is the event. Cancelled October 2025 reports have no row.
48. **Stage B filter menu cut to 8 states** (event, persistence x2, time of day x3, volatility x2) to keep one full
    run at 45 trials. Time-of-day and volatility filters existed in Round 1; applying them to new setups is a new
    combination, not a retest.
49. **ML:** one model type (scikit-learn gradient boosting, added as a free dependency), 8 configurations, signal =
    top/bottom 15% of earlier out-of-sample predictions. No hyper-parameter search beyond the 8.
50. **Kronos:** PyTorch and the Kronos-mini weights are downloaded once from PyPI and HuggingFace (free, public,
    nothing about this project is sent) and run on this PC. Skip rule: over 2 hours projected for the screening
    forecasts = skipped.
51. **Overnight entries (sessions family) use the same 1 tick of slippage** as daytime entries. Optimistic for thin
    hours; flagged wherever a sessions result is reported.
52. **The `persist` filter uses a variance ratio** instead of the Hurst exponent of the nautilus_trader example
    (same idea, simpler to compute and to port to NinjaScript).
53. **`asia_fade` buffer rule fixed before registration.** A signal count on real data (no P&L) showed the first
    version of the 0.05 buffer could almost never fire; it was redefined (price must have closed beyond the range
    by the buffer earlier in the session) before the idea bank was committed.

### Part 3 and 4: research and report
54. **Kronos weights fetched with `curl`** after the HuggingFace downloader crashed on this PC. Same public files,
    stored under `data/store/` (not committed). Kronos stayed in the run (probe: 0.7 hours projected).
55. **Nothing was added after Stage A.** Only 247 of the 677 trials were used because 2 setups survived Stage A. The
    unused trials were not spent on new ideas or on re-tuning the 3 setups with lift of 2 standard errors.
56. **No LuxAlgo cross-check was run** because no candidate met the gates (the instruction made it conditional on
    finalists).

## Made during unattended run (Round 3)

Connor was away (2026-12-06). Each item is Claude's conservative pick, not Connor's decision. Connor can overturn
any of them.

### Track A: registration (all fixed before any Round 3 result)
57. **Trial allocation: 210 of the 250 allowed.** Stage A 138 (every candidate once), exits up to 60 (10 exits x at
    most 6 survivors), the book up to 12. The other 40 stay unused. Caps are per stage and not transferable.
58. **Candidates (a) taken literally from the result files.** Every (setup, variant, market) that the Round 1 or
    Round 2 pre-check dropped is in (83), plus the 4 Round 1 variants dropped "by construction" on all 5 markets
    (20), plus the EIA idea Round 2 dropped for activity (2). Nothing that was ever run is in; a test checks this.
59. **`noise_break` mult=1.5 is included** because it was never run on any market. It is the wider-band sibling of
    the Round 2 MNQ near-miss (mult=1.0, tested, closed). Flagged so its result is not read as a re-tune.
60. **No context filters and no per-component sizing for components.** Filters would cut a few-trades-a-week setup
    below what can be judged, and sizing is a book decision. A survivor costs 10 trials (exits) instead of 45.
61. **Minimum trades for a component: 80 on screening data (was 150), 100 out of sample.** Connor's component gate
    list has no trade count; a once-a-week setup has about 100 trades per 498 days. The confirmed gate of 200
    out-of-sample trades is applied to the book. Components with fewer than 200 are flagged as thin.
62. **"Beats the random-entry baseline" for a component = the Stage A test repeated on validation days**, same
    fixed exit, lift of 2 standard errors or more. The stricter of the readings considered (the other was "lift
    above zero").
63. **Deflated Sharpe, PBO, recency and stress are applied to each component at the existing thresholds** (0.95,
    0.50, last 252 days, the Round 2 stress list). The component's standalone evaluation pass rate is reported as
    information only: Connor moved the speed and pass-rate gates to the book.
64. **Book construction rule:** components in order of Deflated Sharpe; one is left out if its daily P&L correlates
    above 0.70 with one already in; at most 6. The correlation is measured on screening data.
65. **Trades open at the same time are merged and their worst excursions are added** (as if all were at their worst
    together). This overstates drawdown risk; the alternative needs a per-minute equity path for every trade.
66. **Combined position limit:** in time order, a new trade gets only the contracts still free under 50 micros; the
    funded limit cuts the whole open position in proportion.
67. **The book's 12 sizing settings are chosen on screening data** and tested once on validation data. The book's
    PBO gate uses the worst PBO among its components.
68. **New setups (b) are four, all conditioned on daily information:** `streak_rev`, `d_a12` (Vibe-Trading alpha101
    #12 on daily bars), `pwh_break`, `nday_break`. 33 trials.
69. **Ideas dropped before testing:** macro-event trades (cannot be traded live at TradeDay, too few), the
    turn-of-the-month long (long-only: the random-direction baseline cannot test it), last-half-hour momentum (old
    bot's list), opening range after a narrow day, prior-week failed break, relative-volume opening drive,
    inside-day breakout (all relatives of closed setups). Listed in the idea bank, section 5.
70. **EIA setup uses only the 221 standard-Wednesday report days** and enters 5 or 15 minutes after 09:30 CT. The
    39 holiday-moved weeks are left out because their release time could not be verified.
71. **Stage A fixed exits:** as registered in Rounds 1 and 2 for the old candidates; stop 0.50 ADR with an equal
    target for the two open-entry ideas (`streak_rev`, `d_a12`).

### Track A: research
72. **Nothing was added after Stage A.** One candidate advanced; 148 of the 250 trials were used. The other 102 were
    not spent on new ideas or on the near-misses (four candidates had lift between 1.4 and 1.8 standard errors).
73. **No book was built.** The one component that reached validation failed 4 of its 8 gates. A book from rejects
    was not built, not even as an illustration.
74. **An information column was added to component validation:** the Deflated Sharpe with the textbook no-skill
    spread of trial Sharpes. It is never a gate. Added before the real run.
75. **No removal tests for components.** A component has no filters, and the exit menu already contains the
    hold-to-close exits that a "target removed" test would run.

### Track B: order flow
76. **Pilot market: M2K, not MNQ.** Connor's example was 1 to 2 months of MNQ. That costs $41 to $67 for `tbbo`
    ($25 to $40 for `trades`); $8 buys about one week. Three months of M2K `tbbo` cost $5.39: 66 trading days with
    quotes, which serves the two stated purposes (prove the pipeline, estimate signal frequency) far better per
    dollar. Connor may have wanted MNQ regardless; the price table lets him decide.
77. **Schema: `tbbo`** (every trade plus the best bid and ask before it), so book imbalance and microprice could be
    built and tested. 67% dearer than `trades`.
78. **Pilot window 2025-08-01 to 2025-10-31:** the most recent three full months before the holdout (which starts
    2025-12-02). No holdout-period data was bought or read.
79. **Spent $5.39 of the $8 allowed.** $3.68 of credits remain. The pilot was above the $5 ask-first limit; the
    instruction pre-approved up to $8. A hard $8 cap on all tick purchases was added to the loader.
80. **Symbology: the lead-month continuous contract (`M2K.v.0`)**, not the parent symbol (cheaper, no spreads).
81. **Causality rule for ticks:** a print belongs to the bar in which it was received, not the bar of its exchange
    timestamp (53 of 2.58 million prints differ).
82. **Large trade = an aggressor order at or above the 99th percentile of order sizes over the previous 5 sessions**
    (at least 5 contracts), with prints of one timestamp and side merged into one order.
83. **Signal frequencies were counted without reading any price outcome.** No backtest touched the pilot.
84. **Extra free estimates were fetched** beyond the four schemas asked for: the pre-holdout research window, and
    the full-size contracts (RTY, YM, CL, ES, NQ). No cost.
85. **The draft order-flow idea bank is a draft:** 7 setups, 15 variants, 135 trials for M2K, MYM and MCL (225 with
    the full-size "leader" variant). Not registered, not run.

### Tools scout and references
86. **Sub-agents were used for read-only research** (tools scout; order-flow references and cloning three public
    repos into `reference/`). They made no purchases and no Databento calls. Their text was reviewed, not
    re-verified line by line.
87. **Repos cloned into `reference/`:** greysun/Orderflow (MIT), nkaz001/hftbacktest (MIT),
    databento/databento-python (Apache-2.0). Licences are recorded in `docs/REFERENCE_NOTES.md`. No code copied.

## Made by Claude in Round 4 (2026-12-07)

Connor's instruction was one line: "Exhaust all free strategy options before giving up." Everything below is how
Claude read it. They are Claude's conservative picks, not Connor's decisions, and he can overturn any of them.

### Registration (all fixed before any Round 4 result)
88. **What the instruction means.** Read as: run one more round on the data already owned, spending nothing, on
    ideas that were never tested. NOT read as permission to change gates, raise the trial budget, re-tune closed
    setups, build a book from near-misses, or open the holdout. Alternative: Connor may have meant something
    wider (other firms' rules, looser gates); those are his calls and are listed in the report as open levers.
89. **Trial budget for the round: 142, leaving 140 of the lifetime 1,000.** The draft order-flow idea bank needs
    135. "Exhaust" was read as "test every idea worth a trial", not "use every trial". Alternative: use all 282.
90. **Free public data is allowed as a signal.** VIX closes (CBOE) and the 10-year Treasury yield (treasury.gov),
    downloaded with no key and no account. Connor's rule forbids paid API calls; these are free files. Nothing
    about Connor or the project was sent. The files sit in `data/store/external/` and are not committed.
    FRED timed out twice, so the Treasury's own files were used for the yield.
91. **One-sided setups get timing baselines** (random minute; random day), and the lower z counts. Round 3 dropped
    turn-of-the-month for the lack of such a baseline and called it "Connor's call". Claude chose the stricter of
    the options it could see: the rule must beat being long at other times AND on other days. Alternative: count
    the market's drift as edge (the random-direction baseline cannot, and a drift-only rule would then pass on
    drift alone).
92. **Thresholds were picked after counting raw signals** on screening days (no trade simulated, no P&L). One was
    moved for that reason: `vix_spike` 0.10 (71 days) became 0.08 (98 days), because Stage A needs 80 trades.
93. **Overnight trades use the daytime cost model** (1 tick a side). Optimistic at 01:00 CT and on Sunday evening,
    most of all for M2K and MYM. The 2x slippage stress covers part of it.
94. **The whole-night variant ends about 07:00 CT** (840 minutes from 17:00), so that nothing is held into the
    07:30 CT data releases, where TradeDay liquidates positions.
95. **Turn of the month uses the weekday calendar and ignores holidays**, so the days are known in advance.
96. **Two-leg pairs are modelled as one synthetic instrument** with fixed contract counts (2 MNQ : 3 MES, 3 MYM :
    2 MES, 3 M2K : 1 MES), both legs' costs, bars only where both legs traded, and stops checked at bar opens
    and closes. Stop fills are somewhat optimistic. The "+$1 commission" stress adds $1 per pair, not per
    contract. If a pair reached the book, Stage K stops with an error until the book counts contracts per leg.
97. **Ideas dropped without a test** are listed with reasons in `research/IDEA_BANK_ROUND4.md` section 5
    (multi-day holds, news days, day-of-week rules, a second machine-learning pass, the tick pilot, and others).
98. **`research/round3_run.py` was edited** to let a later menu supply its own baseline test and per-setup exit
    lists. Round 3's behaviour is unchanged (its tests pass); its results were not re-run.

## Previously failed (from the old bot; full evidence in `docs/PRIOR_BOT_REVIEW.md`)

These are kept out of the first research run. `config/strategies.yaml` lists them under `previously_failed` and the
runner refuses to run a strategy with one of those names. Bringing one back is Connor's decision.

| Approach | What happened | Claude's verdict |
|---|---|---|
| MNQ sweep, displacement, fair-value-gap entry with a confluence score | Backtests of 76% to 88% win rate were in-sample, had no costs and used future 4-hour data. Walk-forward: profit factor 0.93. About 5 live fills, net negative | **Strategy failed** (no edge survived honest testing). Live execution also failed, so live results add nothing |
| ATR-normalised sweep on MCL, MYM, MGC, MES (2x stop, 3R target) | "Robust" edge vanished with realistic costs; exit chosen and validated on the same data; look-ahead. Live: 23 trades, 4 wins, zero targets hit | **Unclear, leaning strategy.** Too few clean live trades to be sure; execution faults contaminated the record |
| EMA bounce fallback (MNQ) | Disabled after "45% WR failed live validation" | **Strategy failed** (thin record) |
| AI go/no-go trade gate (LLM veto on each signal) | Never backtested or A/B tested; old project called it a net negative and removed it | **Failed: no evidence of value**, and it made the live system different from the backtested one |
| VLM chart filter | AUC 0.474 on 39 charts; never live | **Failed: no skill** |
| Python-to-NinjaTrader file bridge | Orphaned 10-lot position, inverted take-profit, 15 contracts against a cap of 5, lost signals, kill switch on wrong numbers | **Execution failed.** Already ruled out in `CLAUDE.md` |

**Not classed as failed, but Connor should know:** the old research also screened an opening-range breakout and a
VWAP reversion on MNQ (never live). Its conclusion was "nothing cleared the bar"; the opening-range breakout was the
only one positive in both windows, on 34 trades. PropKilla's current test subjects include an opening-range breakout
and a VWAP reversion with different rules. Whether they stay in the first run is Connor's call (D2).

