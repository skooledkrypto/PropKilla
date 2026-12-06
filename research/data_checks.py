"""Data checks on the bought 1-minute bars, and the MNQ noise check.

    uv run python -m research.data_checks

RESEARCH DAYS ONLY: the last 20% of each instrument's days (the holdout) is cut off before anything is computed,
exactly as research/funnel.py does. Nothing here reads, counts or summarises holdout bars.

Writes:
  research/runs/<run>/excluded_days.json   bad days per instrument (the funnel drops them)
  research/runs/<run>/data_checks.json     the numbers
  docs/DATA_CHECKS_2026-12-05.md           the readable version
"""
from __future__ import annotations

import json
from datetime import date

import numpy as np
import pandas as pd

from config.loader import ROOT, load_costs, load_instruments, load_yaml, resolve
from data import calendar as cal
from data import store
from research.backtest.bars import session_minute

CONFIG = "config/overnight.yaml"
MIN_RTH_SHARE = 0.60        # a day with fewer regular-session bars than this share of the full session is excluded
MAX_RTH_GAP_MIN = 30        # a hole this long inside the regular session excludes the day
SPIKE_ADR = 0.5             # a 1-minute close-to-close jump of this many ADR ...
SPIKE_REVERT = 0.8          # ... that is this much undone within 2 bars is a bad tick
EXIT_STOPS = (0.15, 0.25, 0.35)
RISK_CAPS = (200, 300, 400)


def research_frame(sym: str, holdout: float):
    """Continuous bars for the research days only, plus the contract column for the roll list."""
    df = store.load_bars("databento", sym)
    day = cal.trading_day_ordinals(df.index)
    days = np.unique(day)
    k_res = int(round(len(days) * (1 - holdout)))
    keep = day <= days[k_res - 1]
    return df[keep], day[keep], days[:k_res], len(days) - k_res


