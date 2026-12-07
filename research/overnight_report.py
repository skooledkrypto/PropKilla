"""Morning report for the research funnel: reads research/runs/<run>/*.json and writes Markdown.

    uv run python -m research.overnight_report --config config/overnight.yaml --out docs/RESEARCH_REPORT_2026-12-06.md

Works on a partial run: stages without a result file are reported as not run. Sections 8 to 10 (decisions made
without Connor, housekeeping, next steps) are hand-written and added with --append.
"""
from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

from config.loader import ROOT, load_firm, load_yaml, resolve
from data import spend
from research import compose as cp
from research.idea_bank import DEFERRED, FILTERS, NO_CONTRIBUTION, SETUPS


def _load(d: Path, name: str):
    p = d / f"{name}.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def usd(x, signed=False) -> str:
    if x is None:
        return "n/a"
    return f"{'-' if x < 0 else ('+' if signed else '')}${abs(x):,.0f}"


def pct(x) -> str:
    return "n/a" if x is None else f"{100 * x:.0f}%"


def num(x, nd=2) -> str:
    return "n/a" if x is None or x != x else f"{x:.{nd}f}"


def _params(d: dict) -> str:
    return ", ".join(f"{k}={v}" for k, v in d.items()) or "-"


def _filters(f: list) -> str:
    return " + ".join(f"{a}:{b}" for a, b in f) or "none"


def _exit(e: dict) -> str:
    return e["kind"] + " (" + _params({k: v for k, v in e.items() if k != "kind"}) + ")"


def _risk(r: dict) -> str:
    cap = "none" if r["daily_profit_cap_usd"] is None else usd(r["daily_profit_cap_usd"])
    stop = "none" if r["daily_loss_stop"] is None else usd(r["daily_loss_stop"])
    return (f"risk per trade {usd(r['risk_per_trade_usd'])}; daily profit cap {cap}; daily loss stop {stop}; "
            f"payout reserve {usd(r['payout_reserve'])}")


GATE_NAMES = {"oos_trades": "200+ out-of-sample trades", "oos_profit": "profit after costs",
              "pass_rate": "speed: pass rate 60%+ within 21 trading days",
              "edge_over_zero_edge": "20+ points over zero-edge", "deflated_sharpe": "Deflated Sharpe 0.95+",
              "pbo": "PBO 0.50 or less", "positive_ev": "EV above $0", "activity": "activity: trades on 60%+ of days",
              "recency": "recency: profitable in the last 12 months"}


def _failed(v: dict) -> list[str]:
    out = [GATE_NAMES[k] for k, ok in v["gates_strict"].items() if k != "all" and ok is not True]
    if not v["stress_ok"]:
        out.append("stress tests")
    if not v["lookahead_ok"]:
        out.append("look-ahead check")
    return out


def _spend_lines() -> list[str]:
    lim, entries = spend.load_limits(), spend.read_ledger()
    done = spend.spent(entries)
    L = ["| Market | 1-minute data bought | Bars (all contracts) | Cost |", "|---|---|---|---|"]
    tot = 0.0
    for e in entries:
        if e["schema"] == "ohlcv-1m" and e["start"] <= "2022-01-01":
            L.append(f"| {e['symbol']} | {e['start']} to {e['end']} | {e.get('rows', 0):,} | ${float(e['cost_usd']):.2f} |")
            tot += float(e["cost_usd"])
    L += [f"| **Total for this run** | | | **${tot:.2f}** |", "",
          "| | USD |", "|---|---|", f"| Databento credits at the start of the project | {lim['credits_usd']:.2f} |",
          f"| Spent before this run (test month and the feasibility screen) | {done - tot:.2f} |",
          f"| Spent in this run (pre-approved: up to $56) | {tot:.2f} |",
          f"| **Total spent** | **{done:.2f}** |", f"| **Credits left** | **{lim['credits_usd'] - done:.2f}** |"]
    return L


