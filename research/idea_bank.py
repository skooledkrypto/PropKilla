"""Writes research/IDEA_BANK.md from the menu in research/compose.py and the rules in the run config.

    uv run python -m research.idea_bank

The idea bank is the pre-registration: it is written and committed BEFORE any strategy is run on real data.
Rationales are written here; rules, parameters and grids are read from the code that will run them, so the
document cannot drift from what is tested.
"""
from __future__ import annotations

from config.loader import ROOT, load_yaml
from research import compose as cp

# setup -> (family, source of the idea, why an edge could exist, rule in plain words)
SETUPS = {
    "orb": ("Opening range breakout", "classic; day-trader-skill (Time Machine ORB)",
            "Overnight orders and news are absorbed in the first minutes; a close outside that range can mark the day's direction.",
            "After the first `range_min` minutes of the regular session, enter in the direction of the first 1-minute close outside that range."),
    "orb_fade": ("Opening range failed breakout", "classic",
                 "Breakouts that fail trap late entrants, whose exits push price back through the range.",
                 "After the opening range is set: a close outside it followed by a close back inside. Enter against the failed break."),
    "vwap_rev": ("VWAP reversion", "classic; Vibe-Trading alpha101 #41 (price vs VWAP)",
                 "Institutions benchmark to VWAP, so stretched prices attract opposing flow.",
                 "From 30 minutes into the session: when the close is `z` standard deviations from session VWAP, enter toward VWAP."),
    "vwap_pullback": ("VWAP trend pullback", "classic",
                      "On trend days VWAP acts as the level where trend participants add.",
                      "If the first `trend_min` minutes moved at least 0.10 ADR from the open, enter with that move on the first bar that touches VWAP and closes back on the trend side."),
    "gap_fade": ("Overnight gap fade", "classic overnight/gap behaviour",
                 "Small overnight gaps often fill as the cash session reprices overnight moves made on thin volume.",
                 "If the session opens at least `gap` ADR from the prior session close, enter toward the prior close on the first bar."),
    "gap_go": ("Overnight gap continuation", "classic overnight/gap behaviour",
               "Large gaps can reflect real information that the cash session keeps pricing in.",
               "Same gap test as the fade, entered in the direction of the gap. (The mirror image of gap_fade; both count as trials.)"),
    "pdh_break": ("Prior-day high/low breakout", "classic prior-day level reaction",
                  "Yesterday's extremes are visible to everyone; a break can trigger stops and momentum.",
                  "If the session opened inside yesterday's range: enter with the first close above yesterday's high or below its low."),
    "pdh_fade": ("Prior-day high/low rejection", "classic prior-day level reaction",
                 "Failed probes of yesterday's extremes show the level is defended.",
                 "A close beyond yesterday's high or low followed by a close back inside: enter against the probe."),
    "on_break": ("Overnight range breakout", "classic overnight behaviour",
                 "The overnight range holds the positions built outside cash hours; breaking it forces them to adjust.",
                 "During the regular session, enter with the first close above the overnight high or below the overnight low."),
    "on_fade": ("Overnight range rejection", "classic overnight behaviour",
                "Overnight extremes often cap the cash session on quiet days.",
                "A close beyond the overnight high or low followed by a close back inside: enter against it."),
    "tod_mom": ("Time-of-day momentum", "published intraday momentum effect (first half-hour predicts the last)",
                "Traders who must rebalance or hedge by the close trade in the direction of the morning move.",
                "Enter `last_min` minutes before the session close, in the direction of the move from the prior close to 30 minutes after the open."),
    "nr_break": ("Volatility contraction then expansion", "classic",
                 "Volatility clusters and cycles: tight ranges build orders on both sides, and the release tends to run.",
                 "When the last `box_min` minutes span no more than `k` ADR, enter with the first close outside that box."),
    "extreme_fade": ("Mean reversion after a range extreme", "classic; Vibe-Trading gtja191 #46/#71 (stretch from the mean)",
                     "Moves that already used most of a normal day's range run out of new participants.",
                     "When price is `k` ADR or more from the session open, enter back toward the open."),
    "ts_mom": ("Intraday trend (time-series momentum)", "classic trend; regime filters from claude-trading-skills are tested in Stage B",
               "Large orders are worked over hours, so a strong move tends to continue for a while.",
               "When the close is `k` ADR or more away from the close `look_min` minutes ago, enter with the move."),
    "open_drive": ("Opening drive", "classic time-of-day effect",
                   "A one-sided first five minutes shows urgent order flow that often persists through the morning.",
                   "If the first 5 minutes close at least `k` ADR from the open, enter in that direction."),
    "vp_div": ("Volume-price divergence", "Vibe-Trading alpha101 #6/#12, qlib158 CORR (price extremes on fading volume)",
               "A new extreme made on shrinking volume lacks participation and is prone to reverse.",
               "From 60 minutes in: when a bar makes a new session high or low while 15-minute average volume is below `vol_ratio` times the 60-minute average, enter against the extreme."),
    "climax_fade": ("Volume climax fade", "Vibe-Trading qlib158 WVMA / alpha101 #1 (volatility bursts)",
                    "A bar with a volume spike and an outsized range often marks forced liquidation that exhausts the move.",
                    "From 30 minutes in: when a bar's volume is `k` times its 30-bar average and its range twice the average, enter against that bar's direction."),
    "clv_pressure": ("Buying/selling pressure", "Vibe-Trading gtja191 #60 (close location x volume, accumulation/distribution)",
                     "Closes that keep landing near bar highs on volume show one side absorbing supply; that pressure tends to persist.",
                     "When volume-weighted close location over `win` minutes crosses above +0.25, go long; below -0.25, go short."),
    "persist": ("Run persistence", "Vibe-Trading alpha101 #9 (follow when recent changes all share a sign)",
                "An unbroken run of same-direction moves marks a trending stretch rather than chop.",
                "When the last `n` five-minute changes all have the same sign, enter in that direction."),
}
FILTERS = {
    "regime": ("Trend or chop regime", "claude-trading-skills (market-regime detection)",
               "Breakout and trend setups should work better after trending days, fades after choppy days.",
               "Efficiency ratio of the last 5 daily closes: `trend` = 0.4 or higher, `chop` = below 0.4."),
    "vol": ("Volatility regime", "claude-trading-skills (volatility zones); Vibe-Trading gtja191 #161 (ATR)",
            "The same setup behaves differently when ranges are expanding or contracting.",
            "ADR compared with its own 250-day median: `high` = above, `low` = at or below."),
    "tod": ("Time-of-day window", "classic time-of-day effect",
            "Liquidity and participation differ by session phase.",
            "`morning` = first 2 hours, `midday` = next 2.5 hours, `afternoon` = the rest."),
    "dow": ("Day of week", "classic calendar effect (weak prior)",
            "Mondays digest weekend news and Fridays see position squaring.",
            "`skip_mon` = no trades on Monday, `skip_fri` = no trades on Friday."),
    "close_loc": ("Prior-day close location", "classic; Vibe-Trading close-location factors (gtja191 #2)",
                  "A close near the prior day's extreme shows who controlled the close.",
                  "`with` = longs only after a close in the top third of yesterday's range and shorts only after a close in the bottom third; `against` = the reverse."),
    "gap": ("Overnight gap size", "classic overnight/gap behaviour",
            "Gap days have a different intraday character from flat opens.",
            "`small` = the open is within 0.25 ADR of the prior close; `large` = 0.25 ADR or more."),
    "daily_trend": ("Daily trend alignment", "claude-trading-skills (trend stack / exposure rules)",
                    "Trading with the daily trend should help continuation setups and hurt fades.",
                    "`with` = longs only when yesterday's close is above its 20-day average, shorts only below; `against` = the reverse."),
    "on_range": ("Overnight range size", "classic overnight behaviour",
                 "A wide overnight range means much of the day's move may already be done.",
                 "`large` = overnight range at least 0.5 ADR; `small` = less."),
}
EXITS = {
    "bracket": "Fixed stop and fixed target. Stop = `stop` ADR; target = `rr` times the stop.",
    "trail": "Stop = `stop` ADR, no target. Once the trade is one stop-distance ahead at a bar close, the stop trails one stop-distance behind each close.",
    "time": "Stop = `stop` ADR, no target. Exit after `hold_min` minutes if still open.",
    "session": "Stop = `stop` ADR, no target. Exit at the end of the session.",
}


