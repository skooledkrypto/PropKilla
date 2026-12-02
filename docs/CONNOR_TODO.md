# CONNOR TODO

Ordered by what unblocks the most. Run commands from `C:\Users\conno\PropKilla` in PowerShell.
Claude made no purchases, created no accounts, stored no credentials and connected to no broker or firm.

## 0. Five-minute check that everything works (no accounts needed)
```
uv sync
uv run pytest
powershell -ExecutionPolicy Bypass -File live\ninjascript\build_and_test.ps1 -CheckNinjaScript
uv run python -m research.runner --quick
```
Expected: 106 Python tests pass, 153 C# checks pass, "NinjaScript compile check passed", and a report at
`reports\latest\report.html`. That report is on synthetic data: it proves the plumbing, nothing else.

## 1. Databento account and API key (unblocks all real research)
Why: every decision about markets and strategies needs real CME data. New accounts get $125 of free credit.
1. Sign up at https://databento.com/signup (Connor's account, Connor's email).
2. Create a key at https://databento.com/portal/keys
3. Copy `.env.example` to `.env` and paste the key after `DATABENTO_API_KEY=` (`.env` is gitignored).
4. Test it without printing it:
   ```
   uv run python -m data.databento_loader --check-key
   ```
   Expected: `DATABENTO_API_KEY: OK`.
5. Get a cost estimate (free, downloads nothing). Claude runs this once the key is in `.env`:
   ```
   uv run python -m data.databento_loader --symbols MNQ MES MYM M2K MGC MCL --end 2026-12-01 --estimate-years 1 3 5
   ```
6. Download. Limits are in `config/data_spend.yaml` (set `project_cap_usd` there). Anything estimated above
   $5 is refused unless you approve it for that run, and nothing can pass the ceiling. The running total is in
   `docs/DATA_SPEND.md`:
   ```
   uv run python -m data.databento_loader --symbols MNQ --start 2024-01-01 --end 2026-12-01 --download
   uv run python -m data.databento_loader --symbols MNQ MES MYM M2K MGC MCL --start 2024-01-01 --end 2026-12-01 --download --allow-cost-over 60
   ```
   Start with one symbol and one month to confirm the loader works against the real API (it has only run
   against a mock so far: `KNOWN_ISSUES.md` item 2). Decide the date range and spend first (decision D11).

## 2. First real research run
0. The runner refuses real data until you have confirmed the search budget, gates and costs. When you have,
   set `real_data_research_confirmed: true` in `config/research.yaml` yourself.
1. In `config/research.yaml` set `data.source: databento`.
2. Run:
   ```
   uv run python -m research.runner
   ```
3. Open `reports\latest\report.html`. Read the warnings box first, then compare each row's pass rate with the
   two zero-edge columns. Do NOT run with `--unlock-holdout` until every choice is final: each use is logged
   and weakens the holdout.

## 3. Verify firm rules (DEFERRED until a strategy passes the research gates: Connor, 2026-12-01)
Not needed now. TradeDay automation is already confirmed. The four rules that change simulation results
(contract limit unit, drawdown lock, intraday dip on the EOD plan, flat-by time) are simulated under both
readings instead of waiting on support (`DECISIONS_NEEDED.md` D8). The rest of this section is for later.

Edit the YAML files in `config/firms/`. Replace each value marked `UNVERIFIED` from the firm's official rules
page, and set `verified: true` and `checked: "<date>"` only when every value in the file is confirmed.
Ask support in writing and keep the replies:
- TradeDay: is the 25K limit 2 minis or 2 micros? Does the trailing drawdown lock at the starting balance?
  On the EOD plan, does an intraday dip below the floor fail the account? Is there a daily loss limit?
  Evaluation fee and billing period, reset fee, activation fee? Funded rules: drawdown, payout buffer, minimum
  days, split, payout frequency and caps? Required flat-by time? Any news-trading rule?
- MFFU, FundedNext Futures, Tradeify: the same list. Their files are templates with made-up numbers.
- Also write down why the earlier MFFU and TradeDay accounts ended (`CLAUDE.md` asks for this).

