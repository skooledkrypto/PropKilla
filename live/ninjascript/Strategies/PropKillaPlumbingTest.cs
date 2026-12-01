// PropKilla - plumbing test strategy. SIM / PLAYBACK ACCOUNTS ONLY.
//
// It has no trading logic worth the name: every N bars it enters 1 contract in alternating directions with
// a fixed bracket. Its only purpose is to exercise the base class (brackets, reconciler, kill switch,
// alerts, state files) on the Sim101 or Playback101 account. It refuses to trade on any other account.
#region Using declarations
using System;
using System.ComponentModel.DataAnnotations;
using NinjaTrader.NinjaScript;
#endregion

namespace NinjaTrader.NinjaScript.Strategies
{
    public class PropKillaPlumbingTest : PropKillaStrategyBase
    {
        private int lastEntryBar = -1;
        private int nextDirection = 1;
        private bool refused;

        protected override void OnStateChange()
        {
            base.OnStateChange();
            if (State == State.SetDefaults)
            {
                Name = "PropKillaPlumbingTest";
                Description = "PropKilla plumbing test - SIM ONLY. Not a strategy.";
                EveryNBars = 10; StopTicks = 40; TargetTicks = 40;
            }
        }

        protected override void OnStrategyBar()
        {
            string acct = Account != null ? Account.Name : "";
            bool simulated = acct.StartsWith("Sim", StringComparison.OrdinalIgnoreCase) || acct.StartsWith("Playback", StringComparison.OrdinalIgnoreCase)
                             || acct.StartsWith("Backtest", StringComparison.OrdinalIgnoreCase);
            if (!simulated)
            {
                if (!refused) { refused = true; Print(Name + ": refusing to trade on account '" + acct + "'. This test strategy only runs on Sim / Playback accounts."); }
                return;
            }
            if (!IsIdle || (lastEntryBar >= 0 && CurrentBar - lastEntryBar < EveryNBars)) return;
            if (TryEnterTicks(nextDirection, 1, StopTicks, TargetTicks))
            {
                lastEntryBar = CurrentBar;
                nextDirection = -nextDirection;
            }
        }

        #region Properties
        [NinjaScriptProperty, Range(2, 10000), Display(Name = "Enter every N bars", GroupName = "Plumbing test", Order = 1)]
        public int EveryNBars { get; set; }
        [NinjaScriptProperty, Range(1, 100000), Display(Name = "Stop (ticks)", GroupName = "Plumbing test", Order = 2)]
        public double StopTicks { get; set; }
        [NinjaScriptProperty, Range(1, 100000), Display(Name = "Target (ticks)", GroupName = "Plumbing test", Order = 3)]
        public double TargetTicks { get; set; }
        #endregion
    }
}
