// PropKilla - NinjaTrader 8 strategy base class (UNMANAGED order mode).
//
// A concrete strategy derives from this class, implements OnStrategyBar() and calls TryEnter(...).
// Everything else is handled here:
//   * bracket orders (stop + target) submitted on the first fill and resized on partial fills
//   * order-state reconciler after every order / execution / position event and on a 1-second timer
//   * prop-rules kill switch (drawdown with buffer, daily loss, profit cap, trades/day, contract limit,
//     entry cutoff, flatten time)
//   * news-window blocker, heartbeat, file log, Telegram alerts
// On any reconciler incident: cancel everything, flatten, disable, alert. The disabled state is saved to
// disk and survives a restart until ResetHaltOnStart is ticked by a human.
//
// SAFETY: this class never enables itself. Connor enables strategies in NinjaTrader himself.
// Every default below is a PLACEHOLDER - Connor decides. Set them per firm before use.
//
// Install: see live/ninjascript/README.md.
#region Using declarations
using System;
using System.Collections.Generic;
using System.ComponentModel;
using System.ComponentModel.DataAnnotations;
using System.Globalization;
using System.IO;
using NinjaTrader.Cbi;
using NinjaTrader.Data;
using NinjaTrader.NinjaScript;
using PropKilla.Core;
#endregion

namespace NinjaTrader.NinjaScript.Strategies
{
    public enum PkEquitySource
    {
        AccountCashValue,        // live / sim: account cash value + account unrealized P&L
        StrategyPerformance      // backtests: start balance + this strategy's closed profit + its open P&L
    }

    public abstract class PropKillaStrategyBase : Strategy
    {
        public const string EntryName = "PK_ENTRY", StopName = "PK_STOP", TargetName = "PK_TARGET", FlattenName = "PK_FLATTEN";

        private PropRulesKillSwitch kill;
        private OrderStateReconciler recon;
        private FillLedger ledger;
        private NewsWindowBlocker news;
        private Heartbeat heartbeat;
        private IPkLog log;
        private IAlertSink alerts;
        private System.Timers.Timer timer;
        private TimeZoneInfo exchangeTz;

        private Order entryOrder, stopOrder, targetOrder, flattenOrder;
        private readonly Dictionary<string, DateTime> touchedUtc = new Dictionary<string, DateTime>();
        private readonly List<OrderSnapshot> rejectedSnapshots = new List<OrderSnapshot>();

        private int intendedSigned;                 // +qty / -qty of the trade being built or held
        private double planStopPrice, planTargetPrice, planStopTicks, planTargetTicks;
        private bool planUsesTicks;
        private int ocoCounter;
        private string currentOco = "";

        private bool halted;                        // disabled until a human resets
        private string haltReason = "";
        private bool entriesBlocked;
        private string blockReason = "";
        private bool exitWorkflow;                  // cancel brackets -> market close -> confirm flat
        private bool exitIsEmergency;
        private DateTime exitStartedUtc;
        private bool accountFlattenSent;
        private double lastPrice;
        private string lastSavedState = "";
        private DateTime lastSaveUtc, lastNewsCheckUtc, newsFileStamp;
        private string lastDecisionLogged = "";
        private bool dataStaleAlerted;
        private int incidentCount;

        // ------------------------------------------------------------------ for derived strategies
        /// <summary>Called once per primary bar when entries may be considered. Call TryEnter from here.</summary>
        protected abstract void OnStrategyBar();

        /// <summary>Net position according to executions (+long / -short).</summary>
        protected int NetPosition { get { return ledger == null ? 0 : ledger.NetPosition; } }

        /// <summary>True when flat, no order is working and no exit is in progress.</summary>
        protected bool IsIdle
        {
            get { return NetPosition == 0 && Position.MarketPosition == MarketPosition.Flat && !IsLive(entryOrder) && !IsLive(stopOrder) && !IsLive(targetOrder) && !IsLive(flattenOrder) && !exitWorkflow; }
        }

        protected bool IsHalted { get { return halted; } }

        /// <summary>Exchange (Central) time of the current bar or of "now" in real time.</summary>
        protected DateTime ExchangeNow { get { return ToExchange(State == State.Realtime ? NinjaTrader.Core.Globals.Now : Time[0]); } }

        /// <summary>Market entry with a bracket at absolute prices. targetPrice 0 = no target. Returns false (with a log line) if blocked.</summary>
        protected bool TryEnter(int direction, int quantity, double stopPrice, double targetPrice)
        {
            return TryEnterCore(direction, quantity, stopPrice, targetPrice, 0, 0, false);
        }

        /// <summary>Market entry with a bracket measured in ticks from the average fill price. targetTicks 0 = no target.</summary>
        protected bool TryEnterTicks(int direction, int quantity, double stopTicks, double targetTicks)
        {
            return TryEnterCore(direction, quantity, 0, 0, stopTicks, targetTicks, true);
        }

        /// <summary>Strategy-requested exit of the open position (cancel bracket, close at market).</summary>
        protected void RequestExit(string reason)
        {
            if (NetPosition != 0 || IsLive(entryOrder)) BeginExit(reason, false);
        }