def _profile_lines(cfg: dict) -> list[str]:
    f = load_firm(resolve(f"config/firms/{cfg['firm']}.yaml"))
    ev, fu, th, ps_ = f.evaluation, f.funded, load_yaml("config/thresholds.yaml"), cfg["prop_sim"]
    costs = load_yaml("config/costs.yaml")
    return [
        "| FastPass 50K EOD profile | Evaluation | Funded (Sim) |", "|---|---|---|",
        f"| Price | ${f.fees.eval_fee:.0f} sale (${f.fees.eval_fee_regular:.0f} regular), one-time, no activation fee | - |",
        f"| Profit target | ${ev.profit_target:,.0f} | none (no milestones) |",
        f"| Trailing max drawdown | ${ev.max_drawdown:,.0f}, END OF DAY | ${fu.max_drawdown:,.0f}, END OF DAY |",
        "| When the floor is checked | at the session close only | at the session close only |",
        "| Drawdown lock at the starting balance | not published: headline = keeps trailing; other reading also reported | same |",
        f"| Position limit | {ev.max_contracts} contracts ({ev.contract_limit(True)} micros) | {fu.max_contracts} contracts "
        f"({fu.contract_limit(True)} micros), +1 per ${fu.scale_profit_step:,.0f} of EOD profit (capped at {fu.scale_max_contracts}: Claude's pick) |",
        f"| Consistency | {ev.consistency_pct:.0%} | {fu.consistency_pct:.0%} |",
        f"| Minimum trading days | {ev.min_trading_days} | {fu.payout_min_trading_days} to payout |",
        f"| Payout rules | - | {fu.payout_min_profitable_days} profitable days of ${fu.payout_profitable_day_min:.0f}+; "
        f"${fu.payout_min_amount:.0f} minimum, ${fu.payout_max_amount:,.0f} maximum per cycle; split {fu.profit_split:.0%} |",
        "| Daily loss limit | none | none |",
        f"| Flat-by time (unchanged) | {ev.flatten_by} CT; the backtest is flat at the regular-session end | same |",
        "", "| Gate (every one must be met, strict reading, out-of-sample validation trades) | Value |", "|---|---|",
        f"| Out-of-sample trades | at least {th['min_oos_trades']} |",
        "| Profit after costs | yes, at 1 contract and at the traded size |",
        f"| **Speed gate:** evaluation pass rate | at least {th['min_mc_pass_rate']:.0%} within {th['max_eval_days']} trading days (later = fail) |",
        f"| Pass rate above the matched zero-edge baseline | at least {100 * th['min_edge_over_zero_edge_pass_rate']:.0f} points |",
        f"| Deflated Sharpe (lifetime trial count) | at least {th['min_deflated_sharpe_prob']} |",
        f"| PBO | at most {th['max_pbo']} |",
        "| EV per attempt at $99 | above $0 |",
        f"| **Activity floor** | trades on at least {th.get('min_active_day_frac', 0.60):.0%} of validation days |",
        f"| **Recency gate** | profitable after costs over the last {th['recent_window_days']} validation days |",
        "| Also required | stress tests and the look-ahead check |",
        "", "| Other settings | Value |", "|---|---|",
        f"| Costs | ${costs['commission_per_contract_round_turn']:.2f} per micro round turn, {costs['slippage_ticks_per_side']} tick of slippage per side, per contract |",
        f"| Per-trade risk tested | {', '.join('$' + str(x) for x in cfg['risk_grid']['risk_per_trade_usd'])} (slippage and commission included) |",
        f"| Simulation horizons | evaluation {ps_['horizon_days']} trading days; funded {ps_['funded_horizon_days']} trading days |",
        f"| Split | {cfg['split']['screen']:.0%} screening, {cfg['split']['validate']:.0%} validation, {cfg['split']['holdout']:.0%} holdout (locked) |",
        f"| Trial budget | {cfg['trial_budget']:,} across {len(cfg['instruments'])} markets |"]


