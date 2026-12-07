# PROGRESS

If a session restarts: read this file, then `docs/FINAL_SUMMARY.md`.

## Recap for the next session (written 2026-12-07, end of session 8: research concluded)

**RESEARCH IS CONCLUDED (Connor, 2026-12-07): no more rounds.** The real-data lock is back on
(`real_data_research_confirmed: false`); only Connor reopens it. Read `docs/FINAL_SUMMARY.md` first. A later public
version would follow `docs/PUBLIC_RELEASE_CHECKLIST.md`. The repo is committed locally; Connor pushes it to a new
private GitHub repo himself. The Round 4 notes below are kept as the record of the last round.

If a session restarts: read this recap, then `docs/RESEARCH_REPORT_ROUND4_2026-12-07.md`.

**Where things stand:** on 2026-12-07 Connor said "Exhaust all free strategy options before giving up." Claude
ran Round 4: 70 pre-registered tests of ideas the earlier rounds could not test (overnight drift, turn of the
month, expiry week, daily trend sign, free VIX and Treasury-yield data, the Sunday-reopen gap, two-leg index
pairs). **Nothing passed. No component survived, so no book was built.** The holdout has never been opened.

- 1 of 70 advanced (MYM, follow the Sunday-reopen gap); it failed 6 of 8 component gates on validation data.
- Four rounds in total: 580 setup-market tests, 7 with lift of 2 standard errors (chance predicts about 13), none
  held up on validation data.
- Claude's judgement: the free strategy options on this data are exhausted.

**Numbers to remember:** 798 lifetime trials used (202 left of 1,000). $3.68 of Databento credits left (expire
about 2027-01-13); $58.31 spent on data in total; no evaluation bought. 239 Python tests pass.

**Waiting on Connor:**
1. Read the Round 4 report (short). Section 5 lists what is left.
2. Choose: stop (Claude's recommendation), or one capped attempt with order-flow data (about $150 for 2 years of
   `tbbo` on M2K, MYM and MCL; 135 of the 202 remaining trials; NinjaTrader parity check first).
3. Items 88 to 98 in `docs/DECISIONS_NEEDED.md` are Claude's readings of the one-line instruction; correct any.
4. Still open from before: the Deflated Sharpe method question, the M2K slippage model, and the Round 1
   housekeeping (rotate the old Tradovate secret, fix line 1 of `.env`, compare the ledger with the Databento
   portal, back up the repo).

**Do not** re-tune any near-miss (noise-area breakout, `yld_shock`, `d_trend`, `wk_gap_go`), run the draft
order-flow idea bank, buy data, or open the holdout without Connor.

## Earlier recap (end of session 7: Round 3 unattended run)

If a session restarts: read this recap, then `docs/RESEARCH_REPORT_ROUND3_2026-12-06.md`.

**Where things stand:** Connor ordered Round 3 on 2026-12-06 (Track A: a book of low-frequency strategies; Track B:
order-flow prices, pilot and pipeline; a tools scout). It is finished. **No book passed: no component survived, so
no book was built.** The holdout has never been opened.

| Part | Status | Where |
|---|---|---|
| 0. Decisions logged; activity gate moved to the book | Done | `CLAUDE.md`, `config/thresholds.yaml` |
| A1. Track A pre-registration (138 tests, 24 setup names) | Done, committed before any result | `research/IDEA_BANK_ROUND3.md`, `research/round3.py`, `config/round3.yaml` |
| A2. Track A on real data | Done: 138 tests, 1 advanced (MES `noise_break` mult=1.5), 0 survived validation, no book | `research/runs/2026-12-06-round3/` |
| B1. Order-flow cost table | Done | `docs/ORDER_FLOW_COSTS.md`, `data/orderflow_costs.json` |
| B2. Pilot purchase | Done: 3 months of M2K `tbbo`, $5.39 (cap $8) | `docs/DATA_SPEND.md` |
| B3. Order-flow pipeline and tests | Done, run on the pilot (frequency only) | `research/orderflow.py`, `tests/test_orderflow.py`, `research/orderflow_pilot.py` |
| B4. Draft order-flow idea bank (NOT run), NinjaScript note | Done | `docs/ORDER_FLOW_IDEA_BANK_DRAFT.md`, `docs/ORDER_FLOW_NINJASCRIPT.md` |
| T. Tools scout | Done | `docs/TOOLS_SCOUT.md` |
| R. Report | Done | `docs/RESEARCH_REPORT_ROUND3_2026-12-06.md` |