        // ------------------------------------------------------------------ lifecycle
        protected override void OnStateChange()
        {
            if (State == State.SetDefaults)
            {
                Description = "PropKilla base strategy (unmanaged). Not a strategy by itself.";
                Calculate = Calculate.OnBarClose;
                IsUnmanaged = true;
                IsExitOnSessionCloseStrategy = false;      // our own FlattenTime handles this; NT's would create orders we do not track
                EntriesPerDirection = 1;
                BarsRequiredToTrade = 20;
                StartBehavior = StartBehavior.WaitUntilFlat;
                RealtimeErrorHandling = RealtimeErrorHandling.IgnoreAllErrors;   // rejections are handled here, not by NT terminating us
                IsInstantiatedOnEachOptimizationIteration = true;
                TraceOrders = false;

                // ---- PLACEHOLDER defaults - Connor decides (these mirror the TradeDay 25K plan page; re-verify)
                AccountStartBalance = 25000; MaxDrawdown = 1000; DrawdownMode = DrawdownType.IntradayTrailing;
                LockFloorAtStartBalance = false; LockOffset = 0; ProfitTarget = 1500; StopWhenTargetReached = true;
                FirmDailyLossLimit = 0; DrawdownBuffer = 200; DailyLossBuffer = 0; DailyLossStop = 0;
                DailyProfitCap = 375; FlattenAtProfitCap = false; MaxTradesPerDay = 5; MaxContracts = 2;
                NoNewEntriesAfter = "15:00"; FlattenTime = "15:50";
                GraceMs = 2000; InFlightTimeoutMs = 10000; ExitTimeoutSeconds = 5; MaxStopDistanceTicks = 400;
                RequireTarget = false; CheckAccountPosition = true; EquitySource = PkEquitySource.AccountCashValue;
                NewsCalendarPath = ""; NewsFailClosed = false; NewsFlatten = false;
                DataStaleSeconds = 30; SlippageTicksForRisk = 2; CommissionPerContractRoundTurn = 1.5;
                TradeHistorical = false; ResetHaltOnStart = false; EnableTelegram = true; KnownFloorOverride = 0;
            }
            else if (State == State.DataLoaded)
            {
                BuildCore();
            }
            else if (State == State.Realtime)
            {
                // historical order objects must be swapped for their real-time counterparts
                if (entryOrder != null) entryOrder = GetRealtimeOrder(entryOrder);
                if (stopOrder != null) stopOrder = GetRealtimeOrder(stopOrder);
                if (targetOrder != null) targetOrder = GetRealtimeOrder(targetOrder);
                if (flattenOrder != null) flattenOrder = GetRealtimeOrder(flattenOrder);
                LoadState();
                if (KnownFloorOverride > 0 && kill.SeedFloor(KnownFloorOverride))
                    Info(string.Format(CultureInfo.InvariantCulture, "drawdown floor seeded from KnownFloorOverride: {0:F2}", kill.Floor));
                if (EnableTelegram)
                {
                    TelegramAlertSink tg = new TelegramAlertSink(Name + " " + Instrument.MasterInstrument.Name + " " + Account.Name);
                    alerts = tg;
                    if (!tg.IsConfigured) Info("Telegram is not configured (" + TelegramAlertSink.TokenVar + " / " + TelegramAlertSink.ChatVar + " not set). Alerts go to the log only.");
                }
                timer = new System.Timers.Timer(1000);
                timer.Elapsed += OnTimerElapsed;
                timer.AutoReset = true;
                timer.Start();
                Alert(PkLevel.Info, "started in real time on " + Account.Name + (halted ? " - HALTED: " + haltReason : ""));
            }
            else if (State == State.Terminated)
            {
                if (timer != null) { timer.Stop(); timer.Elapsed -= OnTimerElapsed; timer.Dispose(); timer = null; }
                if (kill != null && log != null) { SaveState(true); Info("terminated"); }
            }
        }

        private void BuildCore()
        {
            exchangeTz = FindCentralTimeZone();
            PropRulesConfig c = new PropRulesConfig
            {
                StartBalance = AccountStartBalance, MaxDrawdown = MaxDrawdown, DrawdownType = DrawdownMode,
                LockAtStartBalance = LockFloorAtStartBalance, LockOffset = LockOffset, ProfitTarget = ProfitTarget,
                StopWhenTargetReached = StopWhenTargetReached, FirmDailyLossLimit = FirmDailyLossLimit,
                DrawdownBuffer = DrawdownBuffer, DailyLossBuffer = DailyLossBuffer, DailyLossStop = DailyLossStop,
                DailyProfitCap = DailyProfitCap, FlattenAtProfitCap = FlattenAtProfitCap, MaxTradesPerDay = MaxTradesPerDay,
                MaxContracts = MaxContracts, NoNewEntriesAfter = ParseClock(NoNewEntriesAfter, "NoNewEntriesAfter"),
                FlattenTime = ParseClock(FlattenTime, "FlattenTime")
            };
            kill = new PropRulesKillSwitch(c);        // throws on an invalid configuration: the strategy will not start
            recon = new OrderStateReconciler(new ReconcilerConfig
            {
                GraceMs = GraceMs, InFlightTimeoutMs = InFlightTimeoutMs, MaxContracts = MaxContracts, TickSize = TickSize,
                MaxStopDistanceTicks = MaxStopDistanceTicks, RequireTarget = RequireTarget, CheckAccountPosition = CheckAccountPosition
            });
            ledger = new FillLedger();
            string dir = Path.Combine(NinjaTrader.Core.Globals.UserDataDir, "PropKilla");
            log = new FileLog(Path.Combine(dir, "logs"), SafeName());
            alerts = new NullAlertSink();
            heartbeat = new Heartbeat(Path.Combine(dir, "heartbeat", SafeName() + ".txt")) { DataStaleSeconds = DataStaleSeconds };
            news = new NewsWindowBlocker { FailClosedWhenStale = NewsFailClosed, FlattenInsideWindow = NewsFlatten };
            ReloadNews(true);
        }

