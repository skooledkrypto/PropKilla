// PropKilla - opening range breakout, C# port of research/strategies/library.py (OpeningRangeBreakout).
//
// TEST SUBJECT, NOT A RECOMMENDATION. It exists so the parity checker can compare NinjaTrader's Strategy
// Analyzer with the Python backtest on the same logic. Every parameter is a PLACEHOLDER - Connor decides.
// Run it on 1-minute bars to match the Python default (config/research.yaml: bar_minutes).
#region Using declarations
using System;
using System.ComponentModel.DataAnnotations;
using NinjaTrader.NinjaScript;
#endregion

namespace NinjaTrader.NinjaScript.Strategies
{
    public class PropKillaOrb : PropKillaStrategyBase
    {
        private double rangeHigh, rangeLow;
        private DateTime rangeDay = DateTime.MinValue;
        private int tradesToday;

        protected override void OnStateChange()
        {
            base.OnStateChange();
            if (State == State.SetDefaults)
            {
                Name = "PropKillaOrb";
                Description = "PropKilla ORB - pipeline test subject, not a recommendation.";
                RthStart = "08:30"; EntryEnd = "11:00"; RangeMinutes = 15; BreakoutBufferTicks = 2;
                MinStopTicks = 20; MaxStopTicks = 200; RewardRisk = 1.5; Quantity = 1; MaxOrbTradesPerDay = 1;
            }
        }

        protected override void OnStrategyBar()
        {
            // Python stamps bars at their OPEN; NinjaTrader stamps them at their CLOSE. Shift back one bar period.
            DateTime barOpen = ExchangeNow.AddMinutes(-BarsPeriod.Value);
            TimeSpan t = barOpen.TimeOfDay;
            TimeSpan rth = TimeSpan.Parse(RthStart), end = TimeSpan.Parse(EntryEnd);
            if (barOpen.Date != rangeDay) { rangeDay = barOpen.Date; rangeHigh = double.MinValue; rangeLow = double.MaxValue; tradesToday = 0; }
            if (t < rth) return;
            if (t < rth.Add(TimeSpan.FromMinutes(RangeMinutes)))
            {
                rangeHigh = Math.Max(rangeHigh, High[0]);
                rangeLow = Math.Min(rangeLow, Low[0]);
                return;
            }
            if (t >= end || rangeHigh == double.MinValue || tradesToday >= MaxOrbTradesPerDay || !IsIdle) return;
            double buffer = BreakoutBufferTicks * TickSize;
            int direction = Close[0] > rangeHigh + buffer ? 1 : Close[0] < rangeLow - buffer ? -1 : 0;
            if (direction == 0) return;
            double far = direction > 0 ? rangeLow : rangeHigh;
            double stopTicks = Math.Min(Math.Max(Math.Abs(Close[0] - far) / TickSize, MinStopTicks), MaxStopTicks);
            if (TryEnterTicks(direction, Quantity, stopTicks, stopTicks * RewardRisk)) tradesToday++;
        }

        #region Properties
        [NinjaScriptProperty, Display(Name = "RTH start (HH:mm Central)", GroupName = "ORB (test subject)", Order = 1)]
        public string RthStart { get; set; }
        [NinjaScriptProperty, Display(Name = "Entry end (HH:mm Central)", GroupName = "ORB (test subject)", Order = 2)]
        public string EntryEnd { get; set; }
        [NinjaScriptProperty, Range(1, 240), Display(Name = "Range minutes", GroupName = "ORB (test subject)", Order = 3)]
        public int RangeMinutes { get; set; }
        [NinjaScriptProperty, Range(0, 1000), Display(Name = "Breakout buffer (ticks)", GroupName = "ORB (test subject)", Order = 4)]
        public double BreakoutBufferTicks { get; set; }
        [NinjaScriptProperty, Range(1, 100000), Display(Name = "Min stop (ticks)", GroupName = "ORB (test subject)", Order = 5)]
        public double MinStopTicks { get; set; }
        [NinjaScriptProperty, Range(1, 100000), Display(Name = "Max stop (ticks)", GroupName = "ORB (test subject)", Order = 6)]
        public double MaxStopTicks { get; set; }
        [NinjaScriptProperty, Range(0.1, 100), Display(Name = "Reward : risk", GroupName = "ORB (test subject)", Order = 7)]
        public double RewardRisk { get; set; }
        [NinjaScriptProperty, Range(1, 1000), Display(Name = "Quantity", GroupName = "ORB (test subject)", Order = 8)]
        public int Quantity { get; set; }
        [NinjaScriptProperty, Range(1, 100), Display(Name = "Max ORB trades per day", GroupName = "ORB (test subject)", Order = 9)]
        public int MaxOrbTradesPerDay { get; set; }
        #endregion
    }
}