**Numbers to remember:** 718 lifetime trials used on this dataset (282 left of 1,000). $3.68 of Databento credits
left (expire about 2027-01-13); $58.31 spent on data in total; no evaluation bought. 221 Python tests pass.

**Waiting on Connor:**
1. Read the Round 3 report. Section 6 lists what Claude decided without him and the recommended next step.
2. Choose: stop, or one last capped attempt with order-flow data (about $150 for M2K, MYM and MCL `tbbo`; MNQ and
   MES are far dearer). Claude's recommendation: do not buy yet; if continuing, do the NinjaTrader parity check
   first (cents of data plus one recorded sim session).
3. Two method questions that should be settled before any further result: how the Deflated Sharpe spread is
   measured (the bar is now about 4.0 a year), and the slippage model for multi-contract M2K orders (median 3
   contracts at the best price).
4. Round 1 housekeeping is still open (rotate the old Tradovate secret, fix line 1 of `.env`, compare the ledger
   with the Databento portal, back up the repo).

**Do not** re-tune the noise-area breakout (near-miss on MNQ in Round 2, failed on MES in Round 3) or the four
Stage A near-misses, run the draft order-flow idea bank, buy more data, or open the holdout without Connor.

## Earlier recap (end of session 6: Round 2 unattended run)

If a session restarts: read this recap, then `docs/RESEARCH_REPORT_ROUND2_2026-12-06.md`.

**Where things stand:** Connor ordered Round 2 on 2026-12-06 (new strategy types, same data, FastPass 50K EOD with
the intraday dip as a hard fail, 39-day speed gate, 1 trade a day). It is finished. **Nothing passed.** The holdout
has never been opened. No data was bought.

| Part | Status | Where |
|---|---|---|
| 1. Rule fix and new gates, decisions logged | Done | `CLAUDE.md`, `config/thresholds.yaml`, firm profile, `risk/rules.py` |
| 2. Idea bank pre-registered before any result (21 setups, 8 families, trial caps) | Done | `research/IDEA_BANK_ROUND2.md`, `research/round2.py`, `config/round2.yaml` |
| 3. Funnel on real data | Done: 201 tests, 2 advanced from A, 1 reached validation, 0 winners | `research/runs/2026-12-06-round2/` |
| 4. Report | Done | `docs/RESEARCH_REPORT_ROUND2_2026-12-06.md` |

**Numbers to remember:** 570 lifetime trials used on this dataset (430 left of 1,000). $9.07 of Databento credits
left (expire about 2027-01-13). 185 Python tests pass.

**Waiting on Connor:**
1. Read the Round 2 report. Section 8 lists what Claude decided without him; section 9 the options.
2. Choose: revisit the gates, buy order-flow data, allow a book of low-frequency setups, or stop.
3. Round 1 housekeeping is still open (rotate the old Tradovate secret, fix line 1 of `.env`, back up the repo).

**Do not** re-tune the MNQ noise-area breakout or add ideas to the Round 2 menu without Connor. Do not open the
holdout: no finalist qualifies.

## Earlier recap (end of session 5: Round 1 unattended run)

If a session restarts: read this recap, then `docs/RESEARCH_REPORT_2026-12-06.md`.

**Where things stand:** Connor lifted the halt on 2026-12-05 and ordered one unattended run on TradeDay FastPass
50K End of Day. It is finished. **Nothing passed.** The real-data lock is true. The holdout has never been opened.

