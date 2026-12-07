"""Round 2 report builder: tables from the funnel's stage files, narrative from narrative.json in the run folder.

    uv run python -m research.round2_report            # writes docs/RESEARCH_REPORT_ROUND2_<date>.md

Every number in a table comes from research/runs/2026-12-06-round2/*.json. The narrative file holds the sections
a script cannot write (summary, what the results mean, decisions made without Connor, next steps).
"""
from __future__ import annotations

import json
import sys
from collections import Counter, defaultdict

from config.loader import load_yaml, resolve
from research import round2 as r2

CFG = "config/round2.yaml"
MARKETS = ["MES", "MNQ", "MYM", "M2K", "MCL"]
SOURCES = {"xmkt": "lead-lag and pairs literature; claude-trading-skills pair-trade-screener; vectorbt PairsTrading",
           "xsec": "Vibe-Trading alpha library (alpha101 #2, #33, #34, #38)", "sess": "session-range practice (Connor's list)",
           "event": "Fed, BLS and EIA official calendars", "imom": "Zarattini, Aziz and Barbon (2024)",
           "regime": "claude-trading-skills (market-environment-analysis, crypto-regime-analyzer)",
           "ml": "scikit-learn gradient boosting (own design)", "kronos": "reference/Kronos (Kronos-mini)",
           "other": "Heston, Korajczyk and Sadka (2010)"}


def money(x, d=0):
    return "n/a" if x is None else f"{'-' if x < 0 else ''}${abs(x):,.{d}f}"


def pct(x, d=0):
    return "n/a" if x is None else f"{100 * x:.{d}f}%"


def num(x, d=2):
    return "n/a" if x is None else f"{x:.{d}f}"


def par(d: dict) -> str:
    return ", ".join(f"{k}={v}" for k, v in d.items()) or "-"


def flt(f) -> str:
    return " + ".join(f"{a}:{b}" for a, b in f) or "none"


def ex(e) -> str:
    if not e:
        return "n/a"
    k = e["kind"]
    return {"bracket": lambda: f"stop {e['stop']} ADR, target {e['rr']}x", "trail": lambda: f"trailing stop {e['stop']} ADR",
            "time": lambda: f"stop {e['stop']} ADR, exit after {e['hold_min']} min", "session": lambda: f"stop {e['stop']} ADR, hold to close"}[k]()


def tm_label(tf, sf) -> str:
    """day-trader-skill Time Machine verdict for an equal stop and target (break-even 50%)."""
    if tf is None or sf is None or tf + sf == 0:
        return "n/a"
    gap = 100 * (tf / (tf + sf) - 0.5)
    return f"{gap:+.1f} pts ({'coin flip' if abs(gap) < 5 else 'leans' if abs(gap) < 15 else 'strong'})"


