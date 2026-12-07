# Order flow in the live bot: NinjaScript feasibility note (Round 3, Track B)

Written 2026-12-06. **Nothing here has been built or run inside NinjaTrader.** It is a feasibility note from
NinjaTrader's official help pages (URLs in `docs/REFERENCE_NOTES.md`, section "Round 3") and the pilot data.

**Why this matters:** TradeDay forbids trading from an external or slow data feed. Databento is for research only.
Live, every order-flow feature must be computed inside the strategy from NinjaTrader's own feed, in C#, with no
bridge to Python (the bridge is what broke the old bot).

## Short answer

Delta, cumulative delta, trade-count imbalance and large-trade detection are **feasible** with `OnMarketData`
alone. Top-of-book imbalance and microprice are **feasible live but cannot be backfilled or backtested inside
NinjaTrader**, and they are the weakest ideas anyway. The main risk is not the code: it is whether NinjaTrader's
numbers match the research numbers closely enough. That needs a parity check on the same day of data before any
order-flow strategy goes near an account.

## How each feature would be computed

All accumulation happens in `OnMarketData(MarketDataEventArgs e)`; the decision happens in `OnBarUpdate` with
`Calculate.OnBarClose` on a 1-minute series. (`Calculate` only governs `OnBarUpdate`; `OnMarketData` still gets
every tick.)

| Feature | NinjaScript | Feasible? | Notes |
|---|---|---|---|
| Buy / sell volume, delta | On `e.MarketDataType == MarketDataType.Last`: if `e.Price >= e.Ask` add `e.Volume` to buys; if `e.Price <= e.Bid` add to sells; otherwise "none" | Yes | NinjaTrader gives no exchange aggressor flag; the side is inferred from the quote at the time of the trade. In the pilot this rule matched Databento's exchange side on 99.995% of M2K trades, using the quote just before each trade |
| Cumulative delta (session, regular session) | A running sum, reset when the bar's session date changes and at 08:30 CT | Yes | Reset logic must match research exactly (17:00 CT session open; regular-session open per instrument) |
| Trade-count imbalance | Count Last events by inferred side | Partly | NinjaTrader may deliver one event per fill or an aggregated one depending on the data provider. Research counts every exchange print. Counts can differ; volumes should not |
| Large-trade detection | Research merges prints with the same exchange timestamp and side into one aggressor order. Live: merge consecutive Last events with the same `e.Time` and side | Partly | `e.Time` resolution and whether the feed splits fills are provider-specific (Rithmic and Tradovate connections differ). The threshold (99th percentile of the previous 5 sessions) must be rebuilt from NinjaTrader's own history, not copied from Databento |
| Top-of-book imbalance, microprice | `GetCurrentBidVolume()` / `GetCurrentAskVolume()` with `GetCurrentBid()` / `GetCurrentAsk()`, sampled on each Last event; or `OnMarketDepth` position 0 | Live only | These calls return real values in real time only. On historical bars they return the bar's close. Research samples the quote just BEFORE each trade; NinjaTrader's value at the Last event may already include the trade's effect |
| Spread at trade times | `e.Ask - e.Bid` on Last events | Yes | |

## What does not work, or needs care

- **History and warm-up.** `OnMarketData` is not called on historical data unless Tick Replay is enabled. Tick
  Replay replays Last events with the best bid and ask price at that moment, but **not sizes**. So after a restart
  the strategy can rebuild delta and cumulative delta for the current session (if the provider serves historical
  ticks with bid/ask stamps), but not book imbalance. NinjaTrader's help also says Tick Replay "isn't designed for
  NinjaScript strategy backtests". Consequence: an order-flow strategy cannot be validated in NinjaTrader's
  Strategy Analyzer the way a bar strategy can; the parity check has to be done on live or Market Replay data.
- **Mid-session start.** If the strategy starts after the open without Tick Replay, cumulative delta is wrong for
  the rest of the day. The strategy must either rebuild from Tick Replay or refuse to trade cumulative-delta setups
  until the next session. The reconciler should treat "order-flow state not warm" as a no-trade condition.
- **Order of events.** NinjaTrader does not guarantee the order between `OnMarketData` and `OnMarketDepth`, and on
  Rithmic execution and position events already arrive on separate feeds. Book features must not assume ordering.
- **Bar boundary.** Research assigns a print to the bar in which it was *known* (receive time). Live, the 1-minute
  bar closes when NinjaTrader sees the first tick of the next minute (or on a timer). A print in the last
  milliseconds of a minute can land on either side. The research feature set should be tested with the last second
  of each bar removed before any setup depends on it.
- **Order Flow+ (Volumetric bars).** NinjaTrader's own add-on exposes bar delta, cumulative delta and bid/ask
  volume per price. It is included with a funded NinjaTrader Brokerage account, otherwise a paid subscription.
  Whether a TradeDay login includes it is **not verified**. The plan above does not depend on it. Using it would
  not break TradeDay's "own automated systems" rule (it is a platform data feature, not a bot), but that reading is
  mine and unconfirmed.
- **Feed differences.** TradeDay accounts connect through Tradovate or Rithmic. The two feeds differ in how they
  bundle trades. A parity check is needed per connection.
- **Leader contract.** Reading RTY/YM/CL ticks while trading the micro needs `AddDataSeries` for the second
  instrument and a data subscription that covers it. Not verified for TradeDay.

## Parity check required before any live use (not done)

1. Record one full session in NinjaTrader on the sim connection: every Last event with `e.Time`, `e.Price`,
   `e.Volume`, `e.Bid`, `e.Ask`, written to the strategy's own log (C# only, no bridge).
2. Buy the same day of `tbbo` from Databento (cents for one day of M2K, MYM or MCL).
3. Compare per minute: volume, buy volume, sell volume, delta, large-trade counts.
4. Pass condition (proposal, Connor to set): per-minute delta within a few contracts on 99% of minutes and the
   session's cumulative delta within 1%.
5. Repeat on the other connection type if both may be used.

## Cost of the build (if an order-flow strategy ever passes research)

An accumulator class (about 150 lines of C#), offline checks in the existing `live/ninjascript` test harness fed
from a recorded tick log, the parity tool, and warm-up handling in the strategy base. No two-language bridge is
needed at any point.
