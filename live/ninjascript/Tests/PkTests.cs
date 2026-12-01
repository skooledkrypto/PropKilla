// PropKilla - test harness for the pure-logic core (no NinjaTrader needed).
// Build and run:  powershell -ExecutionPolicy Bypass -File live\ninjascript\build_and_test.ps1
using System;
using System.Collections.Generic;
using System.IO;
using PropKilla.Core;

namespace PropKilla.Tests
{
    public static class PkTests
    {
        private static int passed, failed;
        private static string current = "";

        private static void Check(bool condition, string what)
        {
            if (condition) { passed++; return; }
            failed++;
            Console.WriteLine("  FAIL [" + current + "] " + what);
        }

        private static void Run(string name, Action test)
        {
            current = name;
            int before = failed;
            try { test(); }
            catch (Exception e) { failed++; Console.WriteLine("  FAIL [" + name + "] threw " + e.GetType().Name + ": " + e.Message); }
            Console.WriteLine((failed == before ? "ok   " : "FAIL ") + name);
        }

        public static int Main(string[] args)
        {
            // ---- reconciler
            Run("reconciler: clean long bracket is ok", CleanBracket);
            Run("reconciler: wrong direction fires immediately", WrongDirection);
            Run("reconciler: missing stop fires after grace only", MissingStop);
            Run("reconciler: corrupted stop (side, type, price, distance, market side)", CorruptedStop);
            Run("reconciler: stop quantity mismatch", StopQuantity);
            Run("reconciler: inverted / corrupted target", InvertedTarget);
            Run("reconciler: orphaned brackets while flat", OrphanedBrackets);
            Run("reconciler: partial fills resize within grace", PartialFills);
            Run("reconciler: out-of-order execution and position events", OutOfOrderEvents);
            Run("reconciler: duplicate executions are ignored", DuplicateExecutions);
            Run("reconciler: overfill and contract limit", Overfill);
            Run("reconciler: rejected stop, stale in-flight order, unknown order", RejectedAndStale);
            Run("reconciler: account position mismatch", AccountMismatch);
            Run("reconciler: short side mirrors long", ShortSide);
            Run("fill ledger: average price, reversal, flat", Ledger);
            // ---- kill switch
            Run("kill switch: intraday trailing floor follows open equity", IntradayTrailing);
            Run("kill switch: EOD trailing floor moves at session roll only", EodTrailing);
            Run("kill switch: static floor and lock at start balance", StaticAndLock);
            Run("kill switch: buffer acts before the floor", BufferBeforeFloor);
            Run("kill switch: daily loss (firm limit with buffer, own stop)", DailyLoss);
            Run("kill switch: daily profit cap and target", ProfitCapAndTarget);
            Run("kill switch: entry gate (contracts, trades/day, stop risk, cutoff)", EntryGate);
            Run("kill switch: flatten time and session roll", FlattenTimeAndRoll);
            Run("kill switch: disable is sticky across days until manual reset", StickyDisable);
            Run("kill switch: state survives serialize/restore", Persistence);
            Run("kill switch: bad numbers and bad config", BadInputs);
            // ---- news, heartbeat, log
            Run("news: windows, parsing, stale calendar", News);
            Run("heartbeat and file log", HeartbeatAndLog);

            Console.WriteLine();
            Console.WriteLine(passed + " checks passed, " + failed + " failed");
            return failed == 0 ? 0 : 1;
        }

        // ------------------------------------------------------------------ helpers
        private static readonly DateTime T0 = new DateTime(2026, 12, 1, 15, 0, 0, DateTimeKind.Utc);

        private static ReconcilerConfig RCfg()
        {
            return new ReconcilerConfig { GraceMs = 2000, InFlightTimeoutMs = 10000, MaxContracts = 2, TickSize = 0.25, MaxStopDistanceTicks = 100 };
        }

        private static OrderSnapshot Ord(string id, OrderRole role, Side side, OrderKind kind, int qty, double limit, double stop)
        {
            return new OrderSnapshot { Id = id, Role = role, Side = side, Kind = kind, Quantity = qty, LimitPrice = limit, StopPrice = stop, Phase = OrderPhase.Working, LastUpdateUtc = T0 };
        }
        private static OrderSnapshot Stop(Side side, int qty, double px) { return Ord("S1", OrderRole.Stop, side, OrderKind.StopMarket, qty, 0, px); }
        private static OrderSnapshot Tgt(Side side, int qty, double px) { return Ord("T1", OrderRole.Target, side, OrderKind.Limit, qty, px, 0); }
        private static List<OrderSnapshot> L(params OrderSnapshot[] o) { return new List<OrderSnapshot>(o); }
        private static bool Has(List<Incident> list, IncidentType t) { foreach (Incident i in list) if (i.Type == t) return true; return false; }

        // long 1 @ 100, last 101
        private static List<Incident> EvalLong(OrderStateReconciler r, DateTime now, List<OrderSnapshot> orders)
        {
            return r.Evaluate(now, 1, 1, 1, 100.0, 101.0, orders);
        }

        // ------------------------------------------------------------------ reconciler tests
        private static void CleanBracket()
        {
            OrderStateReconciler r = new OrderStateReconciler(RCfg());
            r.ExpectPosition(1);
            List<Incident> a = EvalLong(r, T0, L(Stop(Side.Sell, 1, 95), Tgt(Side.Sell, 1, 110)));
            Check(a.Count == 0, "no incidents for a correct bracket");
            a = EvalLong(r, T0.AddSeconds(30), L(Stop(Side.Sell, 1, 95), Tgt(Side.Sell, 1, 110)));
            Check(a.Count == 0 && !r.HasPendingMismatch, "still clean later, nothing pending");
            r.ExpectFlat();
            Check(r.Evaluate(T0, 0, 0, 0, 0, 101, L()).Count == 0, "flat with no orders is ok");
        }