        // ------------------------------------------------------------------ NinjaTrader events
        protected override void OnBarUpdate()
        {
            if (BarsInProgress != 0 || kill == null) return;
            if (State == State.Historical && !TradeHistorical) return;
            if (CurrentBar < BarsRequiredToTrade) return;
            lastPrice = Close[0];
            EvaluateRisk();
            Reconcile();
            if (halted || exitWorkflow || entriesBlocked) return;
            OnStrategyBar();
        }

        protected override void OnMarketData(MarketDataEventArgs e)
        {
            if (kill == null || State != State.Realtime || e.MarketDataType != MarketDataType.Last) return;
            lastPrice = e.Price;
            heartbeat.OnMarketData(DateTime.UtcNow);
            dataStaleAlerted = false;
            if (NetPosition != 0 || Position.MarketPosition != MarketPosition.Flat) EvaluateRisk();   // intraday trailing needs every tick
        }

        protected override void OnOrderUpdate(Order order, double limitPrice, double stopPrice, int quantity, int filled,
            double averageFillPrice, OrderState orderState, DateTime time, ErrorCode error, string comment)
        {
            if (kill == null || order == null) return;
            // assign references here: SubmitOrderUnmanaged can return after the first update arrives
            if (order.Name == EntryName) entryOrder = order;
            else if (order.Name == StopName) stopOrder = order;
            else if (order.Name == TargetName) targetOrder = order;
            else if (order.Name == FlattenName) flattenOrder = order;
            else return;
            touchedUtc[order.OrderId ?? order.Name] = NowUtc();

            if (orderState == OrderState.Rejected)
            {
                string msg = order.Name + " REJECTED: " + error + " " + comment;
                Warn(msg);
                if (order.Name == EntryName)
                {
                    if (NetPosition == 0) { intendedSigned = 0; recon.ExpectFlat(); }
                    Alert(PkLevel.Warn, msg);
                }
                else
                {
                    rejectedSnapshots.Add(Snapshot(order, RoleOf(order)));
                }
            }
            if (exitWorkflow) ContinueExit();
            Reconcile();
        }

        protected override void OnExecutionUpdate(Execution execution, string executionId, double price, int quantity,
            MarketPosition marketPosition, string orderId, DateTime time)
        {
            if (kill == null || execution == null || execution.Order == null) return;
            Order o = execution.Order;
            if (o.Name != EntryName && o.Name != StopName && o.Name != TargetName && o.Name != FlattenName) return;
            Side side = (o.OrderAction == OrderAction.Buy || o.OrderAction == OrderAction.BuyToCover) ? Side.Buy : Side.Sell;
            if (!ledger.OnExecution(executionId, side, quantity, price)) return;      // duplicate
            Info(string.Format(CultureInfo.InvariantCulture, "FILL {0} {1} {2} @ {3} -> position {4}", o.Name, side, quantity, price, ledger.NetPosition));
            Alert(PkLevel.Info, string.Format(CultureInfo.InvariantCulture, "fill {0} {1} {2} @ {3}, position {4}", o.Name, side, quantity, price, ledger.NetPosition));

            if (ledger.NetPosition == 0)
            {
                intendedSigned = 0;
                recon.ExpectFlat();
                CancelIfLive(stopOrder); CancelIfLive(targetOrder); CancelIfLive(entryOrder);
                ledger.TrimIfFlat();
            }
            else if (!exitWorkflow)
            {
                SyncBracket();
            }
            if (exitWorkflow) ContinueExit();
            EvaluateRisk();
            Reconcile();
        }

        protected override void OnPositionUpdate(Position position, double averagePrice, int quantity, MarketPosition marketPosition)
        {
            if (kill == null) return;
            if (exitWorkflow) ContinueExit();
            Reconcile();
        }

        private void OnTimerElapsed(object sender, System.Timers.ElapsedEventArgs e)
        {
            try { TriggerCustomEvent(OnTimerTick, null); } catch (Exception) { }
        }

        private void OnTimerTick(object state)
        {
            if (kill == null || State != State.Realtime) return;
            DateTime now = DateTime.UtcNow;
            if ((now - lastNewsCheckUtc).TotalSeconds >= 60) ReloadNews(false);
            EvaluateRisk();
            if (exitWorkflow) ContinueExit();
            Reconcile();
            if (heartbeat.IsDataStale(now) && (NetPosition != 0 || IsLive(entryOrder)) && !dataStaleAlerted)
            {
                dataStaleAlerted = true;
                Emergency("market data stale for more than " + DataStaleSeconds + " s while a position or entry is open");
            }
            heartbeat.Beat(now, string.Format(CultureInfo.InvariantCulture, "pos={0} halted={1} blocked={2} room={3:F0} dayPnl={4:F0} incidents={5}",
                NetPosition, halted, entriesBlocked, kill.Room, kill.DayPnl, incidentCount));
        }

