// PropKilla - order-state reconciler (pure logic, no NinjaTrader dependencies, unit-testable).
//
// After every order / execution / position event (and on a timer) the strategy hands the reconciler a
// snapshot of what actually exists. The reconciler compares it with what SHOULD exist and returns
// incidents. On any incident the strategy must: flatten, cancel everything, disable itself, alert.
//
// Out-of-order events: on Rithmic, execution and position events travel on separate feeds and can
// arrive in either order. So the position is never taken from position events alone: the FillLedger
// rebuilds it from executions (de-duplicated by execution id), and disagreements between the ledger,
// the strategy position and the account position only become incidents if they persist past a grace
// period. Things that can never be legitimate (wrong direction, overfill, inverted target, a stop on the
// wrong side) fire immediately.
using System;
using System.Collections.Generic;
using System.Globalization;

namespace PropKilla.Core
{
    public enum Side { Buy, Sell }
    public enum OrderRole { Entry, Stop, Target, Flatten, Unknown }
    public enum OrderKind { Market, Limit, StopMarket, StopLimit, Other }
    public enum OrderPhase { Pending, Working, PartFilled, Filled, Cancelled, Rejected, PendingCancel, PendingChange }

    public class OrderSnapshot
    {
        public string Id = "";
        public OrderRole Role = OrderRole.Unknown;
        public Side Side;
        public OrderKind Kind;
        public int Quantity;
        public int Filled;
        public double LimitPrice;
        public double StopPrice;
        public OrderPhase Phase;
        public DateTime LastUpdateUtc;

        public int Remaining { get { return Math.Max(0, Quantity - Filled); } }
        /// <summary>Still able to fill.</summary>
        public bool IsLive
        {
            get
            {
                return Phase == OrderPhase.Pending || Phase == OrderPhase.Working || Phase == OrderPhase.PartFilled
                    || Phase == OrderPhase.PendingChange || Phase == OrderPhase.PendingCancel;
            }
        }
        public bool IsInFlight { get { return Phase == OrderPhase.Pending || Phase == OrderPhase.PendingCancel || Phase == OrderPhase.PendingChange; } }
    }

    public enum IncidentType
    {
        WrongDirection, Overfill, UnexpectedPosition, PositionMismatch, AccountMismatch,
        MissingStop, CorruptedStop, StopQuantityMismatch, DuplicateStop, StopRejected,
        InvertedTarget, CorruptedTarget, TargetQuantityMismatch, MissingTarget,
        OrphanedBracket, UnexpectedOrder, StaleInFlightOrder, OrderRejected
    }

    public class Incident
    {
        public IncidentType Type;
        public string Key;          // stable identity, used for the grace timer
        public string Detail;
        public bool Immediate;      // true: no grace period
        public override string ToString() { return Type + ": " + Detail; }
    }

    public class ReconcilerConfig
    {
        public int GraceMs = 2000;               // how long a transient mismatch may last
        public int InFlightTimeoutMs = 10000;    // how long an order may sit unacknowledged
        public int MaxContracts = 0;             // 0 = no limit
        public double TickSize = 0.25;
        public double MaxStopDistanceTicks = 0;  // 0 = not checked
        public bool RequireTarget = false;
        public bool AllowStopLimit = false;      // a stop-limit can be skipped by a fast market
        public bool CheckAccountPosition = true; // set false if other strategies trade the same account + instrument
    }

    /// <summary>Position rebuilt from executions. Duplicate execution ids are ignored.</summary>
    public class FillLedger
    {
        private readonly HashSet<string> seen = new HashSet<string>();
        public int NetPosition { get; private set; }
        public double AveragePrice { get; private set; }
        public int FillCount { get; private set; }

