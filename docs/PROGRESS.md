# PROGRESS

If a session restarts: read this file, then `docs/RESEARCH_REPORT_2026-12-02.md`.

## Recap for the next session (written 2026-12-02, session 4: overnight run)

**HALTED by Connor on 2026-12-02: "no more research, halt now". The overnight run is cancelled. Do not buy data or
start the funnel until Connor asks. The items below are what a restart would need, not a to-do list.**

**Where things stand:** Connor ordered an overnight autonomous research run on TradeDay FastPass 50K End of Day.
Phases 1 and 2 are done. **Phase 3 (strategy research on real data) has not started**: the instruction left the
data budget, the years of history and the screening/validation split blank, and the real-data lock
(`real_data_research_confirmed`) is still false and only Connor sets it. No 1-minute data was bought. No strategy
has been tested on real data. 147 Python tests pass.

**Overnight checkpoints (resume from the first one not done):**
| Phase | Status | Where |
|---|---|---|
| Decisions logged | Done | `CLAUDE.md` decisions log |
| FastPass 50K profile from official pages; payout rules in the simulator | Done | `config/firms/tradeday_fastpass_50k_eod.yaml`, `sim/prop_sim.py` |
| 1. Feasibility screen (daily bars, $0.60) | Done: MES, M2K, MYM, MCL pass | `docs/FEASIBILITY.md` |
| 1b. Buy 1-minute data for the passers | **Blocked: needs Connor's budget and years** | estimates in the research report, section 7 |
| 2. Idea bank and 1,000-trial budget, pre-registered | Done | `research/IDEA_BANK.md` |
| 3. Funnel code (stages A to D, validation, stress, prop fit, stats) | Built; proven on synthetic data | `research/funnel.py`, `config/overnight.yaml` |
| 3. Funnel run on real data | **Blocked: needs data, the split and the lock** | `uv run python -m research.funnel --stage all` |
| Morning report | Written (reports the block); regenerate after the run | `docs/RESEARCH_REPORT_2026-12-02.md` |

**What a restart would need from Connor (he answered none of these; horizons: "revisit later"):**
1. Data budget in dollars for the 1-minute purchase. Claude's recommendation: $42.
2. Years of history. Claude's recommendation: 5 years of MES, MYM, M2K, MCL ($41.70; $61.28 of credits remain).
3. Screening/validation split. Claude's recommendation: 45% / 35%, with the 20% holdout.
4. Set `real_data_research_confirmed: true` in `config/research.yaml` himself.

Also for Connor to confirm: the simulator horizons (120 trading days for the evaluation and for the funded stage),
and whether MNQ stays out (it fails the feasibility size rule at 1 contract). Still open from session 3: rotate
the Tradovate API secret found in the old repo's history; fix line 1 of `.env`; compare the ledger with the
Databento portal (one hung request may have cost about $0.015 without being recorded).

**Steps for Claude only if Connor restarts the run:** log them in `CLAUDE.md`; put the split in `config/overnight.yaml`; buy
the data cheapest first through `data.databento_loader` (free estimate first, stop at the budget); check the roll
list on the multi-year data; run the funnel stage by stage, committing after each; cross-check any finalist with
LuxAlgo prop-firm-sim; regenerate the report.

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