        // ------------------------------------------------------------------ entries and brackets
        private bool TryEnterCore(int direction, int quantity, double stopPrice, double targetPrice, double stopTicks, double targetTicks, bool useTicks)
        {
            if (direction != 1 && direction != -1) { Warn("TryEnter: direction must be +1 or -1"); return false; }
            if (halted) { Info("entry blocked: halted (" + haltReason + ")"); return false; }
            if (exitWorkflow || !IsIdle) { Info("entry blocked: not idle"); return false; }
            if (entriesBlocked) { Info("entry blocked: " + blockReason); return false; }
            double refPrice = Close[0];
            double stopDistance;
            if (useTicks)
            {
                if (!(stopTicks > 0)) { Warn("entry blocked: stopTicks must be > 0"); return false; }
                stopDistance = stopTicks * TickSize;
            }
            else
            {
                stopPrice = Instrument.MasterInstrument.RoundToTickSize(stopPrice);
                targetPrice = targetPrice > 0 ? Instrument.MasterInstrument.RoundToTickSize(targetPrice) : 0;
                stopDistance = direction > 0 ? refPrice - stopPrice : stopPrice - refPrice;
                if (!(stopPrice > 0) || stopDistance <= 0) { Warn("entry blocked: stop is on the wrong side of the market"); return false; }
                if (targetPrice > 0 && (direction > 0 ? targetPrice <= refPrice : targetPrice >= refPrice)) { Warn("entry blocked: target is on the wrong side of the market"); return false; }
            }
            if (MaxStopDistanceTicks > 0 && stopDistance / TickSize > MaxStopDistanceTicks) { Warn("entry blocked: stop distance exceeds MaxStopDistanceTicks"); return false; }
            if (State == State.Realtime)
            {
                string why;
                if (news.EntriesBlocked(DateTime.UtcNow, out why)) { Info("entry blocked: " + why); return false; }
                if (heartbeat.IsDataStale(DateTime.UtcNow)) { Info("entry blocked: market data is stale"); return false; }
            }
            double risk = (stopDistance + SlippageTicksForRisk * TickSize) * Instrument.MasterInstrument.PointValue * quantity
                          + CommissionPerContractRoundTurn * quantity;
            KillDecision d = kill.CheckEntry(ExchangeNow, quantity, NetPosition, risk);
            if (!d.IsOk) { Info("entry blocked by kill switch: " + d.Reason); return false; }

            intendedSigned = direction * quantity;
            planUsesTicks = useTicks; planStopPrice = stopPrice; planTargetPrice = targetPrice; planStopTicks = stopTicks; planTargetTicks = targetTicks;
            currentOco = "PK" + DateTime.UtcNow.Ticks.ToString(CultureInfo.InvariantCulture) + "_" + (++ocoCounter);
            recon.ExpectPosition(intendedSigned);
            kill.OnEntrySubmitted();
            SaveState(false);
            Info(string.Format(CultureInfo.InvariantCulture, "ENTRY {0} {1} risk ${2:F2} room ${3:F2}", direction > 0 ? "LONG" : "SHORT", quantity, risk, kill.Room));
            Order o = SubmitOrderUnmanaged(0, direction > 0 ? OrderAction.Buy : OrderAction.SellShort, OrderType.Market, quantity, 0, 0, "", EntryName);
            if (o != null) entryOrder = o;
            return true;
        }

        /// <summary>Make the stop (and target) match the current position. Called after every entry/exit fill.</summary>
        private void SyncBracket()
        {
            int pos = ledger.NetPosition;
            if (pos == 0) return;
            if (Math.Sign(pos) != Math.Sign(intendedSigned)) return;          // the reconciler will raise WrongDirection
            int qty = Math.Abs(pos);
            bool isLong = pos > 0;
            double avg = ledger.AveragePrice;
            double stopPx = planUsesTicks ? avg - Math.Sign(pos) * planStopTicks * TickSize : planStopPrice;
            double tgtPx = planUsesTicks ? (planTargetTicks > 0 ? avg + Math.Sign(pos) * planTargetTicks * TickSize : 0) : planTargetPrice;
            stopPx = Instrument.MasterInstrument.RoundToTickSize(stopPx);
            if (tgtPx > 0) tgtPx = Instrument.MasterInstrument.RoundToTickSize(tgtPx);
            OrderAction exit = isLong ? OrderAction.Sell : OrderAction.BuyToCover;

            if (!IsLive(stopOrder))
            {
                Order s = SubmitOrderUnmanaged(0, exit, OrderType.StopMarket, qty, 0, stopPx, currentOco, StopName);
                if (s != null) stopOrder = s;
            }
            else if (stopOrder.Quantity - stopOrder.Filled != qty && !IsChanging(stopOrder))
                ChangeOrder(stopOrder, stopOrder.Filled + qty, 0, stopOrder.StopPrice);

            if (tgtPx > 0)
            {
                if (!IsLive(targetOrder))
                {
                    Order t = SubmitOrderUnmanaged(0, exit, OrderType.Limit, qty, tgtPx, 0, currentOco, TargetName);
                    if (t != null) targetOrder = t;
                }
                else if (targetOrder.Quantity - targetOrder.Filled != qty && !IsChanging(targetOrder))
                    ChangeOrder(targetOrder, targetOrder.Filled + qty, targetOrder.LimitPrice, 0);
            }
        }

        // ------------------------------------------------------------------ exits
        private void BeginExit(string reason, bool emergency)
        {
            if (exitWorkflow) { exitIsEmergency = exitIsEmergency || emergency; return; }
            exitWorkflow = true;
            exitIsEmergency = emergency;
            exitStartedUtc = NowUtc();
            accountFlattenSent = false;
            intendedSigned = 0;
            recon.ExpectFlat();
            Info("EXIT started: " + reason);
            ContinueExit();
        }

