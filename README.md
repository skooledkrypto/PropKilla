# PropKilla

Fully automated futures bot for prop-firm evaluations and funded accounts.
Read `CLAUDE.md` first: it holds the goal, the open decisions and the safety rules.

**Nothing here is a trading recommendation.** The baseline strategies are test subjects for the
pipeline. Every market, strategy, firm, cost and threshold is a config value awaiting Connor's decision
(`docs/DECISIONS_NEEDED.md`).

## Layout
| Folder | What it holds |
|---|---|
| `config/` | YAML config (firm profiles, instruments, costs, strategies, research run) + loader |
| `data/` | Databento loader, Parquet store, roll handling, CME calendar, synthetic generator (`data/store/` is gitignored) |
| `research/` | Backtest engine, strategy library, research runner, report writer |
| `validation/` | Walk-forward, holdout, Monte Carlo, Deflated Sharpe, PBO, sensitivity, variant ledger |
| `sim/` | Prop-rules simulator and zero-edge baselines |
| `risk/` | Firm-rule maths shared by the simulator (mirrored in C# for live) |
| `live/ninjascript/` | NinjaTrader 8 C#: strategy base, reconciler, kill switch, news blocker, tests |
| `journal/` | Trade-log schema, NinjaTrader import, parity checker, live-vs-backtest report |
| `alerts/` | Telegram notifier |
| `docs/` | PROGRESS, DECISIONS_NEEDED, CONNOR_TODO, KNOWN_ISSUES, REFERENCE_NOTES |
| `reference/` | Shallow clones of third-party repos, read only, gitignored |

## Quick start
```
uv sync
uv run pytest
uv run python -m research.runner --config config/research.yaml   # end to end on synthetic data
```
The report lands in `reports/`. On synthetic data it is a plumbing test only: the generator has no edge
by construction, so any "edge" it shows is noise.

## Where to look next
- `docs/CONNOR_TODO.md`: what Connor needs to do, in order.
- `docs/PROGRESS.md`: what is built, tested, mocked and blocked.
