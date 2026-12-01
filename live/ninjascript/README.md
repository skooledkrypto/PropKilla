# PropKilla NinjaScript (NinjaTrader 8)

One language, one process: the live bot is C# inside NinjaTrader. No Python bridge, no files passed between
programs (the pattern that broke the previous bot).

| File | What it is |
|---|---|
| `Core/OrderStateReconciler.cs` | Compares actual position and orders with the expected state. Pure logic. |
| `Core/PropRulesKillSwitch.cs` | Firm rules with buffers: drawdown, daily loss, profit cap, trades/day, contracts, cutoff, flatten time. Pure logic. |
| `Core/NewsWindowBlocker.cs` | Blocks entries (optionally flattens) around events in a CSV. Pure logic. |
| `Core/PkLogging.cs` | File log, heartbeat file, Telegram alerts. |
| `Strategies/PropKillaStrategyBase.cs` | Unmanaged-mode base class that wires all of the above into NinjaTrader events. |
| `Strategies/PropKillaOrb.cs` | ORB port for the parity checker. Test subject, not a recommendation. |
| `Strategies/PropKillaPlumbingTest.cs` | Sim-only strategy that exercises the base class. |
| `Tests/PkTests.cs` | Console test harness for the core (150 checks). |

## What has and has not been verified
- **Verified by running:** the core logic (`build_and_test.ps1`, 150 checks).
- **Verified by compiling only:** the three `Strategies/*.cs` files compile against the installed NinjaTrader
  8.1 assemblies (`build_and_test.ps1 -CheckNinjaScript`).
- **NOT verified:** behaviour inside a running NinjaTrader. Nothing here has placed an order, in sim or live.
  The checklist below is how that gets verified. Until it is done, treat the base class as untested.

## Build and test without NinjaTrader
```
powershell -ExecutionPolicy Bypass -File live\ninjascript\build_and_test.ps1
powershell -ExecutionPolicy Bypass -File live\ninjascript\build_and_test.ps1 -CheckNinjaScript
```

## Install into NinjaTrader
1. Close the NinjaScript Editor if it is open.
2. `powershell -ExecutionPolicy Bypass -File live\ninjascript\install_to_ninjatrader.ps1`
   (copies `Core/*.cs` to `Documents\NinjaTrader 8\bin\Custom\AddOns\PropKilla\` and the strategies to `...\Custom\Strategies\`).
3. NinjaTrader > New > NinjaScript Editor > press **F5**. The status bar must show no errors.
4. The strategies appear as `PropKillaOrb` and `PropKillaPlumbingTest`.

## Sim test checklist (do all of it on Sim101 or Playback before any evaluation)
Use `PropKillaPlumbingTest` on a 1-minute MNQ chart, account **Sim101**.
1. **Starts cleanly.** Output window shows "started in real time". A log file appears in
   `Documents\NinjaTrader 8\PropKilla\logs\`, a heartbeat file in `...\PropKilla\heartbeat\`.
2. **Bracket.** After an entry fills, exactly one stop and one target are working, both for the position size,
   with the same OCO id. When one fills, the other is cancelled.
3. **Kill switch, drawdown buffer.** Set Max drawdown 100 and Drawdown buffer 50. After about $50 of loss the
   strategy must flatten, print an INCIDENT and stop entering. Restart the strategy: it must still be halted.
   Tick "Reset halt on start" to clear it.
4. **Kill switch, flatten time.** Set Flatten time a few minutes ahead (Central time). The position must close
   at that minute and no entry may follow.
5. **Kill switch, trades per day and contract limit.** Set Max trades per day 2: the third entry is refused.
6. **Reconciler, missing stop.** While in a position, cancel the stop by hand in the Orders tab. Within about
   2 seconds: INCIDENT (MissingStop), position flattened, strategy halted, Telegram message.
7. **Reconciler, corrupted stop.** Drag the stop to the wrong side of the market, or change its quantity by
   hand: INCIDENT.
8. **Reconciler, foreign order.** Place a manual limit order on the same instrument and account: INCIDENT
   (UnexpectedOrder) after the grace period. (Switch "Check account position" off only if another strategy
   must share the account and instrument.)
9. **Reconciler, manual position.** Buy 1 contract by hand while the strategy is flat: INCIDENT (AccountMismatch).
10. **Connection loss.** Disconnect the data feed while in a position: after "Market data stale after" seconds
    the strategy raises an INCIDENT. Reconnect and confirm the account is flat.
11. **News window.** Put an event a few minutes ahead in `Documents\NinjaTrader 8\PropKilla\news_events.csv`
    (UTC time): entries are refused inside the window.
12. **Playback with partial fills.** In Playback, use a larger quantity on a thin contract so the entry fills
    in pieces: the stop must grow with each fill and never exceed the position.
13. **Rithmic or Tradovate sim connection** (whichever the chosen firm uses): repeat steps 2 and 6. Execution
    and position events can arrive out of order there; a clean run must show no PositionMismatch incident.
14. **Zero incidents.** Let it run a full session. The log must contain no `Incident` lines you did not cause.

Record the result of each step in `docs/CONNOR_TODO.md`. Any failure goes to `docs/KNOWN_ISSUES.md` first.

## Telegram alerts from NinjaTrader
The token is read from Windows environment variables, never from a file in this repo:
`PROPKILLA_TELEGRAM_BOT_TOKEN` and `PROPKILLA_TELEGRAM_CHAT_ID` (user-level variables; restart NinjaTrader
after setting them). Steps are in `docs/CONNOR_TODO.md`.

## Design notes
- **Exit workflow:** cancel entry and bracket orders first, wait for confirmation, then close at market, then
  confirm the strategy position, the fill ledger and the account are all flat. If that takes longer than
  "Exit timeout", `Account.Flatten` is called and an alert is sent.
- **Position truth:** rebuilt from executions (de-duplicated by execution id), cross-checked against the
  strategy position and the account position, with a grace period for out-of-order events.
- **Equity for the kill switch:** in real time, account cash value plus account unrealized P&L. Check on the
  firm's connection that these numbers match the firm's dashboard (see `docs/KNOWN_ISSUES.md`).
- **State file:** peak, floor, day counters and the halted flag are saved under
  `Documents\NinjaTrader 8\PropKilla\state\` so a restart cannot forget a trailing floor.