        /// <summary>Step the exit workflow: cancel working orders, then close at market, then confirm flat.</summary>
        private void ContinueExit()
        {
            if (!exitWorkflow) return;
            // 1. cancel entry and bracket orders first, so a market close cannot be doubled by a stop fill
            bool waiting = false;
            if (IsLive(entryOrder)) { CancelIfLive(entryOrder); waiting = waiting || IsLive(entryOrder); }
            if (IsLive(stopOrder)) { CancelIfLive(stopOrder); waiting = waiting || IsLive(stopOrder); }
            if (IsLive(targetOrder)) { CancelIfLive(targetOrder); waiting = waiting || IsLive(targetOrder); }
            double age = (NowUtc() - exitStartedUtc).TotalSeconds;
            if (waiting && age < ExitTimeoutSeconds) return;

            // 2. close whatever is left
            int pos = ledger.NetPosition;
            if (pos != 0 && !IsLive(flattenOrder))
            {
                Order f = SubmitOrderUnmanaged(0, pos > 0 ? OrderAction.Sell : OrderAction.BuyToCover, OrderType.Market, Math.Abs(pos), 0, 0, "", FlattenName);
                if (f != null) flattenOrder = f;
                return;
            }
            // 3. done?
            bool flat = pos == 0 && Position.MarketPosition == MarketPosition.Flat && !IsLive(flattenOrder) && !waiting;
            if (flat && State == State.Realtime && CheckAccountPosition && AccountPositionSigned() != 0) flat = false;
            if (flat)
            {
                exitWorkflow = false;
                recon.Reset();
                Info("EXIT complete: flat, no working orders");
                if (exitIsEmergency) Alert(PkLevel.Incident, "flatten confirmed: flat, no working orders. Strategy stays HALTED: " + haltReason);
                return;
            }
            // 4. last resort: ask the account itself to flatten this instrument
            if (age >= ExitTimeoutSeconds && State == State.Realtime && !accountFlattenSent)
            {
                accountFlattenSent = true;
                string msg = "exit not confirmed after " + ExitTimeoutSeconds + " s: calling Account.Flatten";
                Halt(msg);
                Alert(PkLevel.Incident, msg);
                try { Account.Flatten(new[] { Instrument }); } catch (Exception ex) { Alert(PkLevel.Incident, "Account.Flatten threw: " + ex.Message + " - FLATTEN MANUALLY"); }
            }
        }

        /// <summary>Reconciler incident or hard risk stop: cancel, flatten, disable, alert.</summary>
        private void Emergency(string reason)
        {
            incidentCount++;
            Halt(reason);
            log.Write(PkLevel.Incident, reason);
            Print(Name + " INCIDENT: " + reason);
            Alert(PkLevel.Incident, reason + " -> cancelling orders, flattening, disabling");
            BeginExit(reason, true);
        }

        private void Halt(string reason)
        {
            if (!halted) { halted = true; haltReason = reason; }
            kill.Disable(reason);
            SaveState(true);
        }

        // ------------------------------------------------------------------ risk
        private void EvaluateRisk()
        {
            double balance, unrealized;
            bool useAccount = State == State.Realtime && EquitySource == PkEquitySource.AccountCashValue;
            if (useAccount)
            {
                balance = Account.Get(AccountItem.CashValue, Currency.UsDollar);
                unrealized = Account.Get(AccountItem.UnrealizedProfitLoss, Currency.UsDollar);
            }
            else
            {
                TradeCollection trades = State == State.Realtime ? SystemPerformance.RealTimeTrades : SystemPerformance.AllTrades;
                balance = AccountStartBalance + trades.TradesPerformance.Currency.CumProfit;
                unrealized = Position.MarketPosition == MarketPosition.Flat || lastPrice <= 0 ? 0 : Position.GetUnrealizedProfitLoss(PerformanceUnit.Currency, lastPrice);
            }
            KillDecision d = kill.OnEquity(ExchangeNow, balance, unrealized);
            entriesBlocked = d.Action != KillAction.None;
            blockReason = d.Reason;

            if (State == State.Realtime)
            {
                string why;
                if (news.ShouldFlatten(DateTime.UtcNow, out why) && (NetPosition != 0 || IsLive(entryOrder))) BeginExit(why, false);
            }
            if (d.Action == KillAction.FlattenAndDisable)
            {
                if (!halted) Emergency("kill switch: " + d.Reason);
                else if (NetPosition != 0 || IsLive(entryOrder)) BeginExit(d.Reason, true);
            }
            else if (d.Action == KillAction.FlattenAndHaltDay)
            {
                if (NetPosition != 0 || IsLive(entryOrder) || IsLive(stopOrder) || IsLive(targetOrder)) BeginExit("kill switch: " + d.Reason, false);
                if (lastDecisionLogged != d.Reason) { lastDecisionLogged = d.Reason; Alert(PkLevel.Warn, "kill switch (halted for the day): " + d.Reason); }
            }
            else if (d.Action == KillAction.BlockEntries)
            {
                if (lastDecisionLogged != d.Reason) { lastDecisionLogged = d.Reason; Info("entries blocked: " + d.Reason); }
            }
            else lastDecisionLogged = "";
            SaveState(false);
        }

        // ------------------------------------------------------------------ reconciliation
        private void Reconcile()
        {
            if (recon == null) return;
            DateTime now = NowUtc();
            if (exitWorkflow && (now - exitStartedUtc).TotalSeconds < ExitTimeoutSeconds) return;   // exit in progress: ContinueExit owns it

            List<OrderSnapshot> snaps = new List<OrderSnapshot>();
            AddSnapshot(snaps, entryOrder, OrderRole.Entry);
            AddSnapshot(snaps, stopOrder, OrderRole.Stop);
            AddSnapshot(snaps, targetOrder, OrderRole.Target);
            AddSnapshot(snaps, flattenOrder, OrderRole.Flatten);
            snaps.AddRange(rejectedSnapshots);
            rejectedSnapshots.Clear();
            int? acct = null;
            if (State == State.Realtime && CheckAccountPosition)
            {
                acct = AccountPositionSigned();
                AddForeignOrders(snaps);
            }
            int strat = Position.MarketPosition == MarketPosition.Long ? Position.Quantity : Position.MarketPosition == MarketPosition.Short ? -Position.Quantity : 0;
            List<Incident> due = recon.Evaluate(now, ledger.NetPosition, strat, acct, ledger.AveragePrice, lastPrice, snaps);
            if (due.Count == 0) return;
            List<string> parts = new List<string>();
            foreach (Incident i in due) parts.Add(i.ToString());
            string text = "RECONCILER: " + string.Join("; ", parts.ToArray());
            if (exitWorkflow)
            {
                // already trying to get flat and it has taken too long: ContinueExit escalates to Account.Flatten
                Halt(text);
                log.Write(PkLevel.Incident, text);
                ContinueExit();
                return;
            }
            Emergency(text);
        }