        private static void WrongDirection()
        {
            OrderStateReconciler r = new OrderStateReconciler(RCfg());
            r.ExpectPosition(1);
            List<Incident> a = r.Evaluate(T0, -1, -1, -1, 100, 99, L(Stop(Side.Buy, 1, 105)));
            Check(Has(a, IncidentType.WrongDirection), "short position while long intended fires at once");
            OrderStateReconciler r2 = new OrderStateReconciler(RCfg());
            r2.ExpectPosition(-1);
            a = r2.Evaluate(T0, 0, 0, 0, 0, 100, L(Ord("E1", OrderRole.Entry, Side.Buy, OrderKind.Market, 1, 0, 0)));
            Check(Has(a, IncidentType.WrongDirection), "buy entry order while short intended fires at once");
        }

        private static void MissingStop()
        {
            OrderStateReconciler r = new OrderStateReconciler(RCfg());
            r.ExpectPosition(1);
            Check(EvalLong(r, T0, L()).Count == 0, "no stop yet: tolerated inside the grace period");
            Check(r.HasPendingMismatch, "mismatch is pending");
            Check(EvalLong(r, T0.AddMilliseconds(1500), L()).Count == 0, "still inside grace");
            List<Incident> a = EvalLong(r, T0.AddMilliseconds(2100), L());
            Check(Has(a, IncidentType.MissingStop), "missing stop fires after grace");
            // if the stop shows up in time the timer clears
            OrderStateReconciler r2 = new OrderStateReconciler(RCfg());
            r2.ExpectPosition(1);
            EvalLong(r2, T0, L());
            Check(EvalLong(r2, T0.AddMilliseconds(500), L(Stop(Side.Sell, 1, 95))).Count == 0, "stop arrived");
            Check(EvalLong(r2, T0.AddMilliseconds(5000), L(Stop(Side.Sell, 1, 95))).Count == 0, "timer was cleared");
            // a stop that is being cancelled does not count as protection
            OrderSnapshot dying = Stop(Side.Sell, 1, 95); dying.Phase = OrderPhase.PendingCancel; dying.LastUpdateUtc = T0.AddMilliseconds(2900);
            OrderStateReconciler r3 = new OrderStateReconciler(RCfg());
            r3.ExpectPosition(1);
            EvalLong(r3, T0, L(dying));
            Check(Has(EvalLong(r3, T0.AddMilliseconds(3000), L(dying)), IncidentType.MissingStop), "pending-cancel stop is not protection");
        }

        private static void CorruptedStop()
        {
            OrderStateReconciler r = new OrderStateReconciler(RCfg());
            r.ExpectPosition(1);
            Check(Has(EvalLong(r, T0, L(Stop(Side.Buy, 1, 95))), IncidentType.CorruptedStop), "buy stop on a long fires at once");
            r = new OrderStateReconciler(RCfg()); r.ExpectPosition(1);
            Check(Has(EvalLong(r, T0, L(Ord("S1", OrderRole.Stop, Side.Sell, OrderKind.Limit, 1, 95, 0))), IncidentType.CorruptedStop), "stop with limit order type fires");
            r = new OrderStateReconciler(RCfg()); r.ExpectPosition(1);
            Check(Has(EvalLong(r, T0, L(Stop(Side.Sell, 1, 0))), IncidentType.CorruptedStop), "zero stop price fires");
            r = new OrderStateReconciler(RCfg()); r.ExpectPosition(1);
            Check(Has(EvalLong(r, T0, L(Stop(Side.Sell, 1, double.NaN))), IncidentType.CorruptedStop), "NaN stop price fires");
            r = new OrderStateReconciler(RCfg()); r.ExpectPosition(1);
            Check(Has(EvalLong(r, T0, L(Stop(Side.Sell, 1, 50))), IncidentType.CorruptedStop), "stop 200 ticks away (max 100) fires");
            r = new OrderStateReconciler(RCfg()); r.ExpectPosition(1);
            Check(EvalLong(r, T0, L(Stop(Side.Sell, 1, 100.5))).Count == 0, "stop trailed above entry but below market is fine");
            // sell stop above the market: should have triggered; allowed only briefly
            r = new OrderStateReconciler(RCfg()); r.ExpectPosition(1);
            Check(EvalLong(r, T0, L(Stop(Side.Sell, 1, 102))).Count == 0, "stop on wrong side of market: grace first");
            Check(Has(EvalLong(r, T0.AddSeconds(3), L(Stop(Side.Sell, 1, 102))), IncidentType.CorruptedStop), "then fires");
            ReconcilerConfig c = RCfg(); c.AllowStopLimit = true;
            r = new OrderStateReconciler(c); r.ExpectPosition(1);
            Check(EvalLong(r, T0, L(Ord("S1", OrderRole.Stop, Side.Sell, OrderKind.StopLimit, 1, 94, 95))).Count == 0, "stop-limit allowed when configured");
        }

