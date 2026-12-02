"""Morning report for the overnight funnel: reads research/runs/<run>/stage_*.json and writes Markdown.

    uv run python -m research.overnight_report --config config/overnight.yaml --out docs/RESEARCH_REPORT_2026-12-02.md

Works on a partial run: stages without a result file are reported as not run.
"""
from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

from config.loader import ROOT, load_yaml, resolve
from data import spend
from research import compose as cp
from research.idea_bank import SETUPS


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
    return "n/a" if x is None else f"{x:.{nd}f}"


def _params(d: dict) -> str:
    return ", ".join(f"{k}={v}" for k, v in d.items()) or "-"


def _filters(f: list) -> str:
    return " + ".join(f"{a}:{b}" for a, b in f) or "none"


def _exit(e: dict) -> str:
    return e["kind"] + " (" + _params({k: v for k, v in e.items() if k != "kind"}) + ")"


def _risk(r: dict) -> str:
    cap = "none" if r["daily_profit_cap_usd"] is None else usd(r["daily_profit_cap_usd"])
    stop = "none" if r["daily_loss_stop"] is None else usd(r["daily_loss_stop"])
    return f"{r['qty']} contract(s); daily profit cap {cap}; daily loss stop {stop}; payout reserve {usd(r['payout_reserve'])}"


GATE_NAMES = {"oos_trades": "200+ out-of-sample trades", "oos_profit": "profit after costs", "pass_rate": "pass rate 60%+",
              "edge_over_zero_edge": "20+ points over zero-edge", "deflated_sharpe": "Deflated Sharpe 0.95+",
              "pbo": "PBO 0.50 or less", "positive_ev": "EV above $0"}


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
    by = Counter()
    for e in entries:
        by[e["schema"]] += float(e["cost_usd"])
    L = ["| | USD |", "|---|---|", f"| Databento credits at the start of the project | {lim['credits_usd']:.2f} |"]
    for k, v in sorted(by.items()):
        L.append(f"| Spent on {k} data ({sum(1 for e in entries if e['schema'] == k)} downloads) | {v:.2f} |")
    L += [f"| **Total spent** | **{done:.2f}** |", f"| **Credits remaining** | **{lim['credits_usd'] - done:.2f}** |"]
    return L