        private void AddSnapshot(List<OrderSnapshot> list, Order o, OrderRole role)
        {
            if (o == null) return;
            if (o.OrderState == OrderState.Filled || o.OrderState == OrderState.Cancelled || o.OrderState == OrderState.Rejected) return;
            list.Add(Snapshot(o, role));
        }

        private OrderSnapshot Snapshot(Order o, OrderRole role)
        {
            DateTime t;
            if (!touchedUtc.TryGetValue(o.OrderId ?? o.Name, out t)) t = NowUtc();
            return new OrderSnapshot
            {
                Id = o.Name + "#" + o.OrderId, Role = role,
                Side = (o.OrderAction == OrderAction.Buy || o.OrderAction == OrderAction.BuyToCover) ? Side.Buy : Side.Sell,
                Kind = o.OrderType == OrderType.Market ? OrderKind.Market : o.OrderType == OrderType.Limit ? OrderKind.Limit
                     : o.OrderType == OrderType.StopMarket ? OrderKind.StopMarket : o.OrderType == OrderType.StopLimit ? OrderKind.StopLimit : OrderKind.Other,
                Quantity = o.Quantity, Filled = o.Filled, LimitPrice = o.LimitPrice, StopPrice = o.StopPrice,
                Phase = PhaseOf(o.OrderState), LastUpdateUtc = t
            };
        }

        private static OrderPhase PhaseOf(OrderState s)
        {
            switch (s)
            {
                case OrderState.Working: case OrderState.Accepted: case OrderState.TriggerPending: return OrderPhase.Working;
                case OrderState.PartFilled: return OrderPhase.PartFilled;
                case OrderState.Filled: return OrderPhase.Filled;
                case OrderState.Cancelled: return OrderPhase.Cancelled;
                case OrderState.Rejected: return OrderPhase.Rejected;
                case OrderState.CancelPending: case OrderState.CancelSubmitted: return OrderPhase.PendingCancel;
                case OrderState.ChangePending: case OrderState.ChangeSubmitted: return OrderPhase.PendingChange;
                default: return OrderPhase.Pending;      // Initialized, Submitted, Unknown
            }
        }

        private OrderRole RoleOf(Order o)
        {
            return o.Name == EntryName ? OrderRole.Entry : o.Name == StopName ? OrderRole.Stop : o.Name == TargetName ? OrderRole.Target
                 : o.Name == FlattenName ? OrderRole.Flatten : OrderRole.Unknown;
        }

        /// <summary>Working orders on this account + instrument that this strategy did not create.</summary>
        private void AddForeignOrders(List<OrderSnapshot> snaps)
        {
            try
            {
                lock (Account.Orders)
                {
                    foreach (Order o in Account.Orders)
                    {
                        if (o == null || o.Instrument != Instrument) continue;
                        if (o.OrderState == OrderState.Filled || o.OrderState == OrderState.Cancelled || o.OrderState == OrderState.Rejected || o.OrderState == OrderState.Unknown) continue;
                        if (o.Name == EntryName || o.Name == StopName || o.Name == TargetName || o.Name == FlattenName) continue;
                        snaps.Add(Snapshot(o, OrderRole.Unknown));
                    }
                }
            }
            catch (Exception ex) { Warn("could not read account orders: " + ex.Message); }
        }

        private int AccountPositionSigned()
        {
            Position p = PositionAccount;
            if (p == null || p.MarketPosition == MarketPosition.Flat) return 0;
            return p.MarketPosition == MarketPosition.Long ? p.Quantity : -p.Quantity;
        }

        // ------------------------------------------------------------------ helpers
        private static bool IsLive(Order o)
        {
            return o != null && o.OrderState != OrderState.Filled && o.OrderState != OrderState.Cancelled && o.OrderState != OrderState.Rejected && o.OrderState != OrderState.Unknown;
        }

        private static bool IsChanging(Order o)
        {
            return o.OrderState == OrderState.ChangePending || o.OrderState == OrderState.ChangeSubmitted || o.OrderState == OrderState.CancelPending || o.OrderState == OrderState.CancelSubmitted;
        }

        private void CancelIfLive(Order o)
        {
            if (IsLive(o) && o.OrderState != OrderState.CancelPending && o.OrderState != OrderState.CancelSubmitted) CancelOrder(o);
        }

        private DateTime NowUtc()
        {
            if (State == State.Realtime) return DateTime.UtcNow;
            // historical: use bar time so grace periods and timeouts are measured in market time
            return CurrentBar >= 0 ? Time[0].ToUniversalTime() : DateTime.UtcNow;
        }

        private DateTime ToExchange(DateTime platformTime)
        {
            try { return TimeZoneInfo.ConvertTime(DateTime.SpecifyKind(platformTime, DateTimeKind.Unspecified), NinjaTrader.Core.Globals.GeneralOptions.TimeZoneInfo, exchangeTz); }
            catch (Exception) { return platformTime; }
        }

