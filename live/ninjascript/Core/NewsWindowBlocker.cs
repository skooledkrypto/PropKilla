// PropKilla - news-window blocker (pure logic, no NinjaTrader dependencies, unit-testable).
// Events come from a CSV the operator maintains: one event per line,
//   2026-12-04T13:30:00Z,Non-Farm Payrolls,5,5
// = UTC time, label, minutes blocked before, minutes blocked after. Lines starting with # are comments.
using System;
using System.Collections.Generic;
using System.Globalization;

namespace PropKilla.Core
{
    public class NewsEvent
    {
        public DateTime TimeUtc;
        public string Label;
        public int MinutesBefore;
        public int MinutesAfter;
        public DateTime BlockStartUtc { get { return TimeUtc.AddMinutes(-MinutesBefore); } }
        public DateTime BlockEndUtc { get { return TimeUtc.AddMinutes(MinutesAfter); } }
    }

    public class NewsWindowBlocker
    {
        private readonly List<NewsEvent> events = new List<NewsEvent>();
        public readonly List<string> ParseErrors = new List<string>();

        /// <summary>true: with no usable calendar (empty, or every event is in the past) entries are blocked.</summary>
        public bool FailClosedWhenStale;
        /// <summary>true: an open position is flattened when a window starts; false: only new entries are blocked.</summary>
        public bool FlattenInsideWindow;
        public int DefaultMinutesBefore = 5;
        public int DefaultMinutesAfter = 5;

        public int Count { get { return events.Count; } }
        public IList<NewsEvent> Events { get { return events; } }

        public void Load(IEnumerable<string> lines)
        {
            events.Clear();
            ParseErrors.Clear();
            int n = 0;
            foreach (string raw in lines)
            {
                n++;
                string line = (raw ?? "").Trim();
                if (line.Length == 0 || line.StartsWith("#")) continue;
                string[] p = line.Split(',');
                DateTime t;
                if (!DateTime.TryParse(p[0].Trim(), CultureInfo.InvariantCulture,
                        DateTimeStyles.AssumeUniversal | DateTimeStyles.AdjustToUniversal, out t))
                { ParseErrors.Add("line " + n + ": bad time '" + p[0] + "'"); continue; }
                NewsEvent e = new NewsEvent { TimeUtc = t, Label = p.Length > 1 ? p[1].Trim() : "event",
                                              MinutesBefore = DefaultMinutesBefore, MinutesAfter = DefaultMinutesAfter };
                int v;
                if (p.Length > 2 && p[2].Trim().Length > 0)
                { if (int.TryParse(p[2].Trim(), out v) && v >= 0) e.MinutesBefore = v; else { ParseErrors.Add("line " + n + ": bad minutes-before"); continue; } }
                if (p.Length > 3 && p[3].Trim().Length > 0)
                { if (int.TryParse(p[3].Trim(), out v) && v >= 0) e.MinutesAfter = v; else { ParseErrors.Add("line " + n + ": bad minutes-after"); continue; } }
                events.Add(e);
            }
            events.Sort(delegate (NewsEvent a, NewsEvent b) { return a.TimeUtc.CompareTo(b.TimeUtc); });
        }

        /// <summary>The event whose window contains nowUtc, or null.</summary>
        public NewsEvent ActiveEvent(DateTime nowUtc)
        {
            foreach (NewsEvent e in events)
                if (nowUtc >= e.BlockStartUtc && nowUtc < e.BlockEndUtc) return e;
            return null;
        }

        public bool IsStale(DateTime nowUtc)
        {
            return events.Count == 0 || events[events.Count - 1].BlockEndUtc <= nowUtc;
        }

        /// <summary>Should new entries be blocked right now?</summary>
        public bool EntriesBlocked(DateTime nowUtc, out string reason)
        {
            if (ParseErrors.Count > 0 && FailClosedWhenStale) { reason = "news calendar has " + ParseErrors.Count + " unreadable line(s)"; return true; }
            NewsEvent e = ActiveEvent(nowUtc);
            if (e != null) { reason = "news window: " + e.Label + " at " + e.TimeUtc.ToString("HH:mm", CultureInfo.InvariantCulture) + " UTC"; return true; }
            if (FailClosedWhenStale && IsStale(nowUtc)) { reason = "news calendar is empty or out of date"; return true; }
            reason = "";
            return false;
        }

        /// <summary>Should an open position be flattened right now?</summary>
        public bool ShouldFlatten(DateTime nowUtc, out string reason)
        {
            reason = "";
            if (!FlattenInsideWindow) return false;
            NewsEvent e = ActiveEvent(nowUtc);
            if (e == null) return false;
            reason = "flatten for news: " + e.Label;
            return true;
        }

        /// <summary>Minutes until the next window starts (double.MaxValue if none).</summary>
        public double MinutesToNextWindow(DateTime nowUtc)
        {
            foreach (NewsEvent e in events)
                if (e.BlockStartUtc > nowUtc) return (e.BlockStartUtc - nowUtc).TotalMinutes;
            return double.MaxValue;
        }
    }
}