        /// <summary>Returns false if this execution id was already processed.</summary>
        public bool OnExecution(string executionId, Side side, int quantity, double price)
        {
            if (quantity <= 0) return false;
            if (!string.IsNullOrEmpty(executionId) && !seen.Add(executionId)) return false;
            int signed = side == Side.Buy ? quantity : -quantity;
            int before = NetPosition;
            int after = before + signed;
            if (before == 0 || Math.Sign(before) == Math.Sign(signed))
                AveragePrice = (AveragePrice * Math.Abs(before) + price * quantity) / Math.Abs(after);
            else if (after == 0) AveragePrice = 0;
            else if (Math.Sign(after) != Math.Sign(before)) AveragePrice = price;   // reversed through flat
            NetPosition = after;
            FillCount++;
            return true;
        }

        /// <summary>Forget execution ids once flat and quiet (keeps the set small).</summary>
        public void TrimIfFlat() { if (NetPosition == 0 && seen.Count > 5000) seen.Clear(); }

        /// <summary>Adopt a position that existed before the strategy started tracking executions.</summary>
        public void Seed(int position, double averagePrice) { NetPosition = position; AveragePrice = averagePrice; }
    }

    public class OrderStateReconciler
    {
        private readonly ReconcilerConfig cfg;
        private readonly Dictionary<string, DateTime> firstSeen = new Dictionary<string, DateTime>();

        /// <summary>+N / -N: the position the strategy is trying to build or hold. 0 = should be flat.</summary>
        public int IntendedPosition { get; private set; }
        public int IncidentsRaised { get; private set; }

        public OrderStateReconciler(ReconcilerConfig config)
        {
            if (config.TickSize <= 0) throw new ArgumentException("TickSize must be > 0");
            cfg = config;
        }

        public void ExpectPosition(int signedQuantity) { IntendedPosition = signedQuantity; }
        public void ExpectFlat() { IntendedPosition = 0; }