## 4. Telegram bot (alerts)
Why: fills, kill-switch triggers and reconciler incidents reach your phone.
1. In Telegram, open **@BotFather** (https://t.me/BotFather), send `/newbot`, follow the prompts, copy the token.
2. Put it in `.env` after `TELEGRAM_BOT_TOKEN=`.
3. Open your new bot in Telegram, press **Start**, send it any message. Then:
   ```
   uv run python -m alerts.telegram --find-chat-id
   ```
   Put the printed chat id in `.env` after `TELEGRAM_CHAT_ID=`.
4. Test (the token is never printed):
   ```
   uv run python -m alerts.telegram --test
   ```
5. For alerts from inside NinjaTrader, set two Windows user environment variables yourself (type the values in
   your own terminal; do not paste them into a chat), then restart NinjaTrader:
   ```
   setx PROPKILLA_TELEGRAM_BOT_TOKEN "<token>"
   setx PROPKILLA_TELEGRAM_CHAT_ID "<chat id>"
   ```

## 5. NinjaTrader 8: import, compile, sim-test
NinjaTrader 8.1.8.1 is already installed on this PC. Claude did not touch its folders.
1. Close the NinjaScript Editor, then copy the files in:
   ```
   powershell -ExecutionPolicy Bypass -File live\ninjascript\install_to_ninjatrader.ps1
   ```
2. NinjaTrader > New > NinjaScript Editor > press **F5**. No errors expected (the same files compile against
   these assemblies outside NinjaTrader).
3. Work through the 14-step sim checklist in `live\ninjascript\README.md` on **Sim101** with
   `PropKillaPlumbingTest`. Tick each step here:
   - [ ] 1 starts cleanly, log and heartbeat files appear
   - [ ] 2 bracket: one stop, one target, OCO
   - [ ] 3 drawdown buffer flattens and halts; halt survives restart
   - [ ] 4 flatten time
   - [ ] 5 max trades per day / contract limit
   - [ ] 6 missing stop → incident
   - [ ] 7 corrupted stop → incident
   - [ ] 8 foreign order → incident
   - [ ] 9 manual position → incident
   - [ ] 10 data feed loss → incident
   - [ ] 11 news window blocks entries
   - [ ] 12 partial fills in Playback
   - [ ] 13 repeat 2 and 6 on the firm's connection type (Rithmic or Tradovate sim)
   - [ ] 14 full session, zero unexplained incidents
4. Maintain `Documents\NinjaTrader 8\PropKilla\news_events.csv` (the installed copy holds example rows only).
5. Set every strategy property from the chosen firm's verified rules before enabling anything. The defaults are
   placeholders.

## 6. Parity check (C# port vs Python research)
After real data exists for the same dates:
1. In NinjaTrader's Strategy Analyzer run `PropKillaOrb` on MNQ, 1-minute bars, "Trade on historical data" ticked,
   "Equity source" = StrategyPerformance, same ORB parameters as `config/strategies.yaml`, slippage and
   commission matching `config/costs.yaml`.
2. Trades tab > right-click > Export > CSV.
3. ```
   uv run python -m journal.parity --nt <export.csv> --strategy orb --market MNQ --start 2025-01-01 --end 2025-03-01
   ```
   Read `reports\parity.md`. If the importer rejects the file it lists the headers it found: tell Claude, or add
   them to `ALIASES` in `journal\nt_import.py`.

## 7. Journal (once the bot trades on sim)
```
uv run python -m journal.nt_import <export.csv> --source nt_sim --tz America/Chicago
uv run python -m journal.compare --live-source nt_sim --strategy orb --market MNQ --start <date> --end <date>
```
`reports\live_vs_backtest.md` shows missed and extra trades and real slippage in ticks.

## 8. Decisions (full detail in `DECISIONS_NEEDED.md`)
| # | Decision | Placeholder now |
|---|---|---|
| D1 | Markets | all six micros as candidates |
| D2 | Strategy type | three untuned test subjects |
| D3 | Bar size, session, entry window | 1-minute, RTH, flatten 15:00 CT |
| D4 | How wide to search parameters | 9 variants per strategy |
| D5 | Contracts per trade | 1 |
| D6 | Prop firm | none chosen |
| D7 | Plan, size, drawdown type | TradeDay 25K intraday and EOD both simulated |
| D8 | Unverified firm values | four rules simulated both ways; the rest deferred |
| D9 | Commission and slippage | $1.50 round turn, 1 tick per side |
| D10 | Pass/fail thresholds | 200 OOS trades, 60% pass, +20 pts over zero-edge, DSR 0.95, PBO 0.50 |
| D11 | Budget cap | not set |
| D12 | Holdout and walk-forward windows | 20% holdout, 60/20 days |
| D13 | Simulator horizon and size | 1,000 sims, 60 days |
| D14 | Kill-switch limits | cap off in research, placeholders in NinjaTrader |
| D15 | Live platform and connection | NinjaTrader 8 built; connection open |
| D16 | Reconciler timings | 2 s grace, 10 s in-flight, 5 s exit |
| D17 | News handling | block entries only, calendar by hand |
| D18 | Risk Guardian as second layer | not used |
| D19 | Research tooling | own backtester |
| D20 | Roll rule and adjustment | volume roll, difference adjust |
| D21 | Sim gate before buying an evaluation | proposed, length not set |

## 9. Known issues to keep in mind (full list in `KNOWN_ISSUES.md`)
1. The NinjaScript base has compiled but never run in NinjaTrader. Section 5 fixes that.
2. The Databento loader has only run against a mock. Section 1 step 6 fixes that.
3. NinjaTrader export headers are assumed. Section 6 tests them.
4. Firm fees and funded rules are guesses, so EV and cost-per-pass are not yet meaningful. Section 3 fixes that.
5. Check that the account values NinjaTrader reports match the firm's dashboard before relying on the kill switch.
6. Mid-evaluation start: enter the firm's current floor in "Current floor from firm dashboard".
7. Research model limits: conservative fills, per-trade excursion summaries, independent-day resampling,
   generic funded stage, rule-based holiday calendar.
8. The live bot does not track minimum trading days or the consistency rule itself (only the daily profit cap).

## 10. Not for Claude
Buying an evaluation, enabling a strategy on any account, and every item in section 8 are Connor's calls.