| Part | Status | Where |
|---|---|---|
| 1. Decisions logged; FastPass profile from Connor's numbers; close-only drawdown; risk sizing; speed, activity and recency gates | Done | `CLAUDE.md`, `config/firms/tradeday_fastpass_50k_eod.yaml`, `config/thresholds.yaml`, `sim/prop_sim.py` |
| 2. Idea bank audit, mined ideas, pre-registration | Done, committed before any real-data result | `research/IDEA_BANK.md` |
| 3. Data: 5 years of 1-minute bars for MES, M2K, MYM, MCL, MNQ ($52.21); checks; MNQ noise check (feasible) | Done | `docs/DATA_SPEND.md`, `docs/DATA_CHECKS_2026-12-05.md` |
| 4. Funnel on real data, stages A, B, C and validation | Done: 171 variants run, 2 advanced from A, 1 reached validation, 0 winners | `research/runs/2026-12-05/` |
| 5. Morning report | Done | `docs/RESEARCH_REPORT_2026-12-06.md` |

**Numbers to remember:** 323 lifetime trials used on this dataset (`research/trial_ledger_real.json`, never reset;
677 of this run's budget unused). $52.92 of Databento credits spent in total, $9.07 left (expire about 2027-01-13).
160 Python tests pass.

**Waiting on Connor:**
1. Read the report. Sections 8 (what Claude decided without him) and 9 (housekeeping) need him.
2. Choose a next step (report section 10): ask TradeDay the two rule questions; run the deferred and new idea
   families with the trials left; reconsider the 21-day speed gate; or stop.
3. Housekeeping: rotate the old Tradovate secret; fix line 1 of `.env` (a text line with no `=`); compare the
   ledger with the Databento portal; back the repo up to a private GitHub repo (steps in the report) and copy
   `data/store/` somewhere safe.

**Do not** add ideas to the menu and re-run without Connor: the menu was pre-registered and run once. Do not open
the holdout: no finalist qualifies.

## Benchmark (2026-12-01, end of session 3, commit `f2f1f4f`)

| Build-order step | Status |
|---|---|
| 1. Data access for many markets | Built and proven on one real download (M2K, one month). Multi-year data not bought yet |
| 2. Backtest harness with costs | Built, tested on synthetic data only |
| 3. Validation tools and prop-rules simulator | Built; both readings of four unconfirmed TradeDay rules reported side by side |
| 4. Strategy research across markets | **Not started on real data.** Locked until Connor confirms gates, budget, costs and data spend |
| 5. Live platform (NinjaScript) | Code compiles and passes 153 offline checks; has never run inside NinjaTrader or placed an order |
| 6. Reconciler, kill switch, sim run | Code and tests exist; the 14-step sim checklist has not been run |
| 7. Evaluation purchase | Not started, by decision (strategy first) |

- **Tests:** 118 Python tests pass (rerun at the end of session 3); 153 C# checks (last run in session 1, C# not
  touched since).
- **Money spent:** $0.12 of Databento credits; $61.87 left. No evaluation or firm spending.
- **Strategies with evidence of an edge:** none. The only full run so far is on synthetic no-edge data (0 of 90
  rows meet the gates, as expected). The old bot's five approaches failed and are blocked from the first run.
- **Biggest remaining risks:** no strategy found yet; firm payout rules unknown, so EV is partly a guess; the
  live code is untested in NinjaTrader.

The "Final summary" below is the session 1 snapshot. Its lines about no Databento request, synthetic-only data
and no `.env` are out of date: see the recap and benchmark above.

