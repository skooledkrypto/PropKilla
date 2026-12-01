// PropKilla - prop-rules kill switch (pure logic, no NinjaTrader dependencies, unit-testable).
// Mirrors risk/rules.py. Acts BEFORE a firm limit is hit: every limit has a buffer.
// All money values are account currency (USD). All times are exchange time (America/Chicago).
using System;
using System.Collections.Generic;
using System.Globalization;

namespace PropKilla.Core
{
    public enum DrawdownType { Static, EodTrailing, IntradayTrailing }

    public enum KillAction
    {
        None = 0,
        BlockEntries = 1,        // keep managing the open position, take no new trades
        FlattenAndHaltDay = 2,   // flatten now, no more trades until the next session
        FlattenAndDisable = 3    // flatten now and stay off until a human re-enables
    }

    public class KillDecision
    {
        public KillAction Action;
        public string Reason;
        public KillDecision(KillAction action, string reason) { Action = action; Reason = reason; }
        public static readonly KillDecision Ok = new KillDecision(KillAction.None, "");
        public bool IsOk { get { return Action == KillAction.None; } }
    }

    /// <summary>Every value is supplied by the strategy's properties. Nothing here is a decision.</summary>
    public class PropRulesConfig
    {
        public double StartBalance;
        public double MaxDrawdown;
        public DrawdownType DrawdownType = DrawdownType.IntradayTrailing;
        public bool LockAtStartBalance;          // floor stops rising at StartBalance + LockOffset
        public double LockOffset;
        public double ProfitTarget;              // 0 = none
        public bool StopWhenTargetReached = true;
        public double FirmDailyLossLimit;        // 0 = none (firm rule)
        public double DrawdownBuffer;            // flatten when room to the floor <= this
        public double DailyLossBuffer;           // flatten this far before the firm's daily loss limit
        public double DailyLossStop;             // 0 = none (the bot's own daily stop)
        public double DailyProfitCap;            // 0 = none (consistency rule protection)
        public bool FlattenAtProfitCap;          // true: flatten when open equity reaches the cap; false: block entries once realized
        public int MaxTradesPerDay;              // 0 = none
        public int MaxContracts;                 // 0 = none
        public TimeSpan NoNewEntriesAfter = new TimeSpan(15, 0, 0);
        public TimeSpan FlattenTime = new TimeSpan(15, 50, 0);
        public TimeSpan SessionOpen = new TimeSpan(17, 0, 0);

        public void Validate()
        {
            if (StartBalance <= 0) throw new ArgumentException("StartBalance must be > 0");
            if (MaxDrawdown <= 0) throw new ArgumentException("MaxDrawdown must be > 0");
            if (DrawdownBuffer < 0 || DrawdownBuffer >= MaxDrawdown) throw new ArgumentException("DrawdownBuffer must be in [0, MaxDrawdown)");
            if (FirmDailyLossLimit > 0 && DailyLossBuffer >= FirmDailyLossLimit) throw new ArgumentException("DailyLossBuffer must be below FirmDailyLossLimit");
            if (SessionMinute(NoNewEntriesAfter) > SessionMinute(FlattenTime)) throw new ArgumentException("NoNewEntriesAfter must not be later than FlattenTime");
        }

        /// <summary>Minutes since the session open (17:00 CT -> 0, 08:30 -> 930, 15:50 -> 1370).</summary>
        public int SessionMinute(TimeSpan timeOfDay)
        {
            int m = (int)Math.Floor(timeOfDay.TotalMinutes) - (int)SessionOpen.TotalMinutes;
            return ((m % 1440) + 1440) % 1440;
        }

        /// <summary>Trading day a timestamp belongs to (a session opening at 17:00 belongs to the next date).</summary>
        public DateTime TradingDay(DateTime exchangeTime)
        {
            return exchangeTime.Add(TimeSpan.FromHours(24) - SessionOpen).Date;
        }
    }

    public class PropRulesKillSwitch
    {
        private readonly PropRulesConfig cfg;

        public double Peak { get; private set; }
        public double Floor { get; private set; }
        public double DayStartBalance { get; private set; }
        public double LastBalance { get; private set; }
        public double LastEquity { get; private set; }
        public int TradesToday { get; private set; }
        public bool HaltedForDay { get; private set; }
        public bool Disabled { get; private set; }
        public string HaltReason { get; private set; }
        public DateTime CurrentTradingDay { get; private set; }
        public bool Initialized { get; private set; }