        private static void StopQuantity()
        {
            OrderStateReconciler r = new OrderStateReconciler(RCfg());
            r.ExpectPosition(2);
            List<Incident> a = r.Evaluate(T0, 2, 2, 2, 100, 101, L(Stop(Side.Sell, 1, 95)));
            Check(a.Count == 0, "stop smaller than position: grace");
            a = r.Evaluate(T0.AddSeconds(3), 2, 2, 2, 100, 101, L(Stop(Side.Sell, 1, 95)));
            Check(Has(a, IncidentType.StopQuantityMismatch), "then fires");
            r = new OrderStateReconciler(RCfg()); r.ExpectPosition(1);
            a = EvalLong(r, T0, L(Stop(Side.Sell, 5, 95)));
            Check(Has(a, IncidentType.StopQuantityMismatch), "stop larger than anything intended fires at once (would reverse the position)");
            r = new OrderStateReconciler(RCfg()); r.ExpectPosition(1);
            OrderSnapshot s2 = Stop(Side.Sell, 1, 94); s2.Id = "S2";
            EvalLong(r, T0, L(Stop(Side.Sell, 1, 95), s2));
            Check(Has(EvalLong(r, T0.AddSeconds(3), L(Stop(Side.Sell, 1, 95), s2)), IncidentType.DuplicateStop), "two stops fire after grace");
        }

        private static void InvertedTarget()
        {
            OrderStateReconciler r = new OrderStateReconciler(RCfg());
            r.ExpectPosition(1);
            Check(Has(EvalLong(r, T0, L(Stop(Side.Sell, 1, 95), Tgt(Side.Sell, 1, 99))), IncidentType.InvertedTarget), "long target below entry fires at once");
            r = new OrderStateReconciler(RCfg()); r.ExpectPosition(1);
            Check(Has(EvalLong(r, T0, L(Stop(Side.Sell, 1, 95), Tgt(Side.Buy, 1, 110))), IncidentType.InvertedTarget), "buy target on a long fires at once");
            r = new OrderStateReconciler(RCfg()); r.ExpectPosition(1);
            Check(Has(EvalLong(r, T0, L(Stop(Side.Sell, 1, 95), Ord("T1", OrderRole.Target, Side.Sell, OrderKind.Market, 1, 0, 0))), IncidentType.CorruptedTarget), "target with market type fires");
            r = new OrderStateReconciler(RCfg()); r.ExpectPosition(1);
            EvalLong(r, T0, L(Stop(Side.Sell, 1, 95), Tgt(Side.Sell, 3, 110)));
            Check(Has(EvalLong(r, T0.AddSeconds(3), L(Stop(Side.Sell, 1, 95), Tgt(Side.Sell, 3, 110))), IncidentType.TargetQuantityMismatch), "oversized target fires after grace");
            ReconcilerConfig c = RCfg(); c.RequireTarget = true;
            r = new OrderStateReconciler(c); r.ExpectPosition(1);
            EvalLong(r, T0, L(Stop(Side.Sell, 1, 95)));
            Check(Has(EvalLong(r, T0.AddSeconds(3), L(Stop(Side.Sell, 1, 95))), IncidentType.MissingTarget), "missing target fires when required");
            r = new OrderStateReconciler(RCfg()); r.ExpectPosition(1);
            Check(EvalLong(r, T0.AddSeconds(9), L(Stop(Side.Sell, 1, 95))).Count == 0, "no target is fine when not required");
        }

        private static void OrphanedBrackets()
        {
            OrderStateReconciler r = new OrderStateReconciler(RCfg());
            r.ExpectFlat();
            List<Incident> a = r.Evaluate(T0, 0, 0, 0, 0, 101, L(Stop(Side.Sell, 1, 95), Tgt(Side.Sell, 1, 110)));
            Check(a.Count == 0, "bracket still working right after exit: grace (OCO cancel in flight)");
            a = r.Evaluate(T0.AddSeconds(1), 0, 0, 0, 0, 101, L(Tgt(Side.Sell, 1, 110)));
            Check(a.Count == 0, "one leg left, still in grace");
            a = r.Evaluate(T0.AddSeconds(3), 0, 0, 0, 0, 101, L(Tgt(Side.Sell, 1, 110)));
            Check(Has(a, IncidentType.OrphanedBracket), "orphaned target fires after grace");
            r = new OrderStateReconciler(RCfg()); r.ExpectFlat();
            r.Evaluate(T0, 0, 0, 0, 0, 101, L(Stop(Side.Sell, 1, 95)));
            Check(r.Evaluate(T0.AddSeconds(1), 0, 0, 0, 0, 101, L()).Count == 0 && !r.HasPendingMismatch, "cancel arrived in time: clean");
        }

        private static void PartialFills()
        {
            // entry for 2: first fill 1, stop submitted for 1, second fill 1, stop resized to 2
            OrderStateReconciler r = new OrderStateReconciler(RCfg());
            r.ExpectPosition(2);
            OrderSnapshot entry = Ord("E1", OrderRole.Entry, Side.Buy, OrderKind.Limit, 2, 100, 0);
            entry.Phase = OrderPhase.PartFilled; entry.Filled = 1;
            Check(r.Evaluate(T0, 1, 1, 1, 100, 101, L(entry)).Count == 0, "first partial fill, stop not yet working: grace");
            Check(r.Evaluate(T0.AddMilliseconds(200), 1, 1, 1, 100, 101, L(entry, Stop(Side.Sell, 1, 95))).Count == 0, "stop for the filled part");
            entry.Phase = OrderPhase.Filled; entry.Filled = 2;
            Check(r.Evaluate(T0.AddMilliseconds(400), 2, 2, 2, 100, 101, L(entry, Stop(Side.Sell, 1, 95))).Count == 0, "second fill, stop not resized yet: grace");
            Check(r.Evaluate(T0.AddMilliseconds(600), 2, 2, 2, 100, 101, L(entry, Stop(Side.Sell, 2, 95))).Count == 0, "stop resized");
            Check(r.Evaluate(T0.AddSeconds(30), 2, 2, 2, 100, 101, L(entry, Stop(Side.Sell, 2, 95))).Count == 0 && !r.HasPendingMismatch, "clean afterwards");
            // target partially filled: position 1 left, stop still 2 -> must be resized
            OrderSnapshot tgt = Tgt(Side.Sell, 2, 110); tgt.Filled = 1; tgt.Phase = OrderPhase.PartFilled;
            r.Evaluate(T0.AddSeconds(40), 1, 1, 1, 100, 109, L(Stop(Side.Sell, 2, 95), tgt));
            Check(Has(r.Evaluate(T0.AddSeconds(43), 1, 1, 1, 100, 109, L(Stop(Side.Sell, 2, 95), tgt)), IncidentType.StopQuantityMismatch), "stop left oversized after a partial exit fires");
        }