**Session log**
| Session | Date | What happened |
|---|---|---|
| 1 | 2026-12-01 | Autonomous build of all 13 items; docs written; Connor asked for an end-of-session summary and a start-of-session recap every session. |
| 2 | 2026-12-01 | Connor: strategy first, TradeDay automation confirmed, firm questions deferred. Built strict/generous readings of four unknown TradeDay rules (config, simulator, report, flag). Fixed a simulator bug: an account that reached the target before the minimum trading days stopped one day short and timed out, which understated pass rates on any plan with a minimum-days rule. Added a real-data research lock and a 1/3/5-year Databento cost estimate. 114 Python tests pass. Full synthetic run: 92 s, 0 of 90 rows meet the gates under either reading. |
| 3 | 2026-12-01 | Committed session 2. Databento key verified; spend guard built; M2K one-month test download ($0.12) found and fixed a roll bug (tail of every download switched to the thin back month; thin serial months now skipped). Cost estimates for 1/3/5 years. Old bot NinjaKing reviewed: no evaluation passed, backtests had look-ahead and no costs, execution bridge failed repeatedly; one secret found in its git history (names only in the review). Connor's message left gates, EV gate, flat-by times and the spend cap blank, so those were not logged as decided. |
| 4 | 2026-12-02 | Overnight run instruction (FastPass 50K EOD only). Official FastPass rules fetched and profiled; simulator now models the 5 x $150 payout rule, cycle consistency, payout cap and reserve. Feasibility screen on real daily bars ($0.60): 4 of 40 products pass at 1 contract. Idea bank pre-registered (19 setups, 17 filter states, 16 exits, 1,000-trial budget). Staged-composition funnel built and run end to end on synthetic data (no-edge: 0 of 68 setups advance; planted edge: found, and still refused as a winner on fewer than 200 out-of-sample trades). Real-data research did not start: budget, years and split were blank and the lock is Connor's. |
| 5 | 2026-12-05/06 | Unattended run ordered by Connor (halt lifted). FastPass 50K EOD profile rebuilt from his numbers: close-only drawdown with an information column for intraday dips, risk-based sizing ($200/$300/$400), funded size scaling, 21-day speed gate, activity floor, recency gate. Idea bank audited and pre-registered (26 setups, 46 variants, 21 filter states, 18 exits). Bought 5 years of 1-minute data for 5 markets ($52.21). Found and fixed a roll bug (series stopped rolling after December 2025). Funnel on real data: 171 variants, 2 beat random direction, 1 reached validation and lost money out of sample. Nothing passed. 323 trials used. Holdout not opened. |
| 6 | 2026-12-06 | Round 2 unattended run. Intraday dip to the floor made a hard fail; 39-day speed gate; 1 trade/day activity gate. Funnel made menu-driven with per-family trial caps. 21 new setups pre-registered (cross-market, cross-sectional, sessions, noise area, regime switch, periodicity, ML walk-forward, Kronos). 201 tests on real data: 3 with lift of 2 standard errors, 2 advanced, 1 reached validation and failed 4 gates and the stress test. Nothing passed. 247 trials used (570 lifetime). Holdout not opened. |
| 7 | 2026-12-06 | Round 3 unattended run. Track A: activity gate moved to the book; 138 pre-registered tests of low-frequency setups (105 never-run candidates from Rounds 1 and 2, 33 new); 1 advanced, 0 survived validation, no book built; book simulator written and tested. Track B: free cost estimates for 4 tick schemas; pilot of 3 months of M2K tbbo for $5.39; order-flow pipeline with a look-ahead test; draft order-flow idea bank (not run); NinjaScript feasibility note. Tools scout: nothing to use now. 148 trials used (718 lifetime). Holdout not opened. |
| 8 | 2026-12-07 | Round 4 ("exhaust all free strategy options"). 70 pre-registered tests of ideas not testable before: timing baselines for long-only rules, free VIX and Treasury-yield data, clock exits, two-leg pairs. 1 advanced (MYM Sunday-gap follow), 0 survived validation, no book. 80 trials used (798 lifetime). Nothing spent. Holdout not opened. |

## Final summary (autonomous build session, 2026-12-01)