        public PropRulesKillSwitch(PropRulesConfig config)
        {
            config.Validate();
            cfg = config;
            Peak = cfg.StartBalance;
            Floor = cfg.StartBalance - cfg.MaxDrawdown;
            DayStartBalance = cfg.StartBalance;
            LastBalance = cfg.StartBalance;
            LastEquity = cfg.StartBalance;
            HaltReason = "";
        }

        public double Room { get { return LastEquity - Floor; } }
        public double DayPnl { get { return LastEquity - DayStartBalance; } }
        public double DayRealized { get { return LastBalance - DayStartBalance; } }

        private double FloorForPeak(double peak)
        {
            double f = peak - cfg.MaxDrawdown;
            if (cfg.LockAtStartBalance && f > cfg.StartBalance + cfg.LockOffset) f = cfg.StartBalance + cfg.LockOffset;
            return f;
        }

        private void RaisePeak(double equity)
        {
            if (equity > Peak)
            {
                Peak = equity;
                double f = FloorForPeak(equity);
                if (f > Floor) Floor = f;   // the floor never moves down
            }
        }

        /// <summary>Roll the trading day if needed. Returns true when a new session started.</summary>
        private bool RollDay(DateTime exchangeTime)
        {
            DateTime day = cfg.TradingDay(exchangeTime);
            if (Initialized && day == CurrentTradingDay) return false;
            if (Initialized && cfg.DrawdownType == DrawdownType.EodTrailing) RaisePeak(LastBalance);
            CurrentTradingDay = day;
            DayStartBalance = LastBalance;
            TradesToday = 0;
            HaltedForDay = false;
            if (!Disabled) HaltReason = "";
            Initialized = true;
            return true;
        }

        /// <summary>
        /// Feed the latest account numbers. balance = closed (realized) balance, unrealized = open P&amp;L.
        /// Call on every price change while in a position, and at least once per bar when flat.
        /// </summary>
        public KillDecision OnEquity(DateTime exchangeTime, double balance, double unrealized)
        {
            if (double.IsNaN(balance) || double.IsInfinity(balance) || double.IsNaN(unrealized) || double.IsInfinity(unrealized))
                return Halt(KillAction.FlattenAndDisable, "account values are not numbers (balance/unrealized)");
            if (!Initialized) { LastBalance = balance; }
            bool newDay = RollDay(exchangeTime);
            if (newDay && cfg.DrawdownType == DrawdownType.EodTrailing) { /* floor already updated from last close */ }
            LastBalance = balance;
            if (newDay) DayStartBalance = balance;
            double equity = balance + unrealized;
            LastEquity = equity;
            if (cfg.DrawdownType == DrawdownType.IntradayTrailing) RaisePeak(equity);

            if (Disabled) return new KillDecision(KillAction.FlattenAndDisable, HaltReason);

            double room = equity - Floor;
            if (room <= 0)
                return Halt(KillAction.FlattenAndDisable, Fmt("DRAWDOWN FLOOR BREACHED: equity {0:F2} <= floor {1:F2}", equity, Floor));
            if (room <= cfg.DrawdownBuffer)
                return Halt(KillAction.FlattenAndDisable, Fmt("drawdown buffer hit: room {0:F2} <= buffer {1:F2} (floor {2:F2})", room, cfg.DrawdownBuffer, Floor));

            double dayPnl = equity - DayStartBalance;
            if (cfg.FirmDailyLossLimit > 0 && dayPnl <= -(cfg.FirmDailyLossLimit - cfg.DailyLossBuffer))
                return Halt(KillAction.FlattenAndHaltDay, Fmt("firm daily loss limit approached: day P&L {0:F2}, limit {1:F2}, buffer {2:F2}", dayPnl, cfg.FirmDailyLossLimit, cfg.DailyLossBuffer));
            if (cfg.DailyLossStop > 0 && dayPnl <= -cfg.DailyLossStop)
                return Halt(KillAction.FlattenAndHaltDay, Fmt("daily loss stop: day P&L {0:F2} <= -{1:F2}", dayPnl, cfg.DailyLossStop));

            if (cfg.ProfitTarget > 0 && cfg.StopWhenTargetReached && equity - cfg.StartBalance >= cfg.ProfitTarget)
                return Halt(KillAction.FlattenAndHaltDay, Fmt("profit target reached: {0:F2} >= {1:F2}. Check consistency and minimum days before trading on", equity - cfg.StartBalance, cfg.ProfitTarget));

            if (cfg.DailyProfitCap > 0)
            {
                if (cfg.FlattenAtProfitCap && dayPnl >= cfg.DailyProfitCap)
                    return Halt(KillAction.FlattenAndHaltDay, Fmt("daily profit cap: day P&L {0:F2} >= {1:F2}", dayPnl, cfg.DailyProfitCap));
                if (balance - DayStartBalance >= cfg.DailyProfitCap)
                    return new KillDecision(KillAction.BlockEntries, Fmt("daily profit cap reached (realized {0:F2})", balance - DayStartBalance));
            }

            int sm = cfg.SessionMinute(exchangeTime.TimeOfDay);
            if (sm >= cfg.SessionMinute(cfg.FlattenTime))
                return Halt(KillAction.FlattenAndHaltDay, "flatten time reached (" + cfg.FlattenTime + ")");
            if (HaltedForDay) return new KillDecision(KillAction.FlattenAndHaltDay, HaltReason);
            if (sm >= cfg.SessionMinute(cfg.NoNewEntriesAfter))
                return new KillDecision(KillAction.BlockEntries, "past the entry cutoff (" + cfg.NoNewEntriesAfter + ")");
            return KillDecision.Ok;
        }

