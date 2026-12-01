# PROGRESS

If a session restarts: read this file, then `docs/CONNOR_TODO.md`. All 13 build items are done; what remains
needs Connor (keys, firm rules, NinjaTrader sim testing, decisions).

## Recap for the next session (written 2026-12-01, end of session 1)

**Where things stand:** all 13 build items are built, tested and committed (11 commits + this one). Everything
ran on synthetic data only. Nothing has touched real market data, a real account or a running NinjaTrader.

**What Connor has not done yet (as of the end of session 1):** none of `docs/CONNOR_TODO.md`. No `.env`, no
Databento key, no Telegram bot, no firm rules verified, NinjaTrader install script not run, none of the 21
decisions made.

**Start the next session by asking Connor which of these he has done**, then pick up at the first one that is
not:
1. Section 0 self-check (`uv run pytest`, C# build script, `research.runner --quick`).
2. Databento key in `.env`, one-symbol one-month test download (first real API call; loader is mock-tested only).
3. First research run on real data (`data.source: databento`), without `--unlock-holdout`.
4. Firm rules verified in `config/firms/*.yaml` from written support answers.
5. Telegram bot.
6. NinjaTrader install + 14-step sim checklist (the strategy base has never run inside NinjaTrader).

**Likely first problems on real data:** Databento parent-symbol downloads cost more than expected and hit the
$10 cap; NinjaTrader export headers differ from the assumed ones (`journal/nt_import.py` `ALIASES`); NinjaScript
runtime event ordering differs from what the reconciler assumes.

**Session log**
| Session | Date | What happened |
|---|---|---|
| 1 | 2026-12-01 | Autonomous build of all 13 items; docs written; Connor asked for an end-of-session summary and a start-of-session recap every session. |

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
- **Python: 106 tests pass** (`uv run pytest`). They include checks against known answers: a fair coin flip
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
