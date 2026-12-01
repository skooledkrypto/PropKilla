# PROGRESS

If a session restarts: read this file, then continue with the first item under "Next".

## Done
- 1. Project skeleton (folders, .gitignore, README, pyproject, uv venv on Python 3.12)
- 2. Reference repos cloned into reference/ (23 of 23), docs/REFERENCE_NOTES.md written
- 3. Config system (config/*.yaml, config/firms/*.yaml, config/loader.py)
- 4. Data layer (data/calendar.py, synthetic.py, store.py, rolls.py, databento_loader.py)
- 5. Backtest engine (research/backtest/)
- 6. Strategy library (research/strategies/): orb, vwap_reversion, trend_regime, random_entry
- 7. Validation suite (validation/)
- 8. Prop-rules simulator (risk/rules.py, sim/prop_sim.py, sim/zero_edge.py)
- 9. Research runner + report (research/runner.py, research/report.py); full synthetic run works

## In progress
- 10. Live execution (NinjaScript C#) in live/ninjascript/

## Next
11 parity checker, 12 alerts, 13 journal, then DECISIONS_NEEDED, KNOWN_ISSUES, CONNOR_TODO, final summary.