        /// <summary>
        /// Gate for a new entry. stopRiskDollars = loss if the protective stop is hit (including expected
        /// slippage and commission), for the whole order. Call OnEquity first so the numbers are current.
        /// </summary>
        public KillDecision CheckEntry(DateTime exchangeTime, int quantity, int currentPositionQty, double stopRiskDollars)
        {
            if (!Initialized) return new KillDecision(KillAction.BlockEntries, "kill switch has no account data yet");
            if (Disabled) return new KillDecision(KillAction.FlattenAndDisable, HaltReason);
            if (cfg.TradingDay(exchangeTime) != CurrentTradingDay) return new KillDecision(KillAction.BlockEntries, "new session: waiting for an account update");
            if (HaltedForDay) return new KillDecision(KillAction.BlockEntries, "halted for the day: " + HaltReason);
            if (quantity <= 0) return new KillDecision(KillAction.BlockEntries, "quantity must be positive");
            if (cfg.MaxContracts > 0 && Math.Abs(currentPositionQty) + quantity > cfg.MaxContracts)
                return new KillDecision(KillAction.BlockEntries, Fmt("contract limit: {0} + {1} > {2}", Math.Abs(currentPositionQty), quantity, cfg.MaxContracts));
            if (cfg.MaxTradesPerDay > 0 && TradesToday >= cfg.MaxTradesPerDay)
                return new KillDecision(KillAction.BlockEntries, Fmt("max trades per day reached ({0})", cfg.MaxTradesPerDay));
            if (!(stopRiskDollars > 0) || double.IsInfinity(stopRiskDollars))
                return new KillDecision(KillAction.BlockEntries, "entry has no valid stop risk; every trade needs a protective stop");
            int sm = cfg.SessionMinute(exchangeTime.TimeOfDay);
            if (sm >= cfg.SessionMinute(cfg.NoNewEntriesAfter))
                return new KillDecision(KillAction.BlockEntries, "past the entry cutoff (" + cfg.NoNewEntriesAfter + ")");
            double usable = Room - cfg.DrawdownBuffer;
            if (stopRiskDollars >= usable)
                return new KillDecision(KillAction.BlockEntries, Fmt("stop risk {0:F2} does not fit in drawdown room {1:F2} (after buffer {2:F2})", stopRiskDollars, usable, cfg.DrawdownBuffer));
            if (cfg.FirmDailyLossLimit > 0 && stopRiskDollars >= (cfg.FirmDailyLossLimit - cfg.DailyLossBuffer) + DayPnl)
                return new KillDecision(KillAction.BlockEntries, Fmt("stop risk {0:F2} does not fit under the firm daily loss limit (day P&L {1:F2})", stopRiskDollars, DayPnl));
            if (cfg.DailyLossStop > 0 && stopRiskDollars > cfg.DailyLossStop + DayPnl)
                return new KillDecision(KillAction.BlockEntries, Fmt("stop risk {0:F2} does not fit under the daily loss stop (day P&L {1:F2})", stopRiskDollars, DayPnl));
            if (cfg.DailyProfitCap > 0 && DayRealized >= cfg.DailyProfitCap)
                return new KillDecision(KillAction.BlockEntries, "daily profit cap reached");
            return KillDecision.Ok;
        }