def load(run_dir, name):
    p = run_dir / f"{name}.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def build() -> str:
    cfg, th = load_yaml(CFG), load_yaml("config/thresholds.yaml")
    rd = resolve(cfg["run_dir"])
    A, B, C, V = (load(rd, f"stage_{s}") or [] for s in "ABCV")
    meta, fam_used = load(rd, "meta") or {}, load(rd, "family_trials") or {}
    N = load(rd, "narrative") or {}
    life = json.loads(resolve(cfg["lifetime_ledger"]).read_text(encoding="utf-8"))
    lifetime = sum(len(v) for v in life.values())
    used = sum(sum(v.values()) for v in fam_used.values())
    winners = [v for v in V if v.get("winner")]
    L: list[str] = []
    add = L.append

    add(f"# Research report, Round 2 ({N.get('date', '2026-12-06')})")
    add("")
    add("## 1. Summary")
    add("")
    add(N.get("summary", "(summary not written)"))
    add("")

    # ------------------------------------------------------------------ 2
    add("## 2. Rule fix and the gates used")
    add("")
    add(N.get("rule_fix", ""))
    add("")
    add("| Gate | Value used in this round |")
    add("|---|---|")
    add("| Account | TradeDay FastPass 50K EOD: $3,000 target, $2,000 end-of-day trailing drawdown, 45% consistency, 3 minimum days, 50 micros; funded: 20 micros +10 per $2,000 of profit, 5 profitable days of $150+ per payout, $250 to $1,500 per payout, 80/20 split |")
    add("| Intraday dip to the drawdown floor | **Hard fail**, evaluation and funded (the floor still trails only at the close) |")
    add("| Drawdown lock at the starting balance | Unknown: both readings reported; headline = strict (keeps trailing) |")
    add(f"| Speed gate | {pct(th['min_mc_pass_rate'])} or more of simulated evaluations pass within {th['max_eval_days']} trading days; later = fail |")
    add(f"| Activity gate | {th['min_trades_per_day']:g} trade per trading day or more on average, validation data |")
    add("| Recency gate | profit after costs on the last 12 months of validation data |")
    add(f"| Out-of-sample trades | {th['min_oos_trades']} or more, with profit after costs |")
    add(f"| Edge over the matched zero-edge baseline | pass rate {pct(th['min_edge_over_zero_edge_pass_rate'])} points higher, same horizons |")
    add(f"| Deflated Sharpe | {th['min_deflated_sharpe_prob']} or more, with the lifetime trial count ({lifetime}) |")
    add(f"| PBO | {th['max_pbo']} or less |")
    add("| EV per attempt | positive at the $99 price |")
    add("| Funded stage | 60 trading days, funded size limits |")
    add("| Costs | $1.50 per micro round turn, 1 tick of slippage per side |")
    add("| Sizing | per-trade risk $200 / $300 / $400 including slippage; up to 50 micros in the evaluation |")
    add("| Data | first 40% of days screening, next 40% validation, last 20% holdout (locked, never loaded) |")
    add("")

    # ------------------------------------------------------------------ 3
    add("## 3. Idea bank")
    add("")
    add("Pre-registered in `research/IDEA_BANK_ROUND2.md` (commit `a75c79d`) before any Round 2 result.")
    add("")
    add("| Family | Source | Setups | Trials allocated | Trials used (A / B / C / D) | Total used |")
    add("|---|---|---|---|---|---|")
    for fam, name in r2.FAMILIES.items():
        setups = [s for s, v in r2.SETUPS2.items() if v[3] == fam]
        u = fam_used.get(fam, {})
        add(f"| {name} | {SOURCES[fam]} | {', '.join(f'`{s}`' for s in setups) or 'filter `event:avoid` only'} | {cfg['family_budget'][fam]} | "
            f"{u.get('A', 0)} / {u.get('B', 0)} / {u.get('C', 0)} / {u.get('D', 0)} | {sum(u.values())} |")
    add(f"| **Total** | | {len(r2.SETUPS2)} setups | {sum(cfg['family_budget'].values())} (of 677) | | **{used}** |")
    add("")
    add(f"Lifetime trials on this dataset: **{lifetime}** of 1,000 (323 before Round 2, {used} in Round 2).")
    add("")
    add(N.get("idea_bank_notes", ""))
    add("")

    # ------------------------------------------------------------------ 4
    add("## 4. Funnel counts")
    add("")
    add("Stage A tested each setup alone on screening data against the same entries with a random direction.")
    add("")
    add("| Family | Variants x markets registered | Dropped by the activity pre-check (not run) | Run in Stage A | Lift z of 2 or more | Advanced from A | Advanced from B | Advanced from C | Winners |")
    add("|---|---|---|---|---|---|---|---|---|")
    for fam, name in r2.FAMILIES.items():
        rows = [r for r in A if r.get("family") == fam]
        if not rows:
            add(f"| {name} | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |")
            continue
        run_ = [r for r in rows if not r["precheck_dropped"]]
        add(f"| {name} | {len(rows)} | {len(rows) - len(run_)} | {len(run_)} | {sum(1 for r in run_ if (r['z'] or -9) >= 2)} | "
            f"{sum(1 for r in rows if r['advance'])} | {sum(1 for r in B if r.get('family') == fam and r['advance'])} | "
            f"{sum(1 for r in C if r.get('family') == fam and r['advance'])} | {sum(1 for v in winners if v.get('family') == fam)} |")
    run_all = [r for r in A if not r["precheck_dropped"]]
    add(f"| **Total** | {len(A)} | {len(A) - len(run_all)} | {len(run_all)} | {sum(1 for r in run_all if (r['z'] or -9) >= 2)} | "
        f"{sum(1 for r in A if r['advance'])} | {sum(1 for r in B if r['advance'])} | {sum(1 for r in C if r['advance'])} | {len(winners)} |")
    add("")
    add("Stage A by market (setups run / advanced):")
    add("")
    add("| Family | " + " | ".join(MARKETS) + " |")
    add("|---|" + "---|" * len(MARKETS))
    for fam, name in r2.FAMILIES.items():
        cells = []
        for m in MARKETS:
            rows = [r for r in A if r.get("family") == fam and r["instrument"] == m and not r["precheck_dropped"]]
            cells.append(f"{len(rows)} / {sum(1 for r in rows if r['advance'])}" if rows else "-")
        add(f"| {name} | " + " | ".join(cells) + " |")
    add("")
    add("Why setups died in Stage A (a setup can fail several tests):")
    add("")
    why = Counter()
    for r in A:
        for k in r["killed_by"]:
            k = "dropped by the activity pre-check (signals cannot give 1 trade a day)" if k.startswith("pre-check") else k
            k = "passed Stage A but the family cap had no room for another full run" if k.startswith("passed Stage A") else k
            why[k] += 1
    add("| Reason | Setups |")
    add("|---|---|")
    for k, n in why.most_common():
        add(f"| {k} | {n} |")
    add("")
    add("### Stage A detail: every setup, best lift first")
    add("")
    add("Lift = expectancy per trade before costs minus the random-direction baseline, at 1 contract. z = lift in standard errors. "
        "Target-first rates are the Time Machine numbers (equal stop and target, so break-even is 50%).")
    add("")
    add("| Family | Market | Setup | Parameters | Trades / day | Trades | Gross exp. | Net exp. | Lift | z | Target first (setup / random) | Time Machine verdict | Result |")
    add("|---|---|---|---|---|---|---|---|---|---|---|---|---|")
    for r in sorted(run_all, key=lambda r: -(r["z"] if r["z"] is not None else -99)):
        res = "**advanced**" if r["advance"] else "; ".join(r["killed_by"])[:140]
        add(f"| {r.get('family')} | {r['instrument']} | `{r['setup']}` | {par(r['setup_params'])} | {num(r['trades_per_day'])} | {r['trades']} | "
            f"{money(r['gross_exp'], 2)} | {money(r['net_exp'], 2)} | {money(r['lift'], 2)} | {num(r['z'])} | "
            f"{pct(r['target_first'])} / {pct(r['base_target_first'])} | {tm_label(r['target_first'], r['stop_first'])} | {res} |")
    add("")
    dropped = defaultdict(list)
    for r in A:
        if r["precheck_dropped"]:
            dropped[(r["setup"], par(r["setup_params"]))].append(f"{r['instrument']} ({r['signal_days']:.2f})")
    if dropped:
        add("Dropped by the activity pre-check (most trades a day the raw signals could give, in brackets; not run, not trials):")
        add("")
        add("| Setup | Parameters | Markets |")
        add("|---|---|---|")
        for (s, p_), ms in dropped.items():
            add(f"| `{s}` | {p_} | {', '.join(ms)} |")
        add("")

    if B:
        add("### Stage B: context filters (screening data)")
        add("")
        add("EV = expected value per FastPass attempt at $300 risk per trade (39-day evaluation, intraday dip = fail, then 60 funded days).")
        add("")
        add("| Market | Setup | No filter: trades/day, net exp., EV | Filters that helped | Chosen | Chosen: trades/day, net exp., EV | Result |")
        add("|---|---|---|---|---|---|---|")
        for b in B:
            helped = [f"{flt(s['filters'])} (EV {money(s['ev'])})" for s in b["singles"] if s.get("helps")]
            c_ = b["chosen"]
            add(f"| {b['instrument']} | `{b['setup']}` {par(b['setup_params'])} | {num(b['base']['trades_per_day'])}, {money(b['base']['net_exp'], 2)}, {money(b['base']['ev'])} | "
                f"{'; '.join(helped) or 'none'} | {flt(b['chosen_filters'])} | {num(c_['trades_per_day'])}, {money(c_['net_exp'], 2)}, {money(c_['ev'])} | "
                f"{'advanced' if b['advance'] else '; '.join(b['killed_by'])} |")
        add("")
    if C:
        add("### Stage C: exits, sizing and daily risk rules (screening data)")
        add("")
        add("| Market | Setup | Filters | Chosen exit (plateau EV) | Chosen sizing | Eval pass in 39 days | Blown / timed out | Funded blown | Mean payout | EV | Result |")
        add("|---|---|---|---|---|---|---|---|---|---|---|")
        for c in C:
            r = c.get("chosen_risk")
            if not r:
                add(f"| {c['instrument']} | `{c['setup']}` | {flt(c['filters'])} | {ex(c.get('chosen_exit'))} | n/a | n/a | n/a | n/a | n/a | n/a | {'; '.join(c['killed_by'])} |")
                continue
            sz = f"${r['risk_per_trade_usd']} risk, cap {money(r['daily_profit_cap_usd']) if r['daily_profit_cap_usd'] else 'none'}, reserve {money(r['payout_reserve'])}"
            add(f"| {c['instrument']} | `{c['setup']}` {par(c['setup_params'])} | {flt(c['filters'])} | {ex(c['chosen_exit'])} ({money(c['exit_plateau_ev'])}) | {sz} | "
                f"{pct(r['pass_rate'])} | {pct(r['blow_rate'])} / {pct(r['timeout_rate'])} | {pct(r['funded_blow'])} | {money(r['payout'])} | {money(r['ev'])} | "
                f"{'advanced to validation' if c['advance'] else '; '.join(c['killed_by'])} |")
        add("")

    # ------------------------------------------------------------------ 5
    add("## 5. Finalists")
    add("")
    add(N.get("finalists", "**None passed.**" if not winners else ""))
    add("")
    for v in V:
        if v.get("not_completed"):
            add(f"- {v['instrument']} `{v['setup']}`: not completed ({v['not_completed']}). Not a winner.")
            continue
        s, g, o = v["strict"], v["generous"], v["oos"]
        tag = "WINNER (meets every gate under the strict reading)" if v["winner"] else "NOT A WINNER"
        add(f"### {v['instrument']} `{v['setup']}` ({par(v['setup_params'])}): {tag}")
        add("")
        add(f"- **Rules:** `{v['setup']}` with {par(v['setup_params'])}; filters {flt(v['filters'])}; exit {ex(v['exit'])}; "
            f"risk ${v['risk']['risk_per_trade_usd']} per trade, daily profit cap {money(v['risk']['daily_profit_cap_usd']) if v['risk']['daily_profit_cap_usd'] else 'none'}, "
            f"payout reserve {money(v['risk']['payout_reserve'])}.")
        add(f"- **Out of sample (validation data, walk-forward):** {o['trades']} trades at 1 contract, net {money(o['net_pnl'])}; at evaluation size "
            f"{o['trades_sized']} trades ({num(o['active'])} a day, average {num(o['avg_size_eval'], 1)} contracts), net {money(o['net_at_eval_size'])}; "
            f"at funded size net {money(o['net_at_funded_size'])} (average {num(o['avg_size_funded'], 1)} contracts). "
            f"Last 12 months: {money(o['recent_net'])} on {o['recent_trades']} trades.")
        add("")
        add("| FastPass simulation (validation trades) | Strict: floor keeps trailing (headline) | Generous: floor locks at the starting balance |")
        add("|---|---|---|")
        add(f"| **Evaluation pass % within 39 trading days** | **{pct(s['pass_rate'])}** (95% interval {pct(s['pass_ci95'][0])} to {pct(s['pass_ci95'][1])}) | {pct(g['pass_rate'])} |")
        add(f"| Median trading days to pass | {num(s['median_days_to_pass'], 0)} | {num(g['median_days_to_pass'], 0)} |")
        add(f"| Blow rate / not passed by day 39 | {pct(s['blow_rate'])} / {pct(s['timeout_rate'])} | {pct(g['blow_rate'])} / {pct(g['timeout_rate'])} |")
        add(f"| Attempts that failed on an intraday dip to the floor | {pct(s['eval_dip_rate'])} | {pct(g['eval_dip_rate'])} |")
        add(f"| Funded survival over 60 days | {pct(s['funded_survival'])} | {pct(g['funded_survival'])} |")
        add(f"| Funded accounts with a payout / mean payouts per account | {pct(s['funded_any_payout'])} / {num(s['funded_payout_count'])} | {pct(g['funded_any_payout'])} / {num(g['funded_payout_count'])} |")
        add(f"| Mean payout per funded account (trader's 80%) | {money(s['expected_payout'])} | {money(g['expected_payout'])} |")
        add(f"| Average contracts, evaluation / funded | {num(s['avg_qty_eval'], 1)} / {num(s['avg_qty_funded'], 1)} | {num(g['avg_qty_eval'], 1)} / {num(g['avg_qty_funded'], 1)} |")
        add(f"| **EV per attempt at $99** | **{money(s['ev'])}** | {money(g['ev'])} |")
        add("")
        z = v["zero_edge"]
        add(f"- **Zero-edge baseline (same trades, direction mirrored, same horizons):** passes {pct(z['pass_rate'])}; the strategy is {100 * v['edge_over_zero_edge']:+.0f} points away from it (gate: +20).")
        d, pb = v["dsr"], v["pbo"]
        add(f"- **Deflated Sharpe:** {num(d.get('dsr'), 3)} with {d.get('n_trials')} lifetime trials (daily Sharpe {num(d.get('sharpe'), 3)}, benchmark {num(d.get('sr_benchmark'), 3)}; gate 0.95). "
            f"**PBO:** {num(pb.get('pbo'))} over {pb.get('n_variants')} exit variants (gate 0.50 or less).")
        add(f"- **Look-ahead check** (same trades when all later data, including other markets' data, is removed): {'passed' if v['lookahead_ok'] else 'FAILED'}.")
        add(f"- **Stress:** " + "; ".join(f"{x['test']}: {money(x['net'])} ({'ok' if x['ok'] else 'FAIL'})" for x in v["stress"]) + f". Overall: {'passed' if v['stress_ok'] else 'FAILED'}.")
        if v.get("long_horizon"):
            add(f"- With 120 trading days instead of 39 (information only): pass rate {pct(v['long_horizon']['pass_rate'])}.")
        gs = v["gates_strict"]
        names = {"oos_trades": "200+ trades", "oos_profit": "profit after costs", "pass_rate": "60% pass in 39 days", "edge_over_zero_edge": "+20 points over zero edge",
                 "deflated_sharpe": "Deflated Sharpe", "pbo": "PBO", "positive_ev": "positive EV", "activity": "1 trade a day", "recency": "last 12 months profitable"}
        add("- **Gates (strict reading):** " + "; ".join(f"{names[k]}: {'met' if gs[k] else 'NOT met'}" for k in names) + ".")
        add("")
        add("Removal tests (validation data, at evaluation size):")
        add("")
        add("| Removed | Trades | Net | Trades / day | Eval pass | EV | Keep the component? |")
        add("|---|---|---|---|---|---|---|")
        for x in v["removal"]:
            add(f"| {x['removed']} | {x['trades']} | {money(x['net'])} | {num(x['active'])} | {pct(x['pass_rate'])} | {money(x['ev'])} | "
                f"{'' if 'keep' not in x else ('yes: worse without it' if x['keep'] else 'no: not worse without it')} |")
        add("")
        add(f"LuxAlgo prop-firm-sim cross-check: {N.get('luxalgo', 'not run: no finalist met the gates.')}")
        add("")

    # ------------------------------------------------------------------ 6-9
    for title, key in (("## 6. Near-misses (NOT winners)", "near_misses"), ("## 7. Which families showed any signal", "signals"),
                       ("## 8. Decisions made without Connor", "decisions"), ("## 9. Recommended next steps", "next_steps")):
        add(title)
        add("")
        if key == "signals":
            add("Screening data, Stage A, before costs unless stated. \"Both halves\" = lift positive in the first and the second half of the screening period.")
            add("")
            add("| Family | Setups run | Best z (market, setup) | z of 2+ | z of 1+ and both halves positive | Profitable after costs at 1 contract | Median z |")
            add("|---|---|---|---|---|---|---|")
            for fam, name in r2.FAMILIES.items():
                rows = [r for r in run_all if r.get("family") == fam and r["z"] is not None]
                if not rows:
                    add(f"| {name} | 0 | - | - | - | - | - |")
                    continue
                best = max(rows, key=lambda r: r["z"])
                zs = sorted(r["z"] for r in rows)
                add(f"| {name} | {len(rows)} | {num(best['z'])} ({best['instrument']} `{best['setup']}` {par(best['setup_params'])}) | {sum(1 for r in rows if r['z'] >= 2)} | "
                    f"{sum(1 for r in rows if r['z'] >= 1 and (r['lift_h1'] or -1) > 0 and (r['lift_h2'] or -1) > 0)} | "
                    f"{sum(1 for r in rows if r['net_exp'] > 0)} | {num(zs[len(zs) // 2])} |")
            add("")
        add(N.get(key, "(not written)"))
        add("")
    return "\n".join(L).rstrip() + "\n"


def main() -> int:
    cfg = load_yaml(CFG)
    n = load(resolve(cfg["run_dir"]), "narrative") or {}
    out = resolve(f"docs/RESEARCH_REPORT_ROUND2_{n.get('date', '2026-12-06')}.md")
    out.write_text(build(), encoding="utf-8")
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