### Built
| # | Component | Where |
|---|---|---|
| 1 | Project skeleton, uv + Python 3.12 venv | repo root |
| 2 | 23 of 23 reference repos cloned (gitignored) + licence notes | `reference/`, `docs/REFERENCE_NOTES.md` |
| 3 | Config system: 6 instruments, costs, thresholds, 5 firm profiles, typed loader | `config/` |
| 4 | Data layer: Databento loader with $10 cost guard, Parquet store, rolls, CME calendar, synthetic generator | `data/` |
| 5 | Backtest engine: event-driven, conservative intrabar fills, MAE/MFE, intra-trade drawdown | `research/backtest/` |
| 6 | Strategy library: ORB, VWAP reversion, trend + regime filter, random entry (test subjects) | `research/strategies/` |
| 7 | Validation: walk-forward, holdout, Monte Carlo reshuffle, Deflated Sharpe, PBO, sensitivity, variant ledger | `validation/` |
| 8 | Prop-rules simulator: intraday / EOD / static drawdown, daily loss, consistency, limits, fees, funded EV, zero-edge baselines | `risk/`, `sim/` |
| 9 | Research runner + ranked Markdown/HTML report | `research/runner.py`, `research/report.py` |
| 10 | NinjaScript: unmanaged strategy base, reconciler, kill switch, news blocker, heartbeat, log, Telegram, ORB port, sim plumbing test | `live/ninjascript/` |
| 11 | Parity checker (NinjaTrader export vs Python trades) | `journal/parity.py` |
| 12 | Telegram notifier | `alerts/telegram.py` |
| 13 | Journal: schema, SQLite store, NinjaTrader import, live-vs-backtest report | `journal/` |

### Tested
- **Python: 118 tests pass** (106 at the end of session 1) (`uv run pytest`). They include checks against known answers: a fair coin flip
  against a static drawdown passes at D/(D+T) = 40% in the simulator; the best of 100 noise strategies matches
  the expected-maximum-Sharpe formula; PBO is about 0.5 on noise and near 0 with a real edge; an edge injected
  into synthetic data is detected and its absence is not; every strategy is checked for look-ahead.
- **C#: 153 checks pass** (`live\ninjascript\build_and_test.ps1`), covering wrong direction, missing and
  corrupted stops, inverted targets, orphaned brackets, partial fills, out-of-order and duplicate executions,
  overfills, stale orders, and every kill-switch rule.
- **NinjaScript compile check passes** against the NinjaTrader 8.1.8.1 assemblies installed on this PC.
- **End-to-end run on synthetic data works** (`uv run python -m research.runner`, about 55 s): 18 strategy x
  market combinations x 5 firm profiles. Result: 0 of 90 rows meet the placeholder gates and 31 of 90 beat
  their matched zero-edge baseline, which is what a no-edge generator should produce.

### Mocked or on sample data
- Databento API: mock client in tests; no request has been sent.
- Market data: synthetic only. No real bar has been loaded.
- Telegram: mocked HTTP session; no message has been sent.
- NinjaTrader exports: a hand-written sample in the documented format.
- Firm fees, funded-stage rules, and all MFFU / FundedNext / Tradeify numbers: placeholders marked UNVERIFIED.

### Blocked (needs Connor; steps in `docs/CONNOR_TODO.md`)
- Real research: needs a Databento key.
- Trustworthy pass rates and EV: need verified firm rules and fees.
- Any claim that the live bot works: needs the 14-step sim checklist inside NinjaTrader. The strategy base has
  compiled but has never placed an order.
- Parity check and journal on real exports: need a Strategy Analyzer export and real data for the same dates.
- Alerts: need a Telegram bot token.
- All 21 entries in `docs/DECISIONS_NEEDED.md`.

### Not done / limits
See `docs/KNOWN_ISSUES.md` (27 items). The ones most likely to cost money: unverified firm rules, the untested
NinjaTrader runtime behaviour, and whether NinjaTrader's account values match the firm's drawdown calculation.

### Safety record for this session
No purchases, no sign-ups, no orders, no broker or firm connections, no credentials requested or stored
(`.env` does not exist; only `.env.example` with empty values). Nothing outside the project folder was
modified; NinjaTrader's DLLs were read for the compile check only.