        private static TimeZoneInfo FindCentralTimeZone()
        {
            try { return TimeZoneInfo.FindSystemTimeZoneById("Central Standard Time"); }
            catch (Exception) { return TimeZoneInfo.Local; }
        }

        private static TimeSpan ParseClock(string text, string name)
        {
            TimeSpan t;
            if (!TimeSpan.TryParseExact((text ?? "").Trim(), new[] { "hh\\:mm", "h\\:mm" }, CultureInfo.InvariantCulture, out t))
                throw new ArgumentException(name + " must be HH:mm (exchange time), got '" + text + "'");
            return t;
        }

        private string SafeName()
        {
            string s = Name + "_" + (Account != null ? Account.Name : "noacct") + "_" + Instrument.MasterInstrument.Name;
            foreach (char c in Path.GetInvalidFileNameChars()) s = s.Replace(c, '_');
            return s;
        }

        private void ReloadNews(bool force)
        {
            lastNewsCheckUtc = DateTime.UtcNow;
            string path = string.IsNullOrEmpty(NewsCalendarPath) ? Path.Combine(NinjaTrader.Core.Globals.UserDataDir, "PropKilla", "news_events.csv") : NewsCalendarPath;
            try
            {
                if (!File.Exists(path)) { if (force) { news.Load(new string[0]); Info("no news calendar at " + path); } return; }
                DateTime stamp = File.GetLastWriteTimeUtc(path);
                if (!force && stamp == newsFileStamp) return;
                newsFileStamp = stamp;
                news.Load(File.ReadAllLines(path));
                Info("news calendar loaded: " + news.Count + " events, " + news.ParseErrors.Count + " unreadable lines");
            }
            catch (Exception ex) { Warn("news calendar could not be read: " + ex.Message); }
        }

        private string StatePath() { return Path.Combine(NinjaTrader.Core.Globals.UserDataDir, "PropKilla", "state", SafeName() + ".state"); }

        private void SaveState(bool force)
        {
            if (State != State.Realtime && State != State.Terminated) return;
            try
            {
                string text = kill.Serialize();
                DateTime now = DateTime.UtcNow;
                if (text == lastSavedState) return;
                if (!force && (now - lastSaveUtc).TotalSeconds < 2) return;
                Directory.CreateDirectory(Path.GetDirectoryName(StatePath()));
                File.WriteAllText(StatePath(), text);
                lastSavedState = text; lastSaveUtc = now;
            }
            catch (Exception ex) { Warn("state save failed: " + ex.Message); }
        }

        private void LoadState()
        {
            try
            {
                string path = StatePath();
                if (!File.Exists(path)) { Info("no saved kill-switch state: starting from AccountStartBalance"); return; }
                if (!kill.Restore(File.ReadAllText(path))) { Warn("saved kill-switch state is unreadable and was ignored: " + path); return; }
                if (kill.Disabled)
                {
                    if (ResetHaltOnStart) { kill.ManualReset(); Info("halt cleared by ResetHaltOnStart"); }
                    else { halted = true; haltReason = kill.HaltReason; }
                }
                Info(string.Format(CultureInfo.InvariantCulture, "state restored: peak {0:F2} floor {1:F2} halted {2}", kill.Peak, kill.Floor, halted));
            }
            catch (Exception ex) { Warn("state load failed: " + ex.Message); }
        }

        private void Info(string m) { if (log != null) log.Write(PkLevel.Info, m); if (State == State.Realtime) Print(Name + ": " + m); }
        private void Warn(string m) { if (log != null) log.Write(PkLevel.Warn, m); Print(Name + " WARN: " + m); }
        private void Alert(PkLevel level, string m)
        {
            if (log != null) log.Write(level, m);
            if (State == State.Realtime && alerts != null) alerts.Send(level, m);
        }

        // ------------------------------------------------------------------ properties (all PLACEHOLDER defaults - Connor decides)
        #region Properties
        [NinjaScriptProperty, Range(1, double.MaxValue), Display(Name = "Account start balance", GroupName = "PropKilla 1 - Firm rules", Order = 1)]
        public double AccountStartBalance { get; set; }
        [NinjaScriptProperty, Range(1, double.MaxValue), Display(Name = "Max drawdown ($)", GroupName = "PropKilla 1 - Firm rules", Order = 2)]
        public double MaxDrawdown { get; set; }
        [NinjaScriptProperty, Display(Name = "Drawdown type", GroupName = "PropKilla 1 - Firm rules", Order = 3)]
        public DrawdownType DrawdownMode { get; set; }
        [NinjaScriptProperty, Display(Name = "Floor locks at start balance", GroupName = "PropKilla 1 - Firm rules", Order = 4)]
        public bool LockFloorAtStartBalance { get; set; }
        [NinjaScriptProperty, Display(Name = "Lock offset ($)", GroupName = "PropKilla 1 - Firm rules", Order = 5)]
        public double LockOffset { get; set; }
        [NinjaScriptProperty, Range(0, double.MaxValue), Display(Name = "Profit target ($, 0 = none)", GroupName = "PropKilla 1 - Firm rules", Order = 6)]
        public double ProfitTarget { get; set; }
        [NinjaScriptProperty, Range(0, double.MaxValue), Display(Name = "Firm daily loss limit ($, 0 = none)", GroupName = "PropKilla 1 - Firm rules", Order = 7)]
        public double FirmDailyLossLimit { get; set; }
        [NinjaScriptProperty, Range(0, int.MaxValue), Display(Name = "Max contracts (0 = none)", GroupName = "PropKilla 1 - Firm rules", Order = 8)]
        public int MaxContracts { get; set; }
        [NinjaScriptProperty, Range(0, double.MaxValue), Display(Name = "Current floor from firm dashboard ($, 0 = compute)", GroupName = "PropKilla 1 - Firm rules", Order = 10)]
        public double KnownFloorOverride { get; set; }
        [NinjaScriptProperty, Display(Name = "Flatten time (HH:mm Central)", GroupName = "PropKilla 1 - Firm rules", Order = 9)]
        public string FlattenTime { get; set; }