        private static void OutOfOrderEvents()
        {
            // position event arrives BEFORE the execution event: strategy says 1, ledger still 0
            OrderStateReconciler r = new OrderStateReconciler(RCfg());
            FillLedger led = new FillLedger();
            r.ExpectPosition(1);
            OrderSnapshot entry = Ord("E1", OrderRole.Entry, Side.Buy, OrderKind.Market, 1, 0, 0);
            Check(r.Evaluate(T0, led.NetPosition, 1, 1, 0, 101, L(entry)).Count == 0, "position event first: tolerated");
            Check(r.HasPendingMismatch, "flagged as pending");
            led.OnExecution("X1", Side.Buy, 1, 100);
            Check(r.Evaluate(T0.AddMilliseconds(300), led.NetPosition, 1, 1, 100, 101, L(Stop(Side.Sell, 1, 95))).Count == 0, "execution caught up");
            Check(!r.HasPendingMismatch, "nothing pending");
            // execution arrives BEFORE the position event: ledger 1, strategy still 0
            r = new OrderStateReconciler(RCfg()); led = new FillLedger(); r.ExpectPosition(1);
            led.OnExecution("X1", Side.Buy, 1, 100);
            Check(r.Evaluate(T0, led.NetPosition, 0, 0, 100, 101, L()).Count == 0, "execution first: tolerated");
            Check(r.Evaluate(T0.AddMilliseconds(300), led.NetPosition, 1, 1, 100, 101, L(Stop(Side.Sell, 1, 95))).Count == 0, "position caught up");
            // never converges -> incident
            r = new OrderStateReconciler(RCfg()); r.ExpectPosition(1);
            r.Evaluate(T0, 1, 0, 1, 100, 101, L(Stop(Side.Sell, 1, 95)));
            Check(Has(r.Evaluate(T0.AddSeconds(3), 1, 0, 1, 100, 101, L(Stop(Side.Sell, 1, 95))), IncidentType.PositionMismatch), "persistent disagreement fires");
            // exit: stop fill execution arrives, position event late, target cancel late
            r = new OrderStateReconciler(RCfg()); led = new FillLedger(); r.ExpectPosition(1);
            led.OnExecution("X1", Side.Buy, 1, 100);
            led.OnExecution("X2", Side.Sell, 1, 95);
            r.ExpectFlat();
            Check(r.Evaluate(T0, led.NetPosition, 1, 1, 0, 95, L(Tgt(Side.Sell, 1, 110))).Count == 0, "exit: stale position + orphan target tolerated briefly");
            Check(r.Evaluate(T0.AddMilliseconds(500), led.NetPosition, 0, 0, 0, 95, L()).Count == 0 && !r.HasPendingMismatch, "exit settled");
        }

        private static void DuplicateExecutions()
        {
            FillLedger led = new FillLedger();
            Check(led.OnExecution("X1", Side.Buy, 1, 100), "first execution accepted");
            Check(!led.OnExecution("X1", Side.Buy, 1, 100), "duplicate execution id rejected");
            Check(led.NetPosition == 1 && led.FillCount == 1, "position counted once");
            Check(!led.OnExecution("X9", Side.Buy, 0, 100), "zero quantity ignored");
        }

        private static void Overfill()
        {
            OrderStateReconciler r = new OrderStateReconciler(RCfg());
            r.ExpectPosition(1);
            Check(Has(r.Evaluate(T0, 2, 2, 2, 100, 101, L(Stop(Side.Sell, 2, 95))), IncidentType.Overfill), "position above intended size fires at once");
            r = new OrderStateReconciler(RCfg()); r.ExpectPosition(3);
            Check(Has(r.Evaluate(T0, 3, 3, 3, 100, 101, L(Stop(Side.Sell, 3, 95))), IncidentType.Overfill), "position above the contract limit fires at once");
            r = new OrderStateReconciler(RCfg()); r.ExpectFlat();
            r.Evaluate(T0, 1, 1, 1, 100, 101, L());
            Check(Has(r.Evaluate(T0.AddSeconds(3), 1, 1, 1, 100, 101, L()), IncidentType.UnexpectedPosition), "position while flat is intended fires after grace");
        }

        private static void RejectedAndStale()
        {
            OrderStateReconciler r = new OrderStateReconciler(RCfg());
            r.ExpectPosition(1);
            OrderSnapshot rej = Stop(Side.Sell, 1, 95); rej.Phase = OrderPhase.Rejected;
            Check(Has(EvalLong(r, T0, L(rej)), IncidentType.StopRejected), "rejected stop fires at once");
            r = new OrderStateReconciler(RCfg()); r.ExpectPosition(1);
            OrderSnapshot stuck = Stop(Side.Sell, 1, 95); stuck.Phase = OrderPhase.Pending; stuck.LastUpdateUtc = T0;
            Check(EvalLong(r, T0.AddSeconds(5), L(stuck)).Count == 0, "pending 5 s: ok");
            Check(Has(EvalLong(r, T0.AddSeconds(11), L(stuck)), IncidentType.StaleInFlightOrder), "pending 11 s: stale");
            r = new OrderStateReconciler(RCfg()); r.ExpectFlat();
            OrderSnapshot alien = Ord("Z9", OrderRole.Unknown, Side.Buy, OrderKind.Limit, 1, 90, 0);
            r.Evaluate(T0, 0, 0, 0, 0, 101, L(alien));
            Check(Has(r.Evaluate(T0.AddSeconds(3), 0, 0, 0, 0, 101, L(alien)), IncidentType.UnexpectedOrder), "unknown working order fires after grace");
            r = new OrderStateReconciler(RCfg()); r.ExpectFlat();
            OrderSnapshot rejEntry = Ord("E1", OrderRole.Entry, Side.Buy, OrderKind.Market, 1, 0, 0); rejEntry.Phase = OrderPhase.Rejected;
            Check(r.Evaluate(T0, 0, 0, 0, 0, 101, L(rejEntry)).Count == 0, "a rejected ENTRY is not an incident (nothing is at risk)");
        }