def check(sym: str, cfg: dict) -> dict:
    inst = load_instruments()[sym]
    df, day, rdays, n_hold = research_frame(sym, cfg["split"]["holdout"])
    r0, r1 = session_minute(inst.rth_start), session_minute(inst.rth_end)
    smin = (cal.minute_of_day_ct(df.index) - 17 * 60) % 1440
    rth = (smin >= r0) & (smin < r1)
    full = r1 - r0
    o, h, l, c = (df[x].to_numpy(float) for x in ("open", "high", "low", "close"))

    g = pd.DataFrame({"day": day, "rth": rth, "h": h, "l": l}).groupby("day")
    per = pd.DataFrame({"bars": g.size(), "rth_bars": g["rth"].sum()})
    rr = pd.DataFrame({"day": day[rth], "h": h[rth], "l": l[rth], "smin": smin[rth]}).groupby("day")
    per["rth_range"] = rr["h"].max() - rr["l"].min()
    per["rth_first"] = rr["smin"].min() - r0
    per["rth_last"] = rr["smin"].max() - r0
    per["adr"] = per["rth_range"].rolling(20, min_periods=10).mean().shift(1)
    # longest hole between consecutive regular-session bars
    t = pd.Series(smin[rth]).groupby(day[rth]).apply(lambda x: int(np.diff(x.to_numpy()).max()) if len(x) > 1 else full)
    per["max_gap"] = t.reindex(per.index).fillna(full)

    # bad ticks: a large one-bar jump that is undone almost at once (regular session only)
    adr_bar = per["adr"].reindex(day).to_numpy()
    same = np.r_[False, day[1:] == day[:-1]]
    jump = np.r_[0.0, np.diff(c)]
    nxt2 = np.r_[c[2:], c[-1], c[-1]]
    with np.errstate(invalid="ignore"):
        big = same & rth & (np.abs(jump) > SPIKE_ADR * adr_bar)
        revert = big & (np.abs(nxt2 - c) >= SPIKE_REVERT * np.abs(jump)) & (np.sign(nxt2 - c) == -np.sign(jump))
    spike_days = sorted(set(day[revert].tolist()))

    weekday = np.array([date.fromordinal(int(d)).weekday() for d in per.index])
    reasons: dict[int, list[str]] = {}

    def flag(mask, why):
        for d in per.index[mask]:
            reasons.setdefault(int(d), []).append(why)
    flag((per["rth_bars"] < MIN_RTH_SHARE * full).to_numpy(), f"fewer than {MIN_RTH_SHARE:.0%} of regular-session bars (half day or outage)")
    flag(((per["max_gap"] > MAX_RTH_GAP_MIN) & (per["rth_bars"] >= MIN_RTH_SHARE * full)).to_numpy(),
         f"hole of more than {MAX_RTH_GAP_MIN} minutes inside the regular session")
    flag(weekday >= 5, "weekend-labelled day")
    for d in spike_days:
        reasons.setdefault(int(d), []).append("bad tick (large one-bar jump undone within 2 bars)")
    flag((per["rth_range"] <= 0).fillna(True).to_numpy(), "no regular-session range")

    # calendar: trading days with no data at all
    have = set(int(d) for d in per.index)
    expected = [d.toordinal() for d in cal.trading_days(date.fromordinal(int(rdays[0])), date.fromordinal(int(rdays[-1])))]
    missing = [d for d in expected if d not in have]

    # rolls
    contract = df["contract"].to_numpy()
    ch = np.flatnonzero(contract[1:] != contract[:-1]) + 1
    rolls = [{"day": str(date.fromordinal(int(day[i]))), "from": str(contract[i - 1]), "to": str(contract[i])} for i in ch]
    roll_gaps = np.diff([date.fromisoformat(r["day"]).toordinal() for r in rolls]) if len(rolls) > 1 else np.array([])

    ok_days = per[~per.index.isin(list(reasons))]
    return {
        "symbol": sym, "research_days": int(len(rdays)), "holdout_days_not_read": int(n_hold),
        "first_day": str(date.fromordinal(int(rdays[0]))), "last_research_day": str(date.fromordinal(int(rdays[-1]))),
        "bars": int(len(df)), "median_bars_per_day": float(per["bars"].median()),
        "median_rth_bars": float(per["rth_bars"].median()), "full_rth_bars": int(full),
        "days_full_rth": float((per["rth_bars"] >= 0.98 * full).mean()),
        "rth_first_bar_on_time": float((per["rth_first"] == 0).mean()),
        "rth_last_bar_on_time": float((per["rth_last"] == full - 1).mean()),
        "min_price": float(np.min(l)), "nonpositive_prices": int((l <= 0).sum()),
        "zero_volume_bars": int((df["volume"].to_numpy() <= 0).sum()),
        "missing_calendar_days": [str(date.fromordinal(d)) for d in missing],
        "rolls": rolls, "n_rolls": len(rolls),
        "roll_spacing_days": [int(roll_gaps.min()), int(np.median(roll_gaps)), int(roll_gaps.max())] if len(roll_gaps) else None,
        "excluded": {str(date.fromordinal(d)): why for d, why in sorted(reasons.items())},
        "excluded_ordinals": sorted(reasons),
        "bad_tick_days": len(spike_days),
        "median_adr_points": float(ok_days["rth_range"].median()),
    }