        /// <summary>
        /// Compare actual state with expected state.
        /// ledgerPosition: from FillLedger. strategyPosition: from the platform's strategy position.
        /// accountPosition: the account's position in this instrument, or null if unavailable.
        /// Returns only incidents that are due (immediate, or older than the grace period).
        /// </summary>
        public List<Incident> Evaluate(DateTime nowUtc, int ledgerPosition, int strategyPosition, int? accountPosition,
                                       double averagePrice, double lastPrice, IList<OrderSnapshot> orders)
        {
            List<Incident> found = new List<Incident>();
            int pos = ledgerPosition;
            int absPos = Math.Abs(pos);
            List<OrderSnapshot> stops = new List<OrderSnapshot>(), targets = new List<OrderSnapshot>();

            foreach (OrderSnapshot o in orders)
            {
                if (o.Phase == OrderPhase.Rejected)
                {
                    if (o.Role == OrderRole.Stop) Add(found, IncidentType.StopRejected, o.Id, "protective stop " + o.Id + " was rejected", true);
                    else if (o.Role != OrderRole.Entry) Add(found, IncidentType.OrderRejected, o.Id, o.Role + " order " + o.Id + " was rejected", true);
                    continue;
                }
                if (!o.IsLive) continue;
                if (o.IsInFlight && o.LastUpdateUtc != default(DateTime)
                    && (nowUtc - o.LastUpdateUtc).TotalMilliseconds > cfg.InFlightTimeoutMs)
                    Add(found, IncidentType.StaleInFlightOrder, o.Id,
                        F("{0} order {1} has been {2} for {3:F0} ms", o.Role, o.Id, o.Phase, (nowUtc - o.LastUpdateUtc).TotalMilliseconds), true);
                if (o.Phase == OrderPhase.PendingCancel) continue;      // on its way out; not counted as protection
                if (o.Role == OrderRole.Stop) stops.Add(o);
                else if (o.Role == OrderRole.Target) targets.Add(o);
                else if (o.Role == OrderRole.Unknown) Add(found, IncidentType.UnexpectedOrder, o.Id, "working order " + o.Id + " is not one of ours", false);
                else if (o.Role == OrderRole.Entry)
                {
                    int signed = o.Side == Side.Buy ? 1 : -1;
                    if (IntendedPosition == 0) Add(found, IncidentType.UnexpectedOrder, o.Id, "entry order " + o.Id + " is working but no position is intended", false);
                    else if (signed != Math.Sign(IntendedPosition)) Add(found, IncidentType.WrongDirection, o.Id, "entry order " + o.Id + " is on the wrong side", true);
                }
            }

            // ---- position vs intent
            if (pos != 0)
            {
                if (IntendedPosition == 0)
                    Add(found, IncidentType.UnexpectedPosition, "pos", F("position {0} exists but the strategy intends to be flat", pos), false);
                else if (Math.Sign(pos) != Math.Sign(IntendedPosition))
                    Add(found, IncidentType.WrongDirection, "pos", F("position {0} is opposite to the intended {1}", pos, IntendedPosition), true);
                else if (absPos > Math.Abs(IntendedPosition))
                    Add(found, IncidentType.Overfill, "pos", F("position {0} exceeds the intended {1}", pos, IntendedPosition), true);
                if (cfg.MaxContracts > 0 && absPos > cfg.MaxContracts)
                    Add(found, IncidentType.Overfill, "max", F("position {0} exceeds the contract limit {1}", pos, cfg.MaxContracts), true);
            }

            // ---- cross-checks between the three views of the position (transient during out-of-order events)
            if (strategyPosition != pos)
                Add(found, IncidentType.PositionMismatch, "strat", F("strategy position {0} != executions {1}", strategyPosition, pos), false);
            if (cfg.CheckAccountPosition && accountPosition.HasValue && accountPosition.Value != pos)
                Add(found, IncidentType.AccountMismatch, "acct", F("account position {0} != executions {1}", accountPosition.Value, pos), false);

            // ---- brackets
            if (pos == 0)
            {
                foreach (OrderSnapshot o in stops) Add(found, IncidentType.OrphanedBracket, o.Id, "stop " + o.Id + " is working while flat", false);
                foreach (OrderSnapshot o in targets) Add(found, IncidentType.OrphanedBracket, o.Id, "target " + o.Id + " is working while flat", false);
            }
            else
            {
                bool isLong = pos > 0;
                Side exitSide = isLong ? Side.Sell : Side.Buy;
                if (stops.Count == 0)
                    Add(found, IncidentType.MissingStop, "nostop", F("position {0} has no working protective stop", pos), false);
                if (stops.Count > 1)
                    Add(found, IncidentType.DuplicateStop, "dupstop", F("{0} protective stops are working", stops.Count), false);
                int stopQty = 0;
                foreach (OrderSnapshot s in stops)
                {
                    stopQty += s.Remaining;
                    if (s.Side != exitSide)
                    { Add(found, IncidentType.CorruptedStop, s.Id, "stop " + s.Id + " is a " + s.Side + " order on a " + (isLong ? "long" : "short") + " position", true); continue; }
                    if (s.Kind != OrderKind.StopMarket && !(cfg.AllowStopLimit && s.Kind == OrderKind.StopLimit))
                    { Add(found, IncidentType.CorruptedStop, s.Id, "stop " + s.Id + " has order type " + s.Kind, true); continue; }
                    if (!(s.StopPrice > 0) || double.IsInfinity(s.StopPrice))
                    { Add(found, IncidentType.CorruptedStop, s.Id, F("stop {0} has an invalid price {1}", s.Id, s.StopPrice), true); continue; }
                    // a resting stop must be on the far side of the market (sell stop below, buy stop above)
                    if (lastPrice > 0 && (isLong ? s.StopPrice > lastPrice : s.StopPrice < lastPrice))
                        Add(found, IncidentType.CorruptedStop, s.Id + ":mkt", F("stop {0} at {1} is on the wrong side of the market {2}", s.Id, s.StopPrice, lastPrice), false);
                    if (cfg.MaxStopDistanceTicks > 0 && averagePrice > 0)
                    {
                        double ticks = (isLong ? averagePrice - s.StopPrice : s.StopPrice - averagePrice) / cfg.TickSize;
                        if (ticks > cfg.MaxStopDistanceTicks + 1e-9)
                            Add(found, IncidentType.CorruptedStop, s.Id + ":dist", F("stop {0} is {1:F1} ticks from entry, max {2}", s.Id, ticks, cfg.MaxStopDistanceTicks), true);
                    }
                }
                if (stops.Count > 0 && stopQty != absPos)
                    Add(found, IncidentType.StopQuantityMismatch, "stopqty", F("stop quantity {0} != position {1}", stopQty, absPos), stopQty > absPos && stops.Count == 1 && stopQty > Math.Max(absPos, Math.Abs(IntendedPosition)));

                int tgtQty = 0;
                foreach (OrderSnapshot t in targets)
                {
                    tgtQty += t.Remaining;
                    if (t.Side != exitSide)
                    { Add(found, IncidentType.InvertedTarget, t.Id, "target " + t.Id + " is a " + t.Side + " order on a " + (isLong ? "long" : "short") + " position", true); continue; }
                    if (t.Kind != OrderKind.Limit)
                    { Add(found, IncidentType.CorruptedTarget, t.Id, "target " + t.Id + " has order type " + t.Kind, true); continue; }
                    if (!(t.LimitPrice > 0) || double.IsInfinity(t.LimitPrice))
                    { Add(found, IncidentType.CorruptedTarget, t.Id, F("target {0} has an invalid price {1}", t.Id, t.LimitPrice), true); continue; }
                    // a profit target must be beyond the entry price in the direction of the trade
                    if (averagePrice > 0 && (isLong ? t.LimitPrice <= averagePrice : t.LimitPrice >= averagePrice))
                        Add(found, IncidentType.InvertedTarget, t.Id + ":px", F("target {0} at {1} is not beyond the entry {2}", t.Id, t.LimitPrice, averagePrice), true);
                }
                if (tgtQty > absPos)
                    Add(found, IncidentType.TargetQuantityMismatch, "tgtqty", F("target quantity {0} > position {1}", tgtQty, absPos), false);
                else if (cfg.RequireTarget && tgtQty != absPos)
                    Add(found, tgtQty == 0 ? IncidentType.MissingTarget : IncidentType.TargetQuantityMismatch, "tgtqty", F("target quantity {0} != position {1}", tgtQty, absPos), false);
            }

            return Debounce(nowUtc, found);
        }