        private static void AccountMismatch()
        {
            OrderStateReconciler r = new OrderStateReconciler(RCfg());
            r.ExpectPosition(1);
            r.Evaluate(T0, 1, 1, 3, 100, 101, L(Stop(Side.Sell, 1, 95)));
            Check(Has(r.Evaluate(T0.AddSeconds(3), 1, 1, 3, 100, 101, L(Stop(Side.Sell, 1, 95))), IncidentType.AccountMismatch), "account holds more than the strategy: fires after grace");
            ReconcilerConfig c = RCfg(); c.CheckAccountPosition = false;
            r = new OrderStateReconciler(c); r.ExpectPosition(1);
            Check(r.Evaluate(T0.AddSeconds(9), 1, 1, 3, 100, 101, L(Stop(Side.Sell, 1, 95))).Count == 0, "check can be switched off");
            r = new OrderStateReconciler(RCfg()); r.ExpectPosition(1);
            Check(r.Evaluate(T0.AddSeconds(9), 1, 1, null, 100, 101, L(Stop(Side.Sell, 1, 95))).Count == 0, "unknown account position is skipped");
        }

        private static void ShortSide()
        {
            OrderStateReconciler r = new OrderStateReconciler(RCfg());
            r.ExpectPosition(-1);
            Check(r.Evaluate(T0, -1, -1, -1, 100, 99, L(Stop(Side.Buy, 1, 105), Tgt(Side.Buy, 1, 90))).Count == 0, "clean short bracket");
            r = new OrderStateReconciler(RCfg()); r.ExpectPosition(-1);
            Check(Has(r.Evaluate(T0, -1, -1, -1, 100, 99, L(Stop(Side.Buy, 1, 105), Tgt(Side.Buy, 1, 101))), IncidentType.InvertedTarget), "short target above entry fires");
            r = new OrderStateReconciler(RCfg()); r.ExpectPosition(-1);
            Check(Has(r.Evaluate(T0, -1, -1, -1, 100, 99, L(Stop(Side.Sell, 1, 105))), IncidentType.CorruptedStop), "sell stop on a short fires");
        }

        private static void Ledger()
        {
            FillLedger led = new FillLedger();
            led.OnExecution("a", Side.Buy, 1, 100);
            led.OnExecution("b", Side.Buy, 1, 102);
            Check(led.NetPosition == 2 && Math.Abs(led.AveragePrice - 101) < 1e-9, "average of two buys");
            led.OnExecution("c", Side.Sell, 1, 105);
            Check(led.NetPosition == 1 && Math.Abs(led.AveragePrice - 101) < 1e-9, "partial exit keeps the average");
            led.OnExecution("d", Side.Sell, 3, 104);
            Check(led.NetPosition == -2 && Math.Abs(led.AveragePrice - 104) < 1e-9, "reversal through flat takes the new price");
            led.OnExecution("e", Side.Buy, 2, 103);
            Check(led.NetPosition == 0 && led.AveragePrice == 0, "flat");
        }

        // ------------------------------------------------------------------ kill switch tests
        private static PropRulesConfig KCfg()
        {
            return new PropRulesConfig {
                StartBalance = 25000, MaxDrawdown = 1000, DrawdownType = DrawdownType.IntradayTrailing, ProfitTarget = 1500,
                DrawdownBuffer = 150, MaxContracts = 2, MaxTradesPerDay = 3,
                NoNewEntriesAfter = new TimeSpan(15, 0, 0), FlattenTime = new TimeSpan(15, 50, 0) };
        }
        private static readonly DateTime D1 = new DateTime(2026, 12, 1, 9, 0, 0);    // Tuesday 09:00 CT

        private static void IntradayTrailing()
        {
            PropRulesKillSwitch k = new PropRulesKillSwitch(KCfg());
            Check(k.OnEquity(D1, 25000, 0).IsOk && k.Floor == 24000, "starts at start - drawdown");
            k.OnEquity(D1.AddMinutes(1), 25000, 600);
            Check(k.Peak == 25600 && k.Floor == 24600, "floor trails the open-equity peak");
            k.OnEquity(D1.AddMinutes(2), 25000, 100);
            Check(k.Floor == 24600, "floor never moves down");
            KillDecision d = k.OnEquity(D1.AddMinutes(3), 25000, -260);
            Check(d.Action == KillAction.FlattenAndDisable && k.Disabled, "equity 24740 leaves 140 of room <= 150 buffer: flatten and disable");
        }

