# PropKilla

**A research pipeline that tried to find an automated futures strategy able to pass a prop-firm evaluation, and
honestly reported that it could not.**

580 pre-registered strategy tests across four rounds. Zero passed. The locked holdout was never opened, no
evaluation was bought and no order was ever placed.

This repo is worth reading for the *method*, not for a strategy: it shows how to test trading ideas so that a
good-looking backtest cannot fool you.

> Research code only. Nothing here is financial advice or a trading recommendation.

## The result in one table

| Round | What was tried | Tests | Looked promising on screening data | Passed on validation data |
|---|---|---|---|---|
| 1 | 26 classic intraday setups: breakouts, VWAP, gaps, momentum, reversal, volume patterns | 171 | 2 | 0 |
| 2 | Cross-market, ranking, overnight sessions, regime switching, machine learning, a forecasting model, published intraday momentum | 201 | 3 | 0 |
| 3 | A book of low-frequency setups sharing one account | 138 | 1 | 0 |
| 4 | Overnight drift, calendar effects, daily trend, VIX and Treasury-yield signals, weekend gaps, two-leg index pairs | 70 | 1 | 0 |
| **Total** | | **580** | **7** | **0** |

With 580 tests, pure chance would make about 13 look promising. Only 7 did, and each one stopped working on data
it had not seen. The plain reading: one-minute price and volume bars of the five most traded micro futures hold no
edge that survives realistic costs, at least none these methods can find.

Full write-up: [`docs/FINAL_SUMMARY.md`](docs/FINAL_SUMMARY.md).

## The setup

- **Markets:** MES, MNQ, MYM, M2K and MCL micro futures, 5 years of 1-minute bars.
- **Target account:** a $50K end-of-day trailing-drawdown evaluation ($3,000 target, $2,000 drawdown, 50 micros),
  to be passed in under 40 trading days, then a funded stage with payout rules.
- **Costs:** $1.50 commission per contract round turn and 1 tick of slippage on every side.
- **Data split:** first 40% of days to screen ideas, next 40% to validate them, last 20% locked away.

## How the pipeline works

```mermaid
flowchart LR
    A[Idea bank<br/>pre-registered] --> B[Stage A<br/>beat a random baseline?]
    B --> C[Filters, exits, sizing<br/>chosen on screening data]
    C --> D[Validation data<br/>walk-forward, stress, look-ahead]
    D --> E[Prop-rules simulator<br/>Monte Carlo pass rate and EV]
    E --> F{All gates met?}
    F -- no --> G[Rejected and reported]
    F -- yes --> H[Locked holdout<br/>one look]
```

Nothing ever reached the last box.

## What keeps the results honest

**Overfitting controls**

- **Pre-registration.** Every idea, variant and trial budget was written down and committed *before* its results
  existed (`research/IDEA_BANK*.md`). Failed setups stayed closed: no re-tuning.
- **Matched random baseline.** A setup must beat the same entries taken in a random direction (or, for long-only
  rules, at random times) by 2 standard errors. Profit alone proves nothing in a market that drifts.
- **Lifetime trial ledger.** Every variant ever run counts (798 in total) and feeds the Deflated Sharpe ratio, so
  testing more ideas raises the bar instead of the odds.
- **Probability of Backtest Overfitting**, walk-forward validation and plateau rules (a setting must work next to
  its neighbours, not on a single lucky value).
- **A near-miss is never a winner.** Results that almost passed are reported as failures.

**Look-ahead guards**

- Signals fill at the *next* bar's open; stops are checked before targets inside a bar.
- Every setup has a causality test: its trades must not change when later data is removed.
- The holdout is dropped in code before any bar is loaded. Outside data dated D is only used after D.

**Prop-rule realism**

- The simulator fails an account on an intraday dip to the drawdown floor, applies the consistency rule, contract
  limits and payout rules, and models both the evaluation and funded stages.
- Every pass rate is compared with a **zero-edge baseline**: a strategy with no edge passes an evaluation often
  enough that one pass proves nothing.
- Stress tests: doubled slippage, higher commission, late entries, best days removed, related markets.

## What is in the repo

| Folder | What it holds |
|---|---|
| `research/` | Backtest engine, strategy menus for all four rounds, the staged funnel, book simulator, order-flow feature pipeline, run outputs |
| `validation/` | Walk-forward, Monte Carlo, Deflated Sharpe, PBO, sensitivity, trial ledger |
| `sim/`, `risk/` | Prop-rules simulator, zero-edge baselines, firm-rule maths |
| `data/` | Market-data loader with a hard spend guard, Parquet store, contract rolls, CME calendar, synthetic bars |
| `live/ninjascript/` | NinjaTrader 8 C# groundwork: order-state reconciler, kill switch, news blocker, with tests. Never connected to an account |
| `journal/`, `alerts/` | Trade-log schema, backtest-versus-live parity checker, Telegram notifier |
| `config/` | Every market, cost, gate and firm rule as YAML |
| `tests/` | 239 Python tests |
| `docs/` | Reports for each round, decisions, known issues |

## Run it

No market data is included (it is licensed). Everything runs end to end on built-in synthetic bars:

```
uv sync
uv run pytest
uv run python -m research.runner --config config/research.yaml
uv run python -m research.round4_run --config config/round4_synthetic.yaml
```

Synthetic bars have no edge by construction, so these runs test the plumbing, not a strategy. Real-data research
is locked by a config flag.

## Read more

| Document | Content |
|---|---|
| [`docs/FINAL_SUMMARY.md`](docs/FINAL_SUMMARY.md) | What was built, what was found, what was learned |
| [`docs/RESEARCH_REPORT_ROUND4_2026-12-07.md`](docs/RESEARCH_REPORT_ROUND4_2026-12-07.md) | The last round in full; earlier rounds sit beside it |
| [`research/IDEA_BANK.md`](research/IDEA_BANK.md) and `IDEA_BANK_ROUND2` to `ROUND4` | Every idea, registered before its results |
| [`docs/KNOWN_ISSUES.md`](docs/KNOWN_ISSUES.md) | Limitations and mistakes, kept on the record |

## Notes

- Built with Claude Code as the engineer; the project owner made the decisions. `CLAUDE.md` holds the working
  rules and the decisions log, and `docs/DECISIONS_NEEDED.md` lists every choice the assistant made on its own.
- No licence has been chosen yet, so the code is published for reading only.