        /// <summary>Forget pending grace timers (call after an incident has been handled and state is clean).</summary>
        public void Reset() { firstSeen.Clear(); IntendedPosition = 0; }

        private List<Incident> Debounce(DateTime nowUtc, List<Incident> found)
        {
            List<Incident> due = new List<Incident>();
            HashSet<string> present = new HashSet<string>();
            foreach (Incident i in found)
            {
                string k = i.Type + "|" + i.Key;
                present.Add(k);
                DateTime t0;
                if (!firstSeen.TryGetValue(k, out t0)) { t0 = nowUtc; firstSeen[k] = t0; }
                if (i.Immediate || (nowUtc - t0).TotalMilliseconds >= cfg.GraceMs) due.Add(i);
            }
            List<string> gone = new List<string>();
            foreach (string k in firstSeen.Keys) if (!present.Contains(k)) gone.Add(k);
            foreach (string k in gone) firstSeen.Remove(k);       // resolved by itself: timer cleared
            IncidentsRaised += due.Count;
            return due;
        }

        /// <summary>True while some mismatch is inside its grace period (the caller should re-check soon).</summary>
        public bool HasPendingMismatch { get { return firstSeen.Count > 0; } }

        private static void Add(List<Incident> list, IncidentType type, string key, string detail, bool immediate)
        {
            list.Add(new Incident { Type = type, Key = key, Detail = detail, Immediate = immediate });
        }

        private static string F(string format, params object[] args) { return string.Format(CultureInfo.InvariantCulture, format, args); }
    }
}