        private static void EodTrailing()
        {
            PropRulesConfig c = KCfg(); c.DrawdownType = DrawdownType.EodTrailing; c.StopWhenTargetReached = false;
            PropRulesKillSwitch k = new PropRulesKillSwitch(c);
            k.OnEquity(D1, 25000, 0);
            k.OnEquity(D1.AddHours(1), 25000, 900);
            Check(k.Floor == 24000, "open profit does not move an EOD floor");
            k.OnEquity(D1.AddHours(2), 25700, 0);
            Check(k.Floor == 24000, "realized profit does not move it intraday either");
            k.OnEquity(D1.AddHours(9), 25700, 0);      // 18:00 CT = next session
            Check(k.Floor == 24700 && k.DayStartBalance == 25700 && k.TradesToday == 0, "floor steps up at the session roll");
        }

        private static void StaticAndLock()
        {
            PropRulesConfig c = KCfg(); c.DrawdownType = DrawdownType.Static; c.StopWhenTargetReached = false;
            PropRulesKillSwitch k = new PropRulesKillSwitch(c);
            k.OnEquity(D1, 25000, 0); k.OnEquity(D1.AddMinutes(1), 26000, 500);
            Check(k.Floor == 24000, "static floor never moves");
            c = KCfg(); c.LockAtStartBalance = true; c.StopWhenTargetReached = false;
            k = new PropRulesKillSwitch(c);
            k.OnEquity(D1, 25000, 0); k.OnEquity(D1.AddMinutes(1), 25000, 1800);
            Check(k.Floor == 25000, "trailing floor locks at the start balance");
            c = KCfg(); c.LockAtStartBalance = true; c.LockOffset = 100; c.StopWhenTargetReached = false;
            k = new PropRulesKillSwitch(c);
            k.OnEquity(D1, 25000, 0); k.OnEquity(D1.AddMinutes(1), 25000, 1800);
            Check(k.Floor == 25100, "lock offset applied");
        }

        private static void BufferBeforeFloor()
        {
            PropRulesKillSwitch k = new PropRulesKillSwitch(KCfg());
            k.OnEquity(D1, 25000, 0);
            Check(k.OnEquity(D1.AddMinutes(1), 25000, -849).IsOk, "151 of room: still trading");
            KillDecision d = k.OnEquity(D1.AddMinutes(2), 25000, -850);
            Check(d.Action == KillAction.FlattenAndDisable && d.Reason.Contains("buffer"), "150 of room: buffer trips BEFORE the floor");
            PropRulesKillSwitch k2 = new PropRulesKillSwitch(KCfg());
            k2.OnEquity(D1, 25000, 0);
            Check(k2.OnEquity(D1.AddMinutes(1), 25000, -1200).Reason.Contains("BREACHED"), "a gap through the floor is reported as a breach");
        }

        private static void DailyLoss()
        {
            PropRulesConfig c = KCfg(); c.FirmDailyLossLimit = 500; c.DailyLossBuffer = 100;
            PropRulesKillSwitch k = new PropRulesKillSwitch(c);
            k.OnEquity(D1, 25000, 0);
            Check(k.OnEquity(D1.AddMinutes(1), 24800, -199).IsOk, "day -399: ok");
            KillDecision d = k.OnEquity(D1.AddMinutes(2), 24800, -200);
            Check(d.Action == KillAction.FlattenAndHaltDay && !k.Disabled, "day -400 = limit 500 - buffer 100: flatten, halt for the day only");
            Check(k.CheckEntry(D1.AddMinutes(3), 1, 0, 50).Action == KillAction.BlockEntries, "no entries for the rest of the day");
            Check(k.OnEquity(D1.AddHours(10), 24600, 0).IsOk, "next session trades again");
            c = KCfg(); c.DailyLossStop = 300;
            k = new PropRulesKillSwitch(c);
            k.OnEquity(D1, 25000, 0);
            Check(k.OnEquity(D1.AddMinutes(1), 24900, -200).Action == KillAction.FlattenAndHaltDay, "own daily stop");
        }

        private static void ProfitCapAndTarget()
        {
            PropRulesConfig c = KCfg(); c.DailyProfitCap = 375;
            PropRulesKillSwitch k = new PropRulesKillSwitch(c);
            k.OnEquity(D1, 25000, 0);
            Check(k.OnEquity(D1.AddMinutes(1), 25000, 500).IsOk, "open profit above the cap does not block by default");
            Check(k.OnEquity(D1.AddMinutes(2), 25380, 0).Action == KillAction.BlockEntries, "realized profit at the cap blocks new entries");
            Check(k.CheckEntry(D1.AddMinutes(3), 1, 0, 50).Action == KillAction.BlockEntries, "entry gate agrees");
            c = KCfg(); c.DailyProfitCap = 375; c.FlattenAtProfitCap = true;
            k = new PropRulesKillSwitch(c);
            k.OnEquity(D1, 25000, 0);
            Check(k.OnEquity(D1.AddMinutes(1), 25000, 380).Action == KillAction.FlattenAndHaltDay, "flatten-at-cap mode");
            k = new PropRulesKillSwitch(KCfg());
            k.OnEquity(D1, 25000, 0);
            KillDecision d = k.OnEquity(D1.AddMinutes(1), 26200, 300);
            Check(d.Action == KillAction.FlattenAndHaltDay && d.Reason.Contains("target"), "target reached: flatten and stop for the day");
        }

