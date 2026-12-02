# PROGRESS

If a session restarts: read this file, then `docs/CONNOR_TODO.md`. All 13 build items are done; what remains
needs Connor (keys, firm rules, NinjaTrader sim testing, decisions).

## Recap for the next session (written 2026-12-01, session 3)

**Where things stand:** build complete; 118 Python tests and 153 C# checks. The Databento key works. One real
download has been made (M2K, November 2026, $0.12) and it exposed and fixed a roll bug. No research has run on
real data: the lock `real_data_research_confirmed` is still false and only Connor sets it.

**Done in session 3:** spend guard (`data/spend.py`, `config/data_spend.yaml`, `docs/DATA_SPEND.md`); cost table
for 1/3/5 years (in `DECISIONS_NEEDED.md` D22); TradeDay fees from the plan page; review of the old bot
(`docs/PRIOR_BOT_REVIEW.md`); previously failed approaches listed and blocked from the runner.

**Waiting on Connor (he left these blank in his last message):**
1. Gates: confirm as listed, or list changes.
2. Expected-value gate: hard gate or report-only (D23).
3. Flat-by times for the two readings. Evidence: the old bot's code cites a TradeDay liquidation at 16:50 ET
   (15:50 CT) and flattened itself at 16:30 ET (15:30 CT).
4. Project data-spend cap (`project_cap_usd`) and which history to buy (D22).
5. Whether to rotate the Tradovate API secret found in the old repo's git history.
6. Then he sets `real_data_research_confirmed: true` himself.

**Next steps for Claude after his decisions:** log them in `CLAUDE.md`; buy the approved data through the loader
(it asks for approval above $5 and never passes the ceiling); check the roll list on the multi-year data; then,
only after the lock is set, run the first real research.

**Session log**
| Session | Date | What happened |
|---|---|---|
| 1 | 2026-12-01 | Autonomous build of all 13 items; docs written; Connor asked for an end-of-session summary and a start-of-session recap every session. |
| 2 | 2026-12-01 | Connor: strategy first, TradeDay automation confirmed, firm questions deferred. Built strict/generous readings of four unknown TradeDay rules (config, simulator, report, flag). Fixed a simulator bug: an account that reached the target before the minimum trading days stopped one day short and timed out, which understated pass rates on any plan with a minimum-days rule. Added a real-data research lock and a 1/3/5-year Databento cost estimate. 114 Python tests pass. Full synthetic run: 92 s, 0 of 90 rows meet the gates under either reading. |
| 3 | 2026-12-01 | Committed session 2. Databento key verified; spend guard built; M2K one-month test download ($0.12) found and fixed a roll bug (tail of every download switched to the thin back month; thin serial months now skipped). Cost estimates for 1/3/5 years. Old bot NinjaKing reviewed: no evaluation passed, backtests had look-ahead and no costs, execution bridge failed repeatedly; one secret found in its git history (names only in the review). Connor's message left gates, EV gate, flat-by times and the spend cap blank, so those were not logged as decided. |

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