        [NinjaScriptProperty, Range(0, double.MaxValue), Display(Name = "Drawdown buffer ($)", GroupName = "PropKilla 2 - Kill switch", Order = 1)]
        public double DrawdownBuffer { get; set; }
        [NinjaScriptProperty, Range(0, double.MaxValue), Display(Name = "Daily loss buffer ($)", GroupName = "PropKilla 2 - Kill switch", Order = 2)]
        public double DailyLossBuffer { get; set; }
        [NinjaScriptProperty, Range(0, double.MaxValue), Display(Name = "Own daily loss stop ($, 0 = none)", GroupName = "PropKilla 2 - Kill switch", Order = 3)]
        public double DailyLossStop { get; set; }
        [NinjaScriptProperty, Range(0, double.MaxValue), Display(Name = "Daily profit cap ($, 0 = none)", GroupName = "PropKilla 2 - Kill switch", Order = 4)]
        public double DailyProfitCap { get; set; }
        [NinjaScriptProperty, Display(Name = "Flatten at profit cap", GroupName = "PropKilla 2 - Kill switch", Order = 5)]
        public bool FlattenAtProfitCap { get; set; }
        [NinjaScriptProperty, Display(Name = "Stop when target reached", GroupName = "PropKilla 2 - Kill switch", Order = 6)]
        public bool StopWhenTargetReached { get; set; }
        [NinjaScriptProperty, Range(0, int.MaxValue), Display(Name = "Max trades per day (0 = none)", GroupName = "PropKilla 2 - Kill switch", Order = 7)]
        public int MaxTradesPerDay { get; set; }
        [NinjaScriptProperty, Display(Name = "No new entries after (HH:mm Central)", GroupName = "PropKilla 2 - Kill switch", Order = 8)]
        public string NoNewEntriesAfter { get; set; }
        [NinjaScriptProperty, Range(0, 100), Display(Name = "Slippage ticks assumed in risk check", GroupName = "PropKilla 2 - Kill switch", Order = 9)]
        public double SlippageTicksForRisk { get; set; }
        [NinjaScriptProperty, Range(0, 1000), Display(Name = "Commission per contract round turn ($)", GroupName = "PropKilla 2 - Kill switch", Order = 10)]
        public double CommissionPerContractRoundTurn { get; set; }
        [NinjaScriptProperty, Display(Name = "Equity source", GroupName = "PropKilla 2 - Kill switch", Order = 11)]
        public PkEquitySource EquitySource { get; set; }
        [NinjaScriptProperty, Display(Name = "Reset halt on start (human override)", GroupName = "PropKilla 2 - Kill switch", Order = 12)]
        public bool ResetHaltOnStart { get; set; }

        [NinjaScriptProperty, Range(100, 60000), Display(Name = "Grace period (ms)", GroupName = "PropKilla 3 - Reconciler", Order = 1)]
        public int GraceMs { get; set; }
        [NinjaScriptProperty, Range(1000, 120000), Display(Name = "In-flight order timeout (ms)", GroupName = "PropKilla 3 - Reconciler", Order = 2)]
        public int InFlightTimeoutMs { get; set; }
        [NinjaScriptProperty, Range(1, 120), Display(Name = "Exit timeout before Account.Flatten (s)", GroupName = "PropKilla 3 - Reconciler", Order = 3)]
        public int ExitTimeoutSeconds { get; set; }
        [NinjaScriptProperty, Range(0, 100000), Display(Name = "Max stop distance (ticks, 0 = off)", GroupName = "PropKilla 3 - Reconciler", Order = 4)]
        public double MaxStopDistanceTicks { get; set; }
        [NinjaScriptProperty, Display(Name = "Require a target order", GroupName = "PropKilla 3 - Reconciler", Order = 5)]
        public bool RequireTarget { get; set; }
        [NinjaScriptProperty, Display(Name = "Check account position and foreign orders", GroupName = "PropKilla 3 - Reconciler", Order = 6)]
        public bool CheckAccountPosition { get; set; }

        [NinjaScriptProperty, Display(Name = "News calendar CSV (blank = default path)", GroupName = "PropKilla 4 - News and monitoring", Order = 1)]
        public string NewsCalendarPath { get; set; }
        [NinjaScriptProperty, Display(Name = "Block entries when the calendar is empty or stale", GroupName = "PropKilla 4 - News and monitoring", Order = 2)]
        public bool NewsFailClosed { get; set; }
        [NinjaScriptProperty, Display(Name = "Flatten inside news windows", GroupName = "PropKilla 4 - News and monitoring", Order = 3)]
        public bool NewsFlatten { get; set; }
        [NinjaScriptProperty, Range(5, 3600), Display(Name = "Market data stale after (s)", GroupName = "PropKilla 4 - News and monitoring", Order = 4)]
        public int DataStaleSeconds { get; set; }
        [NinjaScriptProperty, Display(Name = "Send Telegram alerts", GroupName = "PropKilla 4 - News and monitoring", Order = 5)]
        public bool EnableTelegram { get; set; }
        [NinjaScriptProperty, Display(Name = "Trade on historical data (Strategy Analyzer)", GroupName = "PropKilla 4 - News and monitoring", Order = 6)]
        public bool TradeHistorical { get; set; }
        #endregion
    }
}