        private static void EntryGate()
        {
            PropRulesKillSwitch k = new PropRulesKillSwitch(KCfg());
            Check(k.CheckEntry(D1, 1, 0, 100).Action == KillAction.BlockEntries, "no entries before the first account update");
            k.OnEquity(D1, 25000, 0);
            Check(k.CheckEntry(D1, 1, 0, 100).IsOk, "normal entry allowed");
            Check(!k.CheckEntry(D1, 3, 0, 100).IsOk, "3 contracts > limit 2");
            Check(!k.CheckEntry(D1, 1, 2, 100).IsOk, "adding to a full position blocked");
            Check(!k.CheckEntry(D1, 1, -2, 100).IsOk, "same on the short side");
            Check(!k.CheckEntry(D1, 1, 0, 0).IsOk, "no stop risk = no trade");
            Check(!k.CheckEntry(D1, 0, 0, 100).IsOk, "zero quantity blocked");
            Check(!k.CheckEntry(D1, 1, 0, 850).IsOk, "stop risk 850 >= room 1000 - buffer 150");
            Check(k.CheckEntry(D1, 1, 0, 849).IsOk, "849 fits");
            k.OnEntrySubmitted(); k.OnEntrySubmitted(); k.OnEntrySubmitted();
            Check(!k.CheckEntry(D1, 1, 0, 100).IsOk, "max 3 trades per day");
            Check(!k.CheckEntry(new DateTime(2026, 12, 1, 15, 0, 0), 1, 0, 100).IsOk, "entry cutoff at 15:00");
            PropRulesConfig c = KCfg(); c.FirmDailyLossLimit = 500; c.DailyLossBuffer = 100;
            k = new PropRulesKillSwitch(c);
            k.OnEquity(D1, 25000, 0); k.OnEquity(D1.AddMinutes(1), 24750, 0);
            Check(!k.CheckEntry(D1.AddMinutes(2), 1, 0, 150).IsOk, "risk 150 would take the day to -400 = limit minus buffer");
            Check(k.CheckEntry(D1.AddMinutes(2), 1, 0, 149).IsOk, "149 fits");
        }

        private static void FlattenTimeAndRoll()
        {
            PropRulesKillSwitch k = new PropRulesKillSwitch(KCfg());
            k.OnEquity(D1, 25000, 0);
            Check(k.OnEquity(new DateTime(2026, 12, 1, 15, 0, 0), 25000, 50).Action == KillAction.BlockEntries, "15:00: entries blocked, position kept");
            Check(k.OnEquity(new DateTime(2026, 12, 1, 15, 50, 0), 25000, 50).Action == KillAction.FlattenAndHaltDay, "15:50: flatten");
            Check(k.OnEquity(new DateTime(2026, 12, 1, 15, 55, 0), 25050, 0).Action == KillAction.FlattenAndHaltDay, "stays halted until the session rolls");
            Check(k.OnEquity(new DateTime(2026, 12, 1, 17, 5, 0), 25050, 0).IsOk, "17:05 is a new session");
            Check(k.CurrentTradingDay == new DateTime(2026, 12, 2), "17:05 Tuesday belongs to Wednesday's trading day");
            PropRulesConfig c = KCfg();
            Check(c.SessionMinute(new TimeSpan(17, 0, 0)) == 0 && c.SessionMinute(new TimeSpan(8, 30, 0)) == 930 && c.SessionMinute(new TimeSpan(15, 50, 0)) == 1370, "session minutes");
            Check(k.OnEquity(new DateTime(2026, 12, 2, 2, 0, 0), 25050, 0).IsOk, "overnight (02:00) is before the cutoff, not after it");
        }

        private static void StickyDisable()
        {
            PropRulesKillSwitch k = new PropRulesKillSwitch(KCfg());
            k.OnEquity(D1, 25000, 0);
            k.Disable("reconciler incident: MissingStop");
            Check(k.OnEquity(D1.AddMinutes(1), 25000, 0).Action == KillAction.FlattenAndDisable, "disabled");
            Check(k.OnEquity(D1.AddDays(1), 25000, 0).Action == KillAction.FlattenAndDisable, "still disabled next day");
            Check(k.CheckEntry(D1.AddDays(1), 1, 0, 50).Action == KillAction.FlattenAndDisable, "no entries");
            k.ManualReset();
            Check(k.OnEquity(D1.AddDays(1).AddMinutes(1), 25000, 0).IsOk, "manual reset re-enables");
        }

        private static void Persistence()
        {
            PropRulesKillSwitch k = new PropRulesKillSwitch(KCfg());
            k.OnEquity(D1, 25000, 0); k.OnEquity(D1.AddMinutes(1), 25100, 500); k.OnEntrySubmitted();
            string saved = k.Serialize();
            PropRulesKillSwitch k2 = new PropRulesKillSwitch(KCfg());
            Check(k2.Restore(saved), "restore accepted");
            Check(k2.Peak == 25600 && k2.Floor == 24600 && k2.TradesToday == 1 && k2.CurrentTradingDay == k.CurrentTradingDay, "peak, floor and counters restored");
            Check(!k2.OnEquity(D1.AddMinutes(2), 25100, -400).IsOk, "restored floor is enforced (room 100 <= buffer)");
            PropRulesKillSwitch k3 = new PropRulesKillSwitch(KCfg());
            Check(!k3.Restore("garbage") && !k3.Restore("") && !k3.Restore("v1|1|2|3"), "bad text rejected");
            Check(!k3.Restore("v1|24000|25000|25000|25000|0|0|0|2026-12-01|1|"), "floor above peak rejected");
            Check(k3.Floor == 24000, "state untouched after a rejected restore");
            PropRulesKillSwitch k5 = new PropRulesKillSwitch(KCfg());
            Check(k5.SeedFloor(24650) && k5.Floor == 24650 && k5.Peak == 25650, "floor seeded from the firm's dashboard");
            Check(!k5.SeedFloor(24000) && k5.Floor == 24650, "seeding never lowers the floor");
            k5.OnEquity(D1, 25200, 0);
            Check(!k5.CheckEntry(D1, 1, 0, 400).IsOk && k5.CheckEntry(D1, 1, 0, 399).IsOk, "seeded floor limits entry risk (room 550 - buffer 150)");
            k.Disable("x|y");
            PropRulesKillSwitch k4 = new PropRulesKillSwitch(KCfg());
            Check(k4.Restore(k.Serialize()) && k4.Disabled, "disabled flag survives a restart");
        }