def build(config_path: str, blocked: str | None = None) -> str:
    cfg = load_yaml(config_path)
    d = resolve(cfg["run_dir"])
    A, B, C, V, meta = (_load(d, n) for n in ("stage_A", "stage_B", "stage_C", "stage_V", "meta"))
    trials = sum(len(v) for v in (_load(d, "trials") or {}).values())
    winners = [v for v in (V or []) if v["winner"]]
    L = [f"# RESEARCH REPORT: overnight run {Path(cfg['run_dir']).name}", "",
         f"Gate profile: **TradeDay FastPass 50K End of Day** (the only one for this run). Data source: {cfg['data']['source']}. "
         "The holdout (last 20% of each instrument's days) was not opened.", "", "## 1. Bottom line", ""]
    if blocked:
        L += [blocked, ""]
    elif V is None:
        L += ["**The run is not finished.** " + ", ".join(f"Stage {s}: {'done' if x is not None else 'not run'}"
                                                         for s, x in zip("ABCV", (A, B, C, V))) + ".", ""]
    elif winners:
        L += [f"**{len(winners)} strategy(ies) met every gate under the strict reading** on out-of-sample validation "
              "data. They are candidates, not proven: the holdout has not been used. Details in section 5.", ""]
    else:
        L += ["**Nothing passed.** No strategy met every gate under the strict reading on out-of-sample validation "
              "data. Section 6 lists the near-misses; none of them is a winner.", ""]

    # ------------------------------------------------------------ feasibility and data
    L += ["## 2. Feasibility and data spend", ""]
    feas = ROOT / "docs" / "FEASIBILITY.md"
    if feas.exists():
        line = next((x for x in feas.read_text(encoding="utf-8").splitlines() if x.startswith("**") and "products pass" in x), None)
        L += [(line or "See the file.") + " Full tables: `docs/FEASIBILITY.md`.", ""]
    else:
        L += ["The feasibility screen has not been written yet.", ""]
    L += _spend_lines() + ["", "Every purchase is listed in `docs/DATA_SPEND.md`.", ""]
    if meta:
        L += ["Days per instrument in this run:", "", "| Instrument | Screening | Validation | Holdout (locked) |", "|---|---|---|---|"]
        L += [f"| {s} | {m['screen_days']} | {m['valid_days']} | {m['holdout_days']} |" for s, m in meta["instruments"].items()] + [""]

    # ------------------------------------------------------------ funnel summary
    n_setups = len(cp.MENU_SETUPS)
    n_var = sum(len(v) for v, _ in cp.MENU_SETUPS.values())
    L += ["## 3. Everything tried", "",
          f"- **Ideas in the bank:** {n_setups} entry setups ({n_var} variants), {len(cp.MENU_FILTERS)} filter states in 8 "
          f"families, {len(cp.MENU_EXITS)} exits in 4 templates, plus daily risk settings. Pre-registered in `research/IDEA_BANK.md`.",
          f"- **Trials used:** {trials:,} of a budget of {cfg['trial_budget']:,}. Every one counts toward the Deflated Sharpe.", ""]
    if A is not None:
        L += ["| Stage | Entered | Advanced | Died | Main reasons for dying |", "|---|---|---|---|---|"]
        for name, rows in (("A: entry setups", A), ("B: context filters", B), ("C: exits and daily risk", C)):
            if rows is None:
                L.append(f"| {name} | not run | | | |")
                continue
            dead = Counter(w for r in rows for w in r["killed_by"])
            why = "; ".join(f"{w} ({n})" for w, n in dead.most_common(4)) or "-"
            adv = sum(1 for r in rows if r["advance"])
            L.append(f"| {name} | {len(rows)} | {adv} | {len(rows) - adv} | {why} |")
        if V is not None:
            dead = Counter(w for v in V if not v["winner"] for w in _failed(v))
            L.append(f"| V: validation, stress, prop fit, statistics | {len(V)} | {len(winners)} | {len(V) - len(winners)} | "
                     + ("; ".join(f"{w} ({n})" for w, n in dead.most_common(5)) or "-") + " |")
        L += ["", "A setup can fail several Stage A tests at once, so the reasons add up to more than the number that died.", ""]

    # ------------------------------------------------------------ stage tables
    L += ["## 4. Results by stage", "",
          "This shows where any edge comes from: the setup (A), the filters (B) or the exits and risk rules (C).", ""]
    if A is None:
        L += ["No stage has run.", ""]
    else:
        L += ["### Stage A: entry setups against matched random direction (screening data, 1 contract)", "",
              "Lift is expectancy before costs minus the random baseline, in standard errors (z). Target-first and "
              "stop-first are the Time Machine counts with the fixed Stage A exit.", "",
              "| Instrument | Setup | Parameters | Trades | Target first | Stop first | Expectancy before costs | After costs | Random baseline | Lift (z) | Result |",
              "|---|---|---|---|---|---|---|---|---|---|---|"]
        for r in sorted(A, key=lambda r: -(r["z"] if r["z"] is not None else -99)):
            res = "**advanced**" if r["advance"] else "killed: " + "; ".join(r["killed_by"])
            L.append(f"| {r['instrument']} | {r['setup']} | {_params(r['setup_params'])} | {r['trades']} | {pct(r['target_first'])} | "
                     f"{pct(r['stop_first'])} | {usd(r['gross_exp'], True)} | {usd(r['net_exp'], True)} | {usd(r['base_gross_exp'], True)} | "
                     f"{num(r['z'])} | {res} |")
        L.append("")
    if B:
        L += ["### Stage B: context filters (screening data)", "",
              "EV = expected value per FastPass attempt from the two-stage simulation, at the reference size.", "",
              "| Instrument | Setup | No filter: trades / after-cost expectancy / EV | Filters that helped | Chosen | Chosen: trades / expectancy / EV | Result |",
              "|---|---|---|---|---|---|---|"]
        for r in B:
            helped = ", ".join(f"{_filters(s['filters'])} ({usd(s['ev'])})" for s in r["singles"] if s["helps"]) or "none"
            b, c = r["base"], r["chosen"]
            res = "**advanced**" if r["advance"] else "killed: " + "; ".join(r["killed_by"])
            L.append(f"| {r['instrument']} | {r['setup']} ({_params(r['setup_params'])}) | {b['trades']} / {usd(b['net_exp'], True)} / {usd(b['ev'])} | "
                     f"{helped} | {_filters(r['chosen_filters'])} | {c['trades']} / {usd(c['net_exp'], True)} / {usd(c['ev'])} | {res} |")
        L.append("")
    if C:
        L += ["### Stage C: exits and daily risk rules (screening data)", "",
              "| Instrument | Setup | Filters | Chosen exit | EV on the exit plateau | Chosen daily risk rules | EV | Eval pass | Result |",
              "|---|---|---|---|---|---|---|---|---|"]
        for r in C:
            k = r["chosen_risk"]
            res = "**finalist**" if r["advance"] else "killed: " + "; ".join(r["killed_by"])
            L.append(f"| {r['instrument']} | {r['setup']} ({_params(r['setup_params'])}) | {_filters(r['filters'])} | {_exit(r['chosen_exit'])} | "
                     f"{usd(r['exit_plateau_ev'])} | {_risk(k) if k else 'n/a'} | {usd(k['ev']) if k else 'n/a'} | "
                     f"{pct(k['pass_rate']) if k else 'n/a'} | {res} |")
        L.append("")

    # ------------------------------------------------------------ finalists
    def card(v: dict) -> list[str]:
        fam = SETUPS[v["setup"]]
        s, g, o = v["strict"], v["generous"], v["oos"]
        X = [f"### {v['instrument']}: {fam[0]}", "",
             f"- **Entry:** {fam[3]} Parameters: {_params(v['setup_params'])}.",
             f"- **Filters:** {_filters(v['filters'])}.",
             f"- **Exit:** {_exit(v['exit'])}.",
             f"- **Daily risk rules:** {_risk(v['risk'])}.",
             f"- **Out-of-sample (validation, walk-forward):** {o['trades']} trades, {usd(o['net_at_size'], True)} after costs at this "
             f"size, win rate {pct(o.get('win_rate'))}, annualised Sharpe {num(o['sharpe_annual'])}.", "",
             "| FastPass 50K two-stage simulation | Strict reading | Generous reading |", "|---|---|---|",
             f"| Evaluation pass % | {pct(s['pass_rate'])} | {pct(g['pass_rate'])} |",
             f"| Evaluation blown / timed out | {pct(s['blow_rate'])} / {pct(s['timeout_rate'])} | {pct(g['blow_rate'])} / {pct(g['timeout_rate'])} |",
             f"| Funded survival % (over the funded horizon) | {pct(s['funded_survival'])} | {pct(g['funded_survival'])} |",
             f"| Funded accounts with at least one payout | {pct(s['funded_any_payout'])} | {pct(g['funded_any_payout'])} |",
             f"| Expected payout per funded account | {usd(s['expected_payout'])} | {usd(g['expected_payout'])} |",
             f"| **EV per attempt (at $99)** | **{usd(s['ev'], True)}** | {usd(g['ev'], True)} |", "",
             f"- **Matched zero-edge baseline:** passes {pct(v['zero_edge']['pass_rate'])} of the time; this strategy is "
             f"{100 * v['edge_over_zero_edge']:+.0f} points from it.",
             f"- **Deflated Sharpe:** {num(v['dsr'].get('dsr'))} with {v['dsr'].get('n_trials')} trials. **PBO:** {num(v['pbo'].get('pbo'))}.",
             f"- **Look-ahead check:** {'passed' if v['lookahead_ok'] else 'FAILED'}.", "",
             "| Gate (strict reading) | Met? |", "|---|---|"]
        X += [f"| {GATE_NAMES[k]} | {'yes' if ok is True else ('cannot tell' if ok is None else '**no**')} |"
              for k, ok in v["gates_strict"].items() if k != "all"]
        X += ["", "| Stress test (validation data) | Trades | Result after costs | Still profitable? |", "|---|---|---|---|"]
        X += [f"| {t['test']} | {t['trades'] if t['trades'] is not None else '-'} | {usd(t['net'], True)} | {'yes' if t['ok'] else '**no**'} |"
              for t in v["stress"]]
        X += ["", "| Removal test: component removed | Trades | Result after costs | EV | Keep it? |", "|---|---|---|---|---|"]
        X += [f"| {t['removed']} | {t['trades']} | {usd(t['net'], True)} | {usd(t['ev'], True)} | "
              f"{'' if 'keep' not in t else ('yes: worse without it' if t['keep'] else '**no: not worse without it**')} |" for t in v["removal"]]
        if v.get("luxalgo"):
            X += ["", f"- **LuxAlgo prop-firm-sim cross-check:** {v['luxalgo']}"]
        if v["generous_only"]:
            X += ["", "**Flag: passes only under the generous reading of the unconfirmed rules.**"]
        return X + [""]

    L += ["## 5. Finalists that met every gate", ""]
    if not winners:
        L += ["None." if V is not None else "Validation has not run.", ""]
    for v in winners:
        L += card(v)
    L += ["## 6. Near-misses (NOT winners)", ""]
    near = [v for v in (V or []) if not v["winner"]]
    if not near:
        L += ["None reached validation." if V is not None else "Validation has not run.", ""]
    for v in near:
        L += [f"**NOT A WINNER. Failed: {', '.join(_failed(v))}.**", ""] + card(v)
    return "\n".join(L)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="config/overnight.yaml")
    ap.add_argument("--out", required=True)
    ap.add_argument("--append", default=None, help="Markdown file whose text is added at the end (hand-written sections)")
    ap.add_argument("--blocked", default=None, help="text file with the bottom line when the run could not start")
    args = ap.parse_args(argv)
    blocked = resolve(args.blocked).read_text(encoding="utf-8").strip() if args.blocked else None
    text = build(args.config, blocked)
    if args.append:
        text += "\n" + resolve(args.append).read_text(encoding="utf-8")
    resolve(args.out).write_text(text + "\n", encoding="utf-8")
    print(f"wrote {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