def _p(d: dict) -> str:
    return ", ".join(f"{k}={v}" for k, v in d.items()) or "(no parameters)"


def build(config_path: str = "config/overnight.yaml") -> str:
    cfg = load_yaml(config_path)
    R, g, ps_ = cfg["rules"], cfg["risk_grid"], cfg["prop_sim"]
    n_var = sum(len(v) for v, _ in cp.MENU_SETUPS.values())
    risk_n = len(g["qty_micro"]) * len(g["daily_profit_cap_usd"]) * len(g["daily_loss_stop"]) * len(g["payout_reserve"])
    b_max = R["a_max_advance"] * (len(cp.MENU_FILTERS) + 3)
    c_max = R["b_max_advance"] * (len(cp.MENU_EXITS) + risk_n)
    d_max = R["b_max_advance"] * 4
    L = ["# IDEA BANK (pre-registered)", "",
         "Written by `research/idea_bank.py` and committed **before** any strategy is run on real data. Rules, "
         "parameters and grids are read from `research/compose.py` and `config/overnight.yaml`, the code and config "
         "the run uses. Nothing here has been tested on real data, and no idea is a recommendation.", "",
         "## How a strategy is built", "",
         "A strategy = **entry setup** + up to 2 **context filters** + **exit template** + **daily risk rules**. "
         "It is built in stages on screening data only, and only components that survive a stage are combined in "
         "the next. The full set of combinations is never searched.", "",
         "Common rules for every strategy:", "",
         "- 1-minute bars. A signal on a bar's close is filled at the next bar's open, with costs.",
         "- Entries only in the regular session, none in its last 20 minutes. Flat at the session end; nothing is held overnight.",
         "- **ADR** = the average regular-session range of the previous 20 sessions, known before the open. Stops, "
         "targets and thresholds are in ADR units so one rule fits every market.",
         "- One position at a time, with a protective stop on every trade.", "",
         "## Trial budget", "",
         f"**Total budget for the run: {cfg['trial_budget']:,} trials.** It is fixed before Stage A and enforced in code "
         "(`research/funnel.py` stops rather than exceed it). Every variant, on every instrument, counts, and the "
         "Deflated Sharpe uses the number actually run.", "",
         "| Stage | What is counted | Most it can use |", "|---|---|---|",
         f"| A | {n_var} setup variants per instrument | {n_var} x instruments ({n_var * 6} with 6 instruments) |",
         f"| B | {len(cp.MENU_FILTERS)} single filters + up to 3 filter pairs, for up to {R['a_max_advance']} survivors | {b_max} |",
         f"| C | {len(cp.MENU_EXITS)} exits + {risk_n} daily-risk settings, for up to {R['b_max_advance']} survivors | {c_max} |",
         f"| D | removal tests for each finalist | about {d_max} |", "",
         "If the instrument count would push Stage A past what is left for the later stages, the run stops and says so.", "",
         "## Stage A: entry setups", "",
         f"Each setup is run alone with one fixed exit: stop {cp.STAGE_A_EXIT['stop']} ADR, target the same distance, "
         "end-of-session exit. No tuning. It is compared with a **matched random baseline**: the same entry "
         f"times and the same long/short mix, with the direction of each trade drawn at random ({R['baseline_seeds']} draws). "
         "The table reports how often the target came before the stop (the Time Machine count), and expectancy "
         "before and after costs.", "",
         "A setup advances only if all of these hold on screening data:", "",
         f"1. at least {R['a_min_trades']} trades;",
         f"2. expectancy before costs beats the random baseline by at least {R['a_min_z']} standard errors;",
         "3. expectancy before costs is positive;",
         "4. the lift is positive in both halves of the screening period;",
         f"5. a neighbouring variant (or, for one-variant setups, the same setup on a related instrument) also shows "
         f"lift of at least {R['a_neighbour_z']} standard errors, so it is a plateau and not a single point.", "",
         f"At most {R['a_max_advance']} advance (highest lift first, one variant per setup and instrument).", ""]
    L += ["| # | Setup | Idea source | Why an edge could exist | Rule | Parameter grid | Trades/day cap |", "|---|---|---|---|---|---|---|"]
    for k, (name, (variants, per_day)) in enumerate(cp.MENU_SETUPS.items(), 1):
        fam, src, why, rule = SETUPS[name]
        L.append(f"| {k} | **{fam}** (`{name}`) | {src} | {why} | {rule} | {'; '.join(_p(v) for v in variants)} | {per_day} |")
    L += ["", "## Stage B: context filters", "",
          "For Stage A survivors only. Each filter is tested alone; the best helping filter from each of up to three "
          "filter families is then tested in pairs. A strategy has at most 2 filters.", "",
          f"- A filter is dropped if it leaves fewer than {R['b_min_trades']} screening trades.",
          "- A filter helps only if it raises both the two-stage FastPass score (expected value per attempt) and "
          "expectancy after costs.",
          "- A setup is killed here if no allowed version is profitable after costs.",
          f"- At most {R['b_max_advance']} advance, ranked by expected value per attempt.", "",
          "| Filter | Idea source | Why it could matter | States tested |", "|---|---|---|---|"]
    for name, (fam, src, why, rule) in FILTERS.items():
        L.append(f"| **{fam}** (`{name}`) | {src} | {why} | {rule} |")
    L += ["", "## Stage C: exits and daily risk rules", "",
          "For Stage B survivors only. The score is the FastPass two-stage simulation (evaluation, then funded "
          f"payouts) under the strict reading, sized so one stop-out costs about ${R['reference_risk_usd']}. "
          "An exit is chosen only on a **plateau**: its score is the lower of its own result and the average of its "
          "neighbours in the grid.", "",
          "| Exit template | Rule | Grid |", "|---|---|---|"]
    for kind, rule in EXITS.items():
        grid = "; ".join(_p({k: v for k, v in e.items() if k != "kind"}) for e in cp.MENU_EXITS if e["kind"] == kind)
        L.append(f"| `{kind}` | {rule} | {grid} |")
    L += ["", "Partial exits are **not tested**: they need at least 2 contracts per trade, and the engine models one "
          "position with one exit. They are listed as a later idea, not counted as tried.", "",
          "Daily risk rules, tested on the chosen exit and designed around FastPass's 45% consistency rule and its "
          "5 x $150 profitable-day payout rule:", "",
          "| Rule | Values |", "|---|---|",
          f"| Contracts per trade (micros) | {g['qty_micro']} |",
          f"| Contracts per trade (full-size) | {g['qty_full']} |",
          f"| Daily profit cap (stop for the day after this much profit) | {['none' if x is None else f'${x}' for x in g['daily_profit_cap_usd']]} |",
          f"| Daily loss stop (stop for the day after losing this much) | {['none' if x is None else f'${x}' for x in g['daily_loss_stop']]} |",
          f"| Payout reserve (profit left in the funded account at each payout) | {[f'${x}' for x in g['payout_reserve']]} |",
          "", "The size plateau rule: a setting's score is the lower of its own expected value and the average of the "
          "next size down and up. A strategy is killed if no setting has positive expected value on a plateau.", "",
          "## Validation, removal tests and stress (validation data only)", "",
          f"- **Walk-forward:** the validation period is cut into {R['v_folds']} folds. Each fold trades the plateau member "
          "(chosen exit or a neighbour) that did best on all earlier data.",
          "- **Stage D removal tests:** each filter and each exit feature is removed one at a time. A component is kept "
          "only if removing it makes out-of-sample results worse.",
          "- **Stress:** 2x slippage; +$1 commission per round turn; entries delayed one bar; best 5% of days removed; "
          "the same rules on related instruments. A look-ahead check runs on every finalist.",
          f"- **Prop fit:** {ps_['n_sims_final']:,} Monte Carlo runs of the two-stage FastPass 50K simulation with "
          f"intraday excursions, under the strict and generous readings, {ps_['horizon_days']} trading days allowed for "
          f"the evaluation and {ps_['funded_horizon_days']} for the funded stage.",
          "- **Statistics:** Deflated Sharpe with the full trial count, PBO across the exit grid, and the matched "
          "zero-edge baseline.", "",
          "## Gates (from `config/thresholds.yaml`, unchanged)", "",
          "A winner must meet every gate on out-of-sample validation trades under the strict reading:", ""]
    th = load_yaml("config/thresholds.yaml")
    L += [f"- at least {th['min_oos_trades']} out-of-sample trades (a strategy whose filters cut it below this is flagged, not excused);",
          "- profit after costs;",
          f"- simulated evaluation pass rate of {th['min_mc_pass_rate']:.0%} or more;",
          f"- pass rate at least {th['min_edge_over_zero_edge_pass_rate'] * 100:.0f} points above the matched zero-edge baseline;",
          f"- Deflated Sharpe of {th['min_deflated_sharpe_prob']} or more;",
          f"- PBO of {th['max_pbo']} or less;",
          "- expected value per attempt above $0 (at the $99 fee).", "",
          "It must also pass the look-ahead check and the stress tests. Anything that misses a gate is a near-miss "
          "and is reported as **not a winner**.", "",
          "## Excluded", "",
          "- Everything under `previously_failed` in `config/strategies.yaml` (the old bot's sweep / fair-value-gap "
          "entry, ATR sweep, EMA bounce, AI trade gate and chart-vision filter).",
          "- Ideas that need data this run does not have: order book, cross-market spreads, news, options.",
          "- The holdout (last 20% of each instrument's days). The code drops it before any bar is loaded.", ""]
    return "\n".join(L)


if __name__ == "__main__":
    (ROOT / "research" / "IDEA_BANK.md").write_text(build(), encoding="utf-8")
    print("wrote research/IDEA_BANK.md")