        private static void BadInputs()
        {
            PropRulesKillSwitch k = new PropRulesKillSwitch(KCfg());
            Check(k.OnEquity(D1, double.NaN, 0).Action == KillAction.FlattenAndDisable, "NaN balance disables");
            bool threw = false;
            try { PropRulesConfig c = KCfg(); c.DrawdownBuffer = 1000; new PropRulesKillSwitch(c); } catch (ArgumentException) { threw = true; }
            Check(threw, "buffer >= drawdown rejected");
            threw = false;
            try { PropRulesConfig c = KCfg(); c.MaxDrawdown = 0; new PropRulesKillSwitch(c); } catch (ArgumentException) { threw = true; }
            Check(threw, "zero drawdown rejected");
            threw = false;
            try { PropRulesConfig c = KCfg(); c.NoNewEntriesAfter = new TimeSpan(15, 55, 0); new PropRulesKillSwitch(c); } catch (ArgumentException) { threw = true; }
            Check(threw, "entry cutoff after flatten time rejected");
        }

        // ------------------------------------------------------------------ news / heartbeat / log
        private static void News()
        {
            NewsWindowBlocker n = new NewsWindowBlocker();
            n.Load(new string[] { "# comment", "", "2026-12-04T13:30:00Z,NFP,5,10", "2026-12-09T19:00:00Z,FOMC", "not-a-date,bad", "2026-12-10T13:30:00Z,CPI,x,5" });
            Check(n.Count == 2 && n.ParseErrors.Count == 2, "two events parsed, two bad lines reported");
            string why;
            DateTime nfp = new DateTime(2026, 12, 4, 13, 30, 0, DateTimeKind.Utc);
            Check(!n.EntriesBlocked(nfp.AddMinutes(-6), out why), "6 minutes before: open");
            Check(n.EntriesBlocked(nfp.AddMinutes(-5), out why) && why.Contains("NFP"), "5 minutes before: blocked");
            Check(n.EntriesBlocked(nfp.AddMinutes(9), out why), "9 minutes after: blocked");
            Check(!n.EntriesBlocked(nfp.AddMinutes(10), out why), "10 minutes after: open");
            DateTime fomc = new DateTime(2026, 12, 9, 19, 0, 0, DateTimeKind.Utc);
            Check(n.EntriesBlocked(fomc.AddMinutes(4), out why) && !n.EntriesBlocked(fomc.AddMinutes(5), out why), "default window of 5 minutes");
            Check(!n.ShouldFlatten(nfp, out why), "flatten off by default");
            n.FlattenInsideWindow = true;
            Check(n.ShouldFlatten(nfp, out why) && !n.ShouldFlatten(nfp.AddHours(1), out why), "flatten inside the window when enabled");
            Check(Math.Abs(n.MinutesToNextWindow(nfp.AddMinutes(-65)) - 60) < 1e-9, "minutes to next window");
            DateTime later = new DateTime(2027, 1, 1, 0, 0, 0, DateTimeKind.Utc);
            Check(n.IsStale(later) && !n.IsStale(nfp), "stale once every event is past");
            n.ParseErrors.Clear();
            Check(!n.EntriesBlocked(later, out why), "stale calendar does not block by default");
            n.FailClosedWhenStale = true;
            Check(n.EntriesBlocked(later, out why), "stale calendar blocks when fail-closed");
            NewsWindowBlocker empty = new NewsWindowBlocker(); empty.FailClosedWhenStale = true; empty.Load(new string[0]);
            Check(empty.EntriesBlocked(nfp, out why), "empty calendar blocks when fail-closed");
        }

        private static void HeartbeatAndLog()
        {
            string dir = Path.Combine(Path.GetTempPath(), "pk_tests_" + Guid.NewGuid().ToString("N"));
            try
            {
                Heartbeat hb = new Heartbeat(Path.Combine(dir, "hb", "heartbeat.txt"));
                DateTime t = new DateTime(2026, 12, 1, 15, 0, 0, DateTimeKind.Utc);
                Check(hb.IsDataStale(t), "no data yet = stale");
                hb.OnMarketData(t);
                Check(!hb.IsDataStale(t.AddSeconds(30)) && hb.IsDataStale(t.AddSeconds(31)), "stale after 30 s without data");
                Check(hb.Beat(t, "flat ok") && !hb.Beat(t.AddSeconds(5), "x") && hb.Beat(t.AddSeconds(15), "flat ok"), "writes every 15 s");
                Check(File.ReadAllText(Path.Combine(dir, "hb", "heartbeat.txt")).Contains("flat ok"), "heartbeat file written");
                FileLog log = new FileLog(Path.Combine(dir, "logs"), "pk");
                log.Write(PkLevel.Incident, "line one\nline two");
                string[] files = Directory.GetFiles(Path.Combine(dir, "logs"));
                Check(files.Length == 1 && File.ReadAllLines(files[0]).Length == 1, "one line per entry, newlines flattened");
                FileLog bad = new FileLog("Z:\\definitely\\not\\here<>", "pk");
                bad.Write(PkLevel.Error, "x");
                Check(bad.WriteFailures == 1, "log failure is counted, not thrown");
                TelegramAlertSink tg = new TelegramAlertSink("test");
                tg.Send(PkLevel.Info, "not sent without a token");
                Check(tg.IsConfigured || tg.Sent == 0, "telegram is a no-op when not configured");
            }
            finally { try { Directory.Delete(dir, true); } catch (Exception) { } }
        }
    }
}