def noise(sym: str, cfg: dict, excluded: list[int]) -> dict:
    """Stop size against 1-minute noise, costs and the per-trade risk caps. SCREENING days only."""
    inst, costs = load_instruments()[sym], load_costs(sym)
    df, day, rdays, _ = research_frame(sym, cfg["split"]["holdout"])
    good = np.array([d for d in rdays if int(d) not in set(excluded)])
    sp = cfg["split"]
    scr = good[: int(round(len(good) * sp["screen"] / (sp["screen"] + sp["validate"])))]
    m = np.isin(day, scr)
    df, day = df[m], day[m]
    smin = (cal.minute_of_day_ct(df.index) - 17 * 60) % 1440
    rth = (smin >= session_minute(inst.rth_start)) & (smin < session_minute(inst.rth_end))
    h, l = df["high"].to_numpy(float)[rth], df["low"].to_numpy(float)[rth]
    pv = inst.point_value
    bar_usd = (h - l) * pv
    g = pd.DataFrame({"day": day[rth], "h": h, "l": l}).groupby("day")
    adr = (g["h"].max() - g["l"].min()).rolling(20, min_periods=10).mean().shift(1).dropna()
    cost_rt = 2 * costs.slippage_ticks_per_side * inst.tick_value + costs.commission_per_contract_round_turn
    out = {"symbol": sym, "screen_days": int(len(scr)), "median_1min_range_usd": float(np.median(bar_usd)),
           "p90_1min_range_usd": float(np.quantile(bar_usd, 0.9)), "median_adr_usd": float(adr.median() * pv),
           "round_turn_cost_usd": float(cost_rt), "stops": []}
    for s in EXIT_STOPS:
        stop_usd = np.maximum(np.round(s * adr / inst.tick_size), 4) * inst.tick_value
        risk1 = stop_usd + costs.slippage_ticks_per_side * inst.tick_value + costs.commission_per_contract_round_turn
        row = {"stop_adr": s, "median_stop_usd": float(stop_usd.median()), "p95_stop_usd": float(stop_usd.quantile(0.95)),
               "stop_in_median_1min_ranges": float(stop_usd.median() / np.median(bar_usd)),
               "cost_share_of_stop": float(cost_rt / stop_usd.median())}
        for cap in RISK_CAPS:
            q = np.floor(cap / risk1)
            row[f"days_tradable_at_{cap}"] = float((q >= 1).mean())
            row[f"median_contracts_at_{cap}"] = float(np.median(np.minimum(q, 50)))
        out["stops"].append(row)
    mid = out["stops"][1]
    out["infeasible"] = bool(mid["days_tradable_at_400"] < 0.5 or mid["stop_in_median_1min_ranges"] < 3)
    return out