        /// <summary>
        /// Start from a floor the firm already reports (an account that is part-way through an evaluation).
        /// Only ever raises the floor. Without this, a strategy attached mid-evaluation would compute the
        /// floor from StartBalance and could believe it has more room than the firm allows.
        /// </summary>
        public bool SeedFloor(double knownFloor)
        {
            if (double.IsNaN(knownFloor) || knownFloor <= Floor) return false;
            double max = cfg.LockAtStartBalance ? cfg.StartBalance + cfg.LockOffset : double.MaxValue;
            Floor = Math.Min(knownFloor, max);
            if (Floor + cfg.MaxDrawdown > Peak) Peak = Floor + cfg.MaxDrawdown;
            return true;
        }

        /// <summary>Count a trade (call when an entry order is submitted).</summary>
        public void OnEntrySubmitted() { TradesToday++; }

        /// <summary>External halt, e.g. from the reconciler.</summary>
        public KillDecision Disable(string reason) { return Halt(KillAction.FlattenAndDisable, reason); }

        /// <summary>Human re-enable after an incident has been reviewed.</summary>
        public void ManualReset() { Disabled = false; HaltedForDay = false; HaltReason = ""; }

        private KillDecision Halt(KillAction action, string reason)
        {
            if (action == KillAction.FlattenAndDisable) Disabled = true;
            if (!HaltedForDay || action == KillAction.FlattenAndDisable) HaltReason = reason;
            HaltedForDay = true;
            return new KillDecision(action, HaltReason);
        }

        private static string Fmt(string format, params object[] args)
        {
            return string.Format(CultureInfo.InvariantCulture, format, args);
        }

        // ---- persistence: the floor and day state must survive a strategy or platform restart
        public string Serialize()
        {
            return string.Join("|", new string[] {
                "v1", Peak.ToString("R", CultureInfo.InvariantCulture), Floor.ToString("R", CultureInfo.InvariantCulture),
                DayStartBalance.ToString("R", CultureInfo.InvariantCulture), LastBalance.ToString("R", CultureInfo.InvariantCulture),
                TradesToday.ToString(CultureInfo.InvariantCulture), HaltedForDay ? "1" : "0", Disabled ? "1" : "0",
                CurrentTradingDay.ToString("yyyy-MM-dd", CultureInfo.InvariantCulture), Initialized ? "1" : "0",
                (HaltReason ?? "").Replace("|", "/").Replace("\n", " ") });
        }

        /// <summary>Restore saved state. Returns false (and changes nothing) if the text is not valid.</summary>
        public bool Restore(string text)
        {
            if (string.IsNullOrEmpty(text)) return false;
            string[] p = text.Trim().Split('|');
            if (p.Length < 11 || p[0] != "v1") return false;
            double peak, floor, dayStart, lastBal; int trades; DateTime day;
            CultureInfo ci = CultureInfo.InvariantCulture;
            if (!double.TryParse(p[1], NumberStyles.Float, ci, out peak) || !double.TryParse(p[2], NumberStyles.Float, ci, out floor)
                || !double.TryParse(p[3], NumberStyles.Float, ci, out dayStart) || !double.TryParse(p[4], NumberStyles.Float, ci, out lastBal)
                || !int.TryParse(p[5], NumberStyles.Integer, ci, out trades)
                || !DateTime.TryParseExact(p[8], "yyyy-MM-dd", ci, DateTimeStyles.None, out day)) return false;
            if (floor > peak || peak < cfg.StartBalance - 1e-6) return false;
            Peak = peak; Floor = Math.Max(floor, cfg.StartBalance - cfg.MaxDrawdown); DayStartBalance = dayStart; LastBalance = lastBal;
            LastEquity = lastBal; TradesToday = trades; HaltedForDay = p[6] == "1"; Disabled = p[7] == "1";
            CurrentTradingDay = day; Initialized = p[9] == "1"; HaltReason = p[10];
            return true;
        }
    }
}