def build(config_path: str, blocked: str | None = None) -> str:
    cfg = load_yaml(config_path)
    d = resolve(cfg["run_dir"])
    A, B, C, V, meta, dc = (_load(d, n) for n in ("stage_A", "stage_B", "stage_C", "stage_V", "meta", "data_checks"))
    trials = sum(len(v) for v in (_load(d, "trials") or {}).values())
    life_p = resolve(cfg["lifetime_ledger"]) if cfg.get("lifetime_ledger") else None
    lifetime = sum(len(v) for v in json.loads(life_p.read_text(encoding="utf-8")).values()) if life_p and life_p.exists() else trials
    winners = [v for v in (V or []) if v["winner"]]
    insts = cfg["instruments"]
    L = ["# RESEARCH REPORT: unattended run of 2026-12-05", "",
         f"Gate profile: **TradeDay FastPass 50K End of Day** (the only one). Markets: {', '.join(insts)}. "
         "The holdout (last 20% of each market's days) was not opened and nothing was computed on it.", "",
         "## 1. Summary: did anything pass?", ""]
    if blocked:
        L += [blocked, ""]
    elif V is None and not (C is not None and not any(r["advance"] for r in C)) and not (B is not None and not any(r["advance"] for r in B)) \
            and not (A is not None and not any(r["advance"] for r in A)):
        L += ["**The run is not finished.** " + ", ".join(f"Stage {s}: {'done' if x is not None else 'not run'}"
                                                         for s, x in zip("ABCV", (A, B, C, V))) + ".", ""]
    elif winners:
        L += [f"**Yes: {len(winners)} strategy(ies) met every gate under the strict reading** on out-of-sample validation "
              "data. They are candidates, not proven: the holdout has not been used. Details in section 6.", ""]
    else:
        L += ["__SUMMARY__", ""]

    # ------------------------------------------------------------ 2 data
    L += ["## 2. Data bought, cost, data issues, MNQ noise check", ""]
    L += _spend_lines() + ["", "Every purchase is listed in `docs/DATA_SPEND.md`. Full data checks: `docs/DATA_CHECKS_2026-12-05.md`.", ""]
    if dc:
        L += ["| Market | Research days | Screening | Validation | Excluded bad days | Holdout (locked, not read) | Rolls in the research days | Bad-tick days |",
              "|---|---|---|---|---|---|---|---|"]
        for s, r in dc["checks"].items():
            m = (meta or {}).get("instruments", {}).get(s, {})
            L.append(f"| {s} | {r['research_days']} | {m.get('screen_days', 'n/a')} | {m.get('valid_days', 'n/a')} | {len(r['excluded'])} | "
                     f"{r['holdout_days_not_read']} | {r['n_rolls']} | {r['bad_tick_days']} |")
        L += ["", "__DATA_ISSUES__", "", "**MNQ noise check** (screening days only; middle stop of 0.25 ADR):", "",
              "| Market | Median 1-minute range | Median stop | Stop in 1-minute ranges | Costs as share of stop | Days tradable at $200 / $300 / $400 | Verdict |",
              "|---|---|---|---|---|---|---|"]
        for s, n in dc["noise"].items():
            r = n["stops"][1]
            L.append(f"| {s} | ${n['median_1min_range_usd']:.2f} | ${r['median_stop_usd']:.0f} | {r['stop_in_median_1min_ranges']:.0f}x | "
                     f"{r['cost_share_of_stop']:.1%} | {r['days_tradable_at_200']:.0%} / {r['days_tradable_at_300']:.0%} / {r['days_tradable_at_400']:.0%} | "
                     f"{'INFEASIBLE' if n['infeasible'] else 'feasible'} |")
        L.append("")

    # ------------------------------------------------------------ 3 profile
    L += ["## 3. FastPass 50K EOD profile and gates used", "", "Please check these against the plan page.", ""] + _profile_lines(cfg) + [""]

    # ------------------------------------------------------------ 4 idea bank audit
    n_var = sum(len(v) for v, _ in cp.MENU_SETUPS.values())
    L += ["## 4. Idea bank audit", "",
          f"The idea bank (`research/IDEA_BANK.md`) was committed before any real-data result existed: {len(cp.MENU_SETUPS)} entry "
          f"setups ({n_var} variants), {len(cp.MENU_FILTERS)} filter states in {len(cp.FILTERS)} families, {len(cp.MENU_EXITS)} exits, "
          "and 36 sizing / daily-risk settings.", "",
          "| Component | Source |", "|---|---|"]
    L += [f"| setup `{k}` ({v[0]}) | {v[1]} |" for k, v in SETUPS.items()]
    L += [f"| filter `{k}` ({v[0]}) | {v[1]} |" for k, v in FILTERS.items()]
    L += ["", "**Repos that contributed nothing to the menu:**", ""] + [f"- {k}: {v}." for k, v in NO_CONTRIBUTION.items()]
    L += ["", "**Deferred to a next session (not run, not counted):**", ""] + [f"- {k}: {v}." for k, v in DEFERRED]
    L += ["", "**Dropped for the activity floor before Stage A, by reasoning (not run, not counted):**", ""]
    L += [f"- `{k}`: {v}." for k, v in cp.STRUCTURAL_DROPS.items()]
    if A is not None:
        pre = [r for r in A if r.get("precheck_dropped")]
        by = Counter((r["setup"], _params(r["setup_params"])) for r in pre)
        L += ["", f"**Dropped by the measured activity pre-check** (raw signal on fewer than 60% of screening days; not run, not counted): "
              f"{len(pre)} setup-market combinations.", "", "| Setup | Parameters | Markets dropped (signal days) |", "|---|---|---|"]
        for (s, p_), _n in by.items():
            ms = ", ".join(f"{r['instrument']} ({pct(r['signal_days'])})" for r in pre if r["setup"] == s and _params(r["setup_params"]) == p_)
            L.append(f"| {s} | {p_} | {ms} |")
    L.append("")

    # ------------------------------------------------------------ 5 funnel
    L += ["## 5. Funnel: counts per stage per market, and why things died", "",
          f"- **Trials used in this run:** {trials:,} of the budget of {cfg['trial_budget']:,}.",
          f"- **Cumulative (lifetime) trial count on this dataset:** {lifetime:,}. The Deflated Sharpe uses this number.", ""]
    if A is not None:
        L += ["| Market | A: variants in the menu | A: dropped by activity pre-check | A: run | A: advanced | B: entered | B: advanced | C: entered | C: finalists | Validation: entered | Winners |",
              "|---|---|---|---|---|---|---|---|---|---|---|"]
        cnt = lambda rows, s, f=lambda r: True: "not run" if rows is None else sum(1 for r in rows if r["instrument"] == s and f(r))
        for s in insts:
            L.append(f"| {s} | {cnt(A, s)} | {cnt(A, s, lambda r: r.get('precheck_dropped'))} | {cnt(A, s, lambda r: not r.get('precheck_dropped'))} | "
                     f"{cnt(A, s, lambda r: r['advance'])} | {cnt(B, s)} | {cnt(B, s, lambda r: r['advance'])} | {cnt(C, s)} | "
                     f"{cnt(C, s, lambda r: r['advance'])} | {cnt(V, s)} | {cnt(V, s, lambda r: r['winner'])} |")
        L += ["", "| Stage | Entered | Advanced | Died | Reasons for dying (a setup can fail several tests at once) |", "|---|---|---|---|---|"]
        for name, rows in (("A: entry setups", [r for r in A if not r.get("precheck_dropped")]), ("B: context filters", B),
                           ("C: exits, sizing and daily risk", C)):
            if rows is None:
                L.append(f"| {name} | not run | | | |")
                continue
            dead = Counter(w for r in rows for w in r["killed_by"])
            why = "; ".join(f"{w} ({n})" for w, n in dead.most_common(8)) or "-"
            adv = sum(1 for r in rows if r["advance"])
            L.append(f"| {name} | {len(rows)} | {adv} | {len(rows) - adv} | {why} |")
        if V is not None:
            dead = Counter(w for v in V if not v["winner"] for w in _failed(v))
            L.append(f"| Validation, stress, prop fit, statistics | {len(V)} | {len(winners)} | {len(V) - len(winners)} | "
                     + ("; ".join(f"{w} ({n})" for w, n in dead.most_common(9)) or "-") + " |")
        L.append("")
        run_a = [r for r in A if not r.get("precheck_dropped")]
        L += ["### Stage A: entry setups against matched random direction (screening data, 1 contract, fixed 1:1 exit)", "",
              "Lift = expectancy before costs minus the random-direction baseline, in standard errors (z). Target first / stop "
              "first are the Time Machine counts; break-even at this exit is 50% target-first among trades that hit either.", "",
              "| Market | Setup | Parameters | Trades | Active days | Target first | Stop first | Random: target first | Expectancy before costs | After costs | Lift (z) | Result |",
              "|---|---|---|---|---|---|---|---|---|---|---|---|"]
        for r in sorted(run_a, key=lambda r: -(r["z"] if r["z"] is not None else -99)):
            res = "**advanced**" if r["advance"] else "killed: " + "; ".join(r["killed_by"])
            L.append(f"| {r['instrument']} | {r['setup']} | {_params(r['setup_params'])} | {r['trades']} | {pct(r['active'])} | {pct(r['target_first'])} | "
                     f"{pct(r['stop_first'])} | {pct(r.get('base_target_first'))} | {usd(r['gross_exp'], True)} | {usd(r['net_exp'], True)} | "
                     f"{num(r['z'])} | {res} |")
        L.append("")
    if B:
        L += ["### Stage B: context filters (screening data)", "",
              "EV = expected value per FastPass attempt (21-day evaluation, then 60 funded days) at $300 risk per trade.", "",
              "| Market | Setup | No filter: trades / active days / after-cost expectancy / EV | Filters that helped | Filters rejected for the activity floor | Chosen | Chosen: trades / active / expectancy / EV / eval pass | Result |",
              "|---|---|---|---|---|---|---|---|"]
        for r in B:
            helped = ", ".join(f"{_filters(s['filters'])} ({usd(s['ev'])})" for s in r["singles"] if s["helps"]) or "none"
            b, c = r["base"], r["chosen"]
            res = "**advanced**" if r["advance"] else "killed: " + "; ".join(r["killed_by"])
            L.append(f"| {r['instrument']} | {r['setup']} ({_params(r['setup_params'])}) | {b['trades']} / {pct(b['active'])} / {usd(b['net_exp'], True)} / {usd(b['ev'])} | "
                     f"{helped} | {r.get('rejected_for_activity', 'n/a')} | {_filters(r['chosen_filters'])} | {c['trades']} / {pct(c['active'])} / "
                     f"{usd(c['net_exp'], True)} / {usd(c['ev'])} / {pct(c['pass_rate'])} | {res} |")
        L.append("")
    if C:
        L += ["### Stage C: exits, sizing and daily risk rules (screening data)", "",
              "| Market | Setup | Filters | Chosen exit | EV on the exit plateau | Chosen sizing and daily risk rules | EV | Eval pass in 21 days | Blown / timed out | Avg contracts (eval / funded) | Pass rate with 120 days (information) | Result |",
              "|---|---|---|---|---|---|---|---|---|---|---|---|"]
        for r in C:
            k, ih = r["chosen_risk"], r.get("info_long_horizon")
            res = "**finalist**" if r["advance"] else "killed: " + "; ".join(r["killed_by"])
            L.append(f"| {r['instrument']} | {r['setup']} ({_params(r['setup_params'])}) | {_filters(r['filters'])} | {_exit(r['chosen_exit'])} | "
                     f"{usd(r['exit_plateau_ev'])} | {_risk(k) if k else 'n/a'} | {usd(k['ev']) if k else 'n/a'} | "
                     f"{pct(k['pass_rate']) if k else 'n/a'} | {(pct(k['blow_rate']) + ' / ' + pct(k['timeout_rate'])) if k else 'n/a'} | "
                     f"{(num(k['avg_qty_eval'], 1) + ' / ' + num(k['avg_qty_funded'], 1)) if k else 'n/a'} | "
                     f"{pct(ih['pass_rate']) if ih else 'n/a'} | {res} |")
        L.append("")

    # ------------------------------------------------------------ finalists
    def card(v: dict) -> list[str]:
        fam = SETUPS[v["setup"]]
        s, g, o, lh = v["strict"], v["generous"], v["oos"], v.get("long_horizon")
        pw = s.get("pass_within") or {}
        X = [f"### {v['instrument']}: {fam[0]}", "",
             f"- **Entry:** {fam[3]} Parameters: {_params(v['setup_params'])}.",
             f"- **Filters:** {_filters(v['filters'])}." + (f" Dropped in the removal test: {_filters(v['filters_dropped'])}." if v.get("filters_dropped") else ""),
             f"- **Exit:** {_exit(v['exit'])}.",
             f"- **Sizing and daily risk rules:** {_risk(v['risk'])}.",
             f"- **Out-of-sample (validation, walk-forward):** {o['trades']} trades ({num(o.get('trades_per_day'), 2)} per day), active on "
             f"{pct(o['active'])} of days, win rate {pct(o.get('win_rate'))}, annualised Sharpe {num(o['sharpe_annual'])}.",
             f"- **Size used:** average {num(o.get('avg_size_eval'), 1)} contracts in the evaluation, {num(o.get('avg_size_funded'), 1)} at the funded limit. "
             f"Result after costs: {usd(o['net_at_eval_size'], True)} at evaluation size, {usd(o['net_at_funded_size'], True)} at funded size, "
             f"{usd(o['net_pnl'], True)} at 1 contract.",
             f"- **Recency (last 12 months of validation):** {usd(o['recent_net'], True)} on {o['recent_trades']} trades.", "",
             "| FastPass 50K EOD two-stage simulation | Headline: floor keeps trailing (strict) | Floor locks at the starting balance |", "|---|---|---|",
             f"| **Evaluation pass % within 21 trading days** | **{pct(s['pass_rate'])}** | {pct(g['pass_rate'])} |",
             f"| Passing within 10 / 15 / 21 days | {pct(pw.get('10'))} / {pct(pw.get('15'))} / {pct(pw.get('21'))} | "
             f"{pct((g.get('pass_within') or {}).get('10'))} / {pct((g.get('pass_within') or {}).get('15'))} / {pct((g.get('pass_within') or {}).get('21'))} |",
             f"| Median days to pass (of those that pass) | {num(s['median_days_to_pass'], 0)} | {num(g['median_days_to_pass'], 0)} |",
             f"| Blow rate / not passed by day 21 | {pct(s['blow_rate'])} / {pct(s['timeout_rate'])} | {pct(g['blow_rate'])} / {pct(g['timeout_rate'])} |",
             f"| Intraday dip to the floor during the evaluation (information) | {pct(s['eval_dip_rate'])} of attempts | {pct(g['eval_dip_rate'])} |",
             f"| Pass % if such a dip failed the account (information) | {pct(s['pass_rate_no_dip'])} | {pct(g['pass_rate_no_dip'])} |",
             f"| Funded survival % over 60 days, at funded size | {pct(s['funded_survival'])} | {pct(g['funded_survival'])} |",
             f"| Funded accounts with at least one payout | {pct(s['funded_any_payout'])} | {pct(g['funded_any_payout'])} |",
             f"| Expected payout per funded account (trader's share, 60 days) | {usd(s['expected_payout'])} | {usd(g['expected_payout'])} |",
             f"| Funded trades cut by the funded size limit | {pct(s['funded_clip_rate'])} | {pct(g['funded_clip_rate'])} |",
             f"| Intraday dip to the floor while funded (information) | {pct(s['funded_dip_rate'])} of accounts | {pct(g['funded_dip_rate'])} |",
             f"| **EV per attempt (at $99)** | **{usd(s['ev'], True)}** | {usd(g['ev'], True)} |", ""]
        if lh:
            X += [f"- **With 120 trading days instead of 21 (information only, fails Connor's speed rule):** pass rate {pct(lh['pass_rate'])}, "
                  f"median {num(lh['median_days_to_pass'], 0)} days to pass."]
        X += [f"- **Matched zero-edge baseline (21 days):** passes {pct(v['zero_edge']['pass_rate'])} of the time; this strategy is "
              f"{100 * v['edge_over_zero_edge']:+.0f} points from it.",
              f"- **Deflated Sharpe:** {num(v['dsr'].get('dsr'))} with {v['dsr'].get('n_trials')} lifetime trials. **PBO:** {num(v['pbo'].get('pbo'))}.",
              f"- **Look-ahead check (bars and breadth inputs):** {'passed' if v['lookahead_ok'] else 'FAILED'}."]
        if v.get("eval_size_only"):
            X += ["- **FLAG: does not work at the funded size limits** (it loses money there or rarely reaches a payout)."]
        if v["generous_only"]:
            X += ["- **FLAG: passes only if the drawdown floor locks at the starting balance.**"]
        X += ["", "| Gate (strict reading) | Met? |", "|---|---|"]
        X += [f"| {GATE_NAMES[k]} | {'yes' if ok is True else ('cannot tell' if ok is None else '**no**')} |"
              for k, ok in v["gates_strict"].items() if k != "all"]
        X += ["", "| Stress test (validation data, evaluation size) | Trades | Result after costs | Still profitable? |", "|---|---|---|---|"]
        X += [f"| {t['test']} | {t['trades'] if t['trades'] is not None else '-'} | {usd(t['net'], True)} | {'yes' if t['ok'] else '**no**'} |"
              for t in v["stress"]]
        X += ["", "| Removal test: component removed | Trades | Result after costs | EV | Keep it? |", "|---|---|---|---|---|"]
        X += [f"| {t['removed']} | {t['trades']} | {usd(t['net'], True)} | {usd(t['ev'], True)} | "
              f"{'' if 'keep' not in t else ('yes: worse without it' if t['keep'] else '**no: not worse without it**')} |" for t in v["removal"]]
        X += ["", f"- **LuxAlgo prop-firm-sim cross-check:** {v.get('luxalgo') or 'not run (only finalists that meet every gate are cross-checked).'}"]
        return X + [""]

    L += ["## 6. Finalists that met every gate", ""]
    if not winners:
        L += ["**None passed.**" if (V is not None or A is not None) else "Validation has not run.", ""]
    for v in winners:
        L += card(v)
    L += ["## 7. Near-misses (NOT winners)", ""]
    near = [v for v in (V or []) if not v["winner"]]
    if not near:
        L += ["No strategy reached validation, so there are no validation near-misses." if A is not None else "Validation has not run.", ""]
    for v in near:
        tag = " **Would pass the pass-rate gate with 120 days, which FAILS Connor's 21-day speed rule.**" if v.get("passes_only_with_more_time") else ""
        L += [f"**NOT A WINNER. Failed: {', '.join(_failed(v))}.**{tag}", ""] + card(v)
    killed_c = [r for r in (C or []) if not r["advance"] and r.get("chosen_risk")]
    if killed_c:
        L += ["### Killed in Stage C on screening data (NOT winners; never reached validation)", "",
              "| Market | Setup | Filters | Exit | Best setting | Eval pass in 21 days | EV | Pass rate with 120 days (information; fails the speed rule) |",
              "|---|---|---|---|---|---|---|---|"]
        for r in killed_c:
            k, ih = r["chosen_risk"], r.get("info_long_horizon") or {}
            L.append(f"| {r['instrument']} | {r['setup']} ({_params(r['setup_params'])}) | {_filters(r['filters'])} | {_exit(r['chosen_exit'])} | {_risk(k)} | "
                     f"{pct(k['pass_rate'])} | {usd(k['ev'], True)} | {pct(ih.get('pass_rate'))} |")
        L.append("")
    return "\n".join(L)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="config/overnight.yaml")
    ap.add_argument("--out", required=True)
    ap.add_argument("--append", default=None, help="Markdown file whose text is added at the end (hand-written sections)")
    ap.add_argument("--summary", default=None, help="text file with the section 1 paragraph when nothing passed")
    ap.add_argument("--data-issues", default=None, help="text file with the data-issues paragraph for section 2")
    ap.add_argument("--blocked", default=None, help="text file with the bottom line when the run could not start")
    args = ap.parse_args(argv)
    rd = lambda p: resolve(p).read_text(encoding="utf-8").strip() if p else None
    text = build(args.config, rd(args.blocked))
    text = text.replace("__SUMMARY__", rd(args.summary) or "**No.** Nothing met every gate under the strict reading.")
    text = text.replace("__DATA_ISSUES__", rd(args.data_issues) or "")
    if args.append:
        text += "\n" + rd(args.append)
    resolve(args.out).write_text(text + "\n", encoding="utf-8")
    print(f"wrote {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