def main() -> int:
    cfg = load_yaml(CONFIG)
    run_dir = resolve(cfg["run_dir"])
    run_dir.mkdir(parents=True, exist_ok=True)
    res = {s: check(s, cfg) for s in cfg["instruments"]}
    (run_dir / "excluded_days.json").write_text(json.dumps({s: r["excluded_ordinals"] for s, r in res.items()}, indent=1), encoding="utf-8")
    nz = {s: noise(s, cfg, res[s]["excluded_ordinals"]) for s in cfg["instruments"]}
    (run_dir / "data_checks.json").write_text(json.dumps({"checks": res, "noise": nz}, indent=1), encoding="utf-8")

    L = ["# DATA CHECKS (2026-12-05 run)", "",
         "Written by `research/data_checks.py`. **Research days only:** the last 20% of each market's days (the "
         "holdout) is cut off before anything is computed, so no number here comes from holdout bars. The holdout "
         "was downloaded and stored with the rest (one file per market) and the roll-adjusted series was built over "
         "the whole file, which is mechanical and looks at no results.", "",
         "## Summary", "",
         "| Market | Research days | First day | Last research day | 1-minute bars | Median bars/day | Days with a full regular session | "
         "First session bar on time | Rolls | Bad-tick days | Days excluded | Holdout days (not read) |",
         "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for s, r in res.items():
        L.append(f"| {s} | {r['research_days']} | {r['first_day']} | {r['last_research_day']} | {r['bars']:,} | {r['median_bars_per_day']:.0f} | "
                 f"{r['days_full_rth']:.1%} | {r['rth_first_bar_on_time']:.1%} | {r['n_rolls']} | {r['bad_tick_days']} | "
                 f"{len(r['excluded'])} | {r['holdout_days_not_read']} |")
    L += ["", "- Regular session used: 08:30 to 15:00 CT for the index micros, 08:00 to 13:30 CT for MCL (`config/instruments.yaml`).",
          f"- A day is excluded if it has fewer than {MIN_RTH_SHARE:.0%} of the regular-session bars (exchange half days and outages), "
          f"a hole of more than {MAX_RTH_GAP_MIN} minutes inside the regular session, or a bad tick "
          f"(a one-bar jump of more than {SPIKE_ADR} of an average day's range that is {SPIKE_REVERT:.0%} undone within 2 bars).",
          "- Excluded days are removed before the screening/validation split, so the split is 50/50 of the good days.", ""]
    for s, r in res.items():
        L += [f"## {s}", "",
              f"- Lowest price in the back-adjusted series: {r['min_price']:.2f}. Bars at or below zero: {r['nonpositive_prices']}. "
              f"Bars with zero volume: {r['zero_volume_bars']}.",
              f"- Rolls: {r['n_rolls']}" + (f", spaced {r['roll_spacing_days'][0]} to {r['roll_spacing_days'][2]} calendar days apart "
                                            f"(median {r['roll_spacing_days'][1]})." if r["roll_spacing_days"] else "."),
              "- Roll days: " + ", ".join(f"{x['day']} ({x['from']} to {x['to']})" for x in r["rolls"]) + ".",
              f"- Calendar trading days with no data: {', '.join(r['missing_calendar_days']) or 'none'}.",
              f"- Excluded days ({len(r['excluded'])}):"]
        L += [f"  - {d}: {'; '.join(why)}" for d, why in r["excluded"].items()] or ["  - none"]
        L.append("")
    L += ["## Noise check: stop size against 1-minute noise and the risk caps (screening days only)", "",
          "Connor's rule: exclude MNQ only if completely infeasible, for example if the median 1-minute bar range or "
          "typical slippage means a $400 stop is hit by noise on most trades. The same table is shown for every market.", "",
          "| Market | Median 1-minute range (1 contract) | Median ADR (1 contract) | Round-turn cost (1 contract) | Stop (ADR) | "
          "Median stop (1 contract) | Stop in median 1-minute ranges | Cost as share of stop | "
          "Days tradable at $200 / $300 / $400 | Median contracts at $200 / $300 / $400 |",
          "|---|---|---|---|---|---|---|---|---|---|"]
    for s, n in nz.items():
        for row in n["stops"]:
            L.append(f"| {s} | ${n['median_1min_range_usd']:.2f} | ${n['median_adr_usd']:.0f} | ${n['round_turn_cost_usd']:.2f} | {row['stop_adr']} | "
                     f"${row['median_stop_usd']:.0f} | {row['stop_in_median_1min_ranges']:.0f}x | {row['cost_share_of_stop']:.1%} | "
                     f"{row['days_tradable_at_200']:.0%} / {row['days_tradable_at_300']:.0%} / {row['days_tradable_at_400']:.0%} | "
                     f"{row['median_contracts_at_200']:.0f} / {row['median_contracts_at_300']:.0f} / {row['median_contracts_at_400']:.0f} |")
    L += ["", "\"Days tradable\" = days on which one contract's stop-out (stop + slippage + commission) fits inside the cap. "
          "The infeasibility test: at the middle stop (0.25 ADR), fewer than half of days tradable at $400, or a stop "
          "smaller than 3 median 1-minute ranges.", ""]
    for s, n in nz.items():
        L.append(f"- **{s}: {'INFEASIBLE' if n['infeasible'] else 'feasible'}.**")
    L.append("")
    (ROOT / "docs" / "DATA_CHECKS_2026-12-05.md").write_text("\n".join(L), encoding="utf-8")
    for s, r in res.items():
        print(s, "research days", r["research_days"], "excluded", len(r["excluded"]), "rolls", r["n_rolls"], "infeasible", nz[s]["infeasible"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
