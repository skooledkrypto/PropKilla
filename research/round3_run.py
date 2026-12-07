"""Round 3, Track A: components judged on edge alone, then a book on one FastPass account.

    uv run python -m research.round3_run --stage A     # every pre-registered test vs matched random direction (screening data)
    uv run python -m research.round3_run --stage C     # 10 exits for each Stage A survivor (screening data)
    uv run python -m research.round3_run --stage V     # component gates on validation data
    uv run python -m research.round3_run --stage K     # the book: only from components that met every gate
    uv run python -m research.round3_run --stage all

Rules are pre-registered in research/IDEA_BANK_ROUND3.md; numbers live in config/round3.yaml. Each stage writes
research/runs/<run>/stage_<X>.json, so a restart resumes at the first stage without a file.

Differences from the Round 1 and 2 funnel (research/funnel.py), all because the activity gate moved to the book:
  * no activity pre-check and no activity kill for a component;
  * no context filters (a selective setup filtered again has too few trades to judge);
  * sizing and daily risk rules are chosen once, for the book, not per component.
The holdout is dropped inside funnel.Run.data before any bar is built; nothing here can read it.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from dataclasses import replace
from datetime import datetime

import numpy as np
import pandas as pd

from research import book as bk
from research.backtest.engine import run_backtest
from research.funnel import (RISK_KEYS, BudgetExceeded, Locked, Run, _same_trades, _sim_row, active_frac, gates, risk_grid,
                             sized, tstats)
from research.strategies import build_strategy
from validation import stats as st
from validation.pbo import pbo_cscv
from validation.variants import variant_hash

STAGES = ("A", "C", "V", "K")
CFG = "config/round3.yaml"


def make_run(config: str = CFG, log=print) -> Run:
    run = Run(config, log)
    run.family_budget = dict(run.cfg["stage_caps"])       # the funnel's per-family cap check, used per stage here
    return run


def _vkey(params: dict) -> str:
    return json.dumps(params, sort_keys=True)


def _exits(run: Run, row: dict) -> list[dict]:
    """The exit menu for one component (Round 3: one list for all; Round 4: clock setups have their own)."""
    return run.M.exits_for(row["setup"], row["setup_params"]) if hasattr(run.M, "exits_for") else run.M.exits


def _nb(run: Run, row: dict, k: int) -> list[int]:
    return run.M.neighbours_for(row["setup"], row["setup_params"], k) if hasattr(run.M, "neighbours_for") else run.M.exit_neighbours(k)


# ============================================================================ the Time Machine test
def time_machine(run: Run, sym: str, p: dict, which: str = "screen", keep: set | None = None) -> tuple[pd.DataFrame, dict]:
    """The setup's trades and their lift over a matched random baseline: the same entry bars with the direction
    drawn at random, `baseline_seeds` times. `keep` restricts both to a set of trading days (validation).
    A later round's menu may bring its own version (Round 4: baselines for one-sided setups)."""
    if hasattr(run.M, "time_machine"):
        return run.M.time_machine(run, sym, p, which, keep)
    d = run.data(sym)
    bars = d[which]
    full = run.bt(sym, which, p)
    sel = (lambda t: t) if keep is None else (lambda t: t[t["trading_day"].isin(keep)].reset_index(drop=True))
    tr = sel(full)
    out = {"base_gross_exp": None, "lift": None, "z": None, "base_target_first": None}
    if len(tr) < 20:
        return tr, out
    idx = bars.index.get_indexer(pd.DatetimeIndex(full["signal_time"]))
    p_long = float((full["side"] > 0).mean())
    base, base_tf = [], []
    for seed in range(int(run.rules["baseline_seeds"])):
        rng = np.random.default_rng([seed, len(idx)])
        sides = np.where(rng.random(len(idx)) < p_long, 1, -1).tolist()
        rp = {"qty": 1, "entry_start": "rth_start", "entry_end": "rth_end", "max_trades_per_day": p["max_trades_per_day"],
              "bars_idx": idx.tolist(), "sides": sides, "exit": p["exit"]}
        b = sel(run.bt(sym, which, rp, strategy="replay"))
        base.append(float(b["gross_pnl"].mean()) if len(b) else 0.0)
        base_tf.append(float((b["exit_reason"] == "target").mean()) if len(b) else 0.0)
    se = float(tr["gross_pnl"].std(ddof=1) / np.sqrt(len(tr)))
    bm, bsd = float(np.mean(base)), float(np.std(base, ddof=1))
    ge = float(tr["gross_pnl"].mean())
    out.update(base_gross_exp=bm, lift=ge - bm, z=(ge - bm) / max(np.hypot(se, bsd), 1e-9), base_target_first=float(np.mean(base_tf)),
               p_long=p_long)
    return tr, out


# ============================================================================ Stage A
def stage_a(run: Run) -> list[dict]:
    R, rows = run.rules, []
    run.ensure_cross()
    partial = run.load("stage_A_partial") or {}
    for sym in run.cfg["instruments"]:
        if sym in partial:
            rows += partial[sym]
            run.log(f"[{sym}] stage A: loaded from the checkpoint")
            continue
        n0, d = len(rows), run.data(sym)
        days = d["screen_days"]
        mid = days[len(days) // 2]
        menu = run.M.stage_a(sym)
        run.count("A", sym, [p for _, p in menu], "A")
        for src, p in menu:
            tr, tm = time_machine(run, sym, p)
            run.sharpes.append(st.sharpe(st.daily_pnl(tr, days)))
            row = {"instrument": sym, "source": src, "setup": p["setup"], "setup_params": p["setup_params"], "exit": p["exit"],
                   **tstats(tr, days), **tm, "lift_h1": None, "lift_h2": None}
            if tm["lift"] is not None:
                h1, h2 = tr[tr["trading_day"] < mid], tr[tr["trading_day"] >= mid]
                row.update(lift_h1=float(h1["gross_pnl"].mean() - tm["base_gross_exp"]) if len(h1) else None,
                           lift_h2=float(h2["gross_pnl"].mean() - tm["base_gross_exp"]) if len(h2) else None)
            rows.append(row)
        run.log(f"[{sym}] stage A: {len(menu)} tests ({run.trials} trials used)")
        run.save("sharpes", run.sharpes)
        partial[sym] = rows[n0:]
        run.save("stage_A_partial", partial)

    # ---- selection (pre-registered): no activity rule for a component
    zmap = {(r["instrument"], r["setup"], _vkey(r["setup_params"])): (r["z"] if r["z"] is not None else -9) for r in rows}
    for r in rows:
        why = []
        if r["trades"] < R["a_min_trades"]:
            why.append(f"fewer than {R['a_min_trades']} trades")
        if r["z"] is None or r["z"] < R["a_min_z"]:
            why.append(f"lift over random below z {R['a_min_z']}")
        if r["gross_exp"] <= 0:
            why.append("no profit before costs")
        if not ((r["lift_h1"] or -1) > 0 and (r["lift_h2"] or -1) > 0):
            why.append("lift not positive in both halves")
        me = _vkey(r["setup_params"])
        sibs = [z for (i, s, v), z in zmap.items() if i == r["instrument"] and s == r["setup"] and v != me]
        if not sibs:    # no other variant on this market: the neighbour is the same setup on a related market
            sibs = [z for (i, s, v), z in zmap.items() if s == r["setup"] and i != r["instrument"]
                    and (i in run.group(r["instrument"]) or not run.group(r["instrument"]))]
        r["neighbour_z"] = max(sibs) if sibs else None
        if not sibs or max(sibs) < R["a_neighbour_z"]:
            why.append("no neighbour with lift (not a plateau)")
        r["killed_by"] = why
    seen, n_adv = set(), 0
    for r in sorted([r for r in rows if not r["killed_by"]], key=lambda r: -r["z"]):
        k = (r["instrument"], r["setup"])
        if k in seen:
            r["killed_by"] = ["a better variant of the same setup advanced"]
        elif n_adv >= R["a_max_advance"]:
            r["killed_by"] = [f"outside the top {R['a_max_advance']} by z"]
        else:
            seen.add(k)
            n_adv += 1
    for r in rows:
        r["advance"] = not r["killed_by"]
    run.save("sharpes", run.sharpes)
    run.save("stage_A", rows)
    return rows


# ============================================================================ Stage C: exits
def stage_c(run: Run) -> list[dict]:
    out = []
    run.ensure_cross()
    for a in [r for r in run.load("stage_A") if r["advance"]]:
        sym, EX = a["instrument"], _exits(run, a)
        days = run.data(sym)["screen_days"]
        specs = [run.M.spec(a["setup"], a["setup_params"], (), ex) for ex in EX]
        row = {"instrument": sym, "source": a["source"], "setup": a["setup"], "setup_params": a["setup_params"], "stage_a_z": a["z"],
               "exits": [], "chosen_exit": None, "exit_index": None, "killed_by": []}
        if not run.count("C", sym, specs, "C", soft=True):
            row["killed_by"].append("stage trial cap reached before the exits (not completed)")
            out.append(row)
            continue
        exits = []
        for ex, p in zip(EX, specs):
            tr = run.bt(sym, "screen", p)
            sr = st.sharpe(st.daily_pnl(tr, days))
            run.sharpes.append(sr)
            exits.append({"exit": ex, **tstats(tr, days), "sharpe": sr})
        for k, e in enumerate(exits):
            nb = [exits[j]["sharpe"] for j in _nb(run, a, k)]
            e["plateau"] = min(e["sharpe"], float(np.mean(nb))) if nb and e["trades"] >= run.rules["a_min_trades"] else None
        k = int(np.argmax([e["plateau"] if e["plateau"] is not None else -1e18 for e in exits]))
        row.update(exits=exits, chosen_exit=exits[k]["exit"], exit_index=k, exit_plateau=exits[k]["plateau"],
                   neighbour_exits=[EX[j] for j in _nb(run, a, k)])
        if exits[k]["plateau"] is None or exits[k]["plateau"] <= 0 or exits[k]["net_exp"] <= 0:
            row["killed_by"].append("no exit with profit after costs on a plateau (screening data)")
        out.append(row)
        run.log(f"[{sym}] stage C {a['setup']}: exit {exits[k]['exit']}, plateau Sharpe {exits[k]['plateau']} ({run.trials} trials)")
    for r in out:
        r["advance"] = not r["killed_by"]
    run.save("sharpes", run.sharpes)
    run.save("stage_C", out)
    return out


# ============================================================================ Stage V: component gates (validation data)
def comp_name(c: dict) -> str:
    v = ",".join(f"{k}={x}" for k, x in c["setup_params"].items())
    return f"{c['instrument']}:{c['setup']}({v})"


def stage_v(run: Run) -> list[dict]:
    R, th, out = run.rules, run.thresholds, []
    run.ensure_cross()
    P = run.cfg["prop_sim"]
    all_sr = run.prior_sharpes + run.sharpes               # every trial ever run on this dataset
    sr_std = float(np.std(all_sr, ddof=1)) if len(all_sr) > 1 else None
    ref = float(R["reference_risk_usd"])
    for c in [r for r in run.load("stage_C") if r["advance"]]:
        sym, EX = c["instrument"], _exits(run, c)
        d = run.data(sym)
        vdays = d["valid_days"]
        vset = set(vdays.tolist())
        k, ex, e_lim = c["exit_index"], c["chosen_exit"], run.eval_limit(sym)
        mk = lambda e, delay=0: run.M.spec(c["setup"], c["setup_params"], (), e, delay)
        on_valid = lambda tr: tr[tr["trading_day"].isin(vset)].reset_index(drop=True)
        base_p = mk(ex)

        # ---- walk-forward: each validation fold trades the plateau member that did best on everything before it
        members = [k] + _nb(run, c, k)
        vtr = [run.bt(sym, "research", mk(EX[j])) for j in members]
        vdaily = [st.daily_pnl(t, d["research_days"]) for t in vtr]
        folds, parts = [], []
        for te in np.array_split(vdays, int(R["v_folds"])):
            train = d["research_days"][d["research_days"] < te[0]]
            best = int(np.argmax([st.sharpe(x.loc[train].to_numpy()) for x in vdaily]))
            part = vtr[best][vtr[best]["trading_day"].isin(set(te.tolist()))]
            parts.append(part)
            folds.append({"test": [int(te[0]), int(te[-1])], "exit": EX[members[best]], "trades": int(len(part)),
                          "net": float(part["net_pnl"].sum())})
        oos = pd.concat(parts, ignore_index=True)
        full = vtr[0]
        summary = st.summarize(oos, vdays)
        daily = st.daily_pnl(oos, vdays)
        z_eval = sized(oos, ref, e_lim)
        rdays = set(vdays[-int(th.get("recent_window_days", 252)):].tolist())
        recent_net = float(z_eval[z_eval["trading_day"].isin(rdays)]["net_pnl"].sum())
        recent_net_1 = float(oos[oos["trading_day"].isin(rdays)]["net_pnl"].sum())

        # ---- beats the random baseline on VALIDATION data (the Stage A test, same fixed exit, validation days only)
        _, tm = time_machine(run, sym, run.M.spec(c["setup"], c["setup_params"]), "research", keep=vset)

        # ---- look-ahead checks (own bars, then every other market's series)
        cut = d["research_days"][: int(len(d["research_days"]) * 0.6)]
        cut_bars = d["research"].slice_days(cut)
        strat = lambda: build_strategy(run.M.strategy, base_p, run.instruments[sym])
        a = full[full["trading_day"].isin(set(cut.tolist()))].reset_index(drop=True)
        lookahead_ok = _same_trades(a, run_backtest(cut_bars, strat(), d["costs"], d["engine"]).trades)
        with run.M.cut(cut_bars.index[-1]):
            cut_bars2 = d["research"].slice_days(cut)
            lookahead_ok = lookahead_ok and _same_trades(a, run_backtest(cut_bars2, strat(), d["costs"], d["engine"]).trades)

        # ---- stress (fixed exit, validation days, one contract)
        costs, stress = d["costs"], []
        def add(name, tr):
            stress.append({"test": name, "trades": int(len(tr)), "net": float(tr["net_pnl"].sum()), "ok": bool(tr["net_pnl"].sum() > 0)})
        add("2x slippage", on_valid(run.bt(sym, "research", base_p, replace(costs, slippage_ticks_per_side=2 * costs.slippage_ticks_per_side))))
        add("+$1 commission per round turn", on_valid(run.bt(sym, "research", base_p,
                                                             replace(costs, commission_per_contract_round_turn=costs.commission_per_contract_round_turn + 1))))
        add("entries delayed one bar", on_valid(run.bt(sym, "research", mk(ex, delay=1))))
        dv = st.daily_pnl(on_valid(full), vdays).sort_values()
        k5 = max(1, int(np.ceil(0.05 * (dv != 0).sum())))
        stress.append({"test": "best 5% of trading days removed", "trades": None, "net": float(dv.iloc[:-k5].sum()),
                       "ok": bool(dv.iloc[:-k5].sum() > 0)})
        rel_ok = []
        from research import round3 as _r3
        applicable = getattr(run.M, "applicable", None) or _r3.applicable
        for other in run.group(sym):
            if not applicable(c["setup"], c["setup_params"], other):
                continue
            t = run.bt(other, "research", base_p)
            add(f"same rules on {other}", t[t["trading_day"].isin(set(run.data(other)["valid_days"].tolist()))])
            rel_ok.append(stress[-1]["ok"])
        stress_ok = all(x["ok"] for x in stress if not x["test"].startswith("same rules")) and (any(rel_ok) or not rel_ok)

        # ---- statistics: Deflated Sharpe with the lifetime trial count; PBO over the 10 exits
        dsr = st.deflated_sharpe(daily.to_numpy(), n_trials=run.lifetime_trials, trial_sharpe_std=sr_std)
        # information only, never a gate: the same test with the textbook no-skill spread of trial Sharpes (1/sqrt(n-1))
        dsr_info = st.deflated_sharpe(daily.to_numpy(), n_trials=run.lifetime_trials, trial_sharpe_std=None)
        mat = np.column_stack([st.daily_pnl(run.bt(sym, "research", mk(e)), d["research_days"]).to_numpy() for e in EX])
        pbo = pbo_cscv(mat, n_blocks=10)

        # ---- information only: this component alone on the account (it is not expected to meet the speed gate alone)
        alone = run.prop(oos, vdays, sym, {"risk_per_trade_usd": ref}, int(P["n_sims_screen"]), "strict") if len(oos) else None

        def ge(v, lim):
            return None if v is None or (isinstance(v, float) and np.isnan(v)) else bool(v >= lim)
        g = {"oos_trades": bool(summary["trades"] >= R["v_min_trades"]),
             "beats_random": bool(tm["z"] is not None and tm["lift"] > 0 and tm["z"] >= R["v_min_z"]),
             "oos_profit": bool(summary["net_pnl"] > 0 and z_eval["net_pnl"].sum() > 0),
             "recency": bool(recent_net > 0 and recent_net_1 > 0),
             "stress": bool(stress_ok), "lookahead": bool(lookahead_ok),
             "deflated_sharpe": ge(dsr.get("dsr"), th["min_deflated_sharpe_prob"]),
             "pbo": None if pbo.get("pbo") is None or np.isnan(pbo["pbo"]) else bool(pbo["pbo"] <= th["max_pbo"])}
        g["all"] = all(v is True for v in g.values())
        name = comp_name(c)
        csv = f"oos_{sym}_{c['setup']}_{variant_hash(c['setup_params'])[:6]}.csv"
        oos.to_csv(run.dir / csv, index=False)
        out.append({"name": name, "instrument": sym, "source": c["source"], "setup": c["setup"], "setup_params": c["setup_params"],
                    "exit": ex, "exit_index": k, "folds": folds,
                    "oos": {**summary, "net_at_ref_size": float(z_eval["net_pnl"].sum()), "trades_sized": int(len(z_eval)),
                            "avg_size": float(z_eval["size"].mean()) if len(z_eval) else None,
                            "trades_per_day": active_frac(oos, vdays), "recent_net": recent_net, "recent_net_1": recent_net_1},
                    "validation_lift": tm, "lookahead_ok": bool(lookahead_ok), "stress": stress, "stress_ok": bool(stress_ok),
                    "dsr": dsr, "dsr_no_skill_spread_info": dsr_info, "pbo": pbo, "alone": _sim_row(alone) if alone else None,
                    "gates": g, "survivor": bool(g["all"]), "oos_trades_csv": csv})
        run.log(f"[{sym}] stage V {c['setup']}: OOS trades {summary['trades']}, net {summary['net_pnl']:.0f}, "
                f"validation z {tm['z']}, DSR {dsr.get('dsr')}, gates {'ALL MET' if g['all'] else 'not met'}")
    run.save("stage_V", out)
    _meta(run, sr_std)
    return out


def _meta(run: Run, sr_std=None) -> None:
    all_sr = run.prior_sharpes + run.sharpes
    sr_std = float(np.std(all_sr, ddof=1)) if len(all_sr) > 1 else None
    run.save("meta", {"trials_used": run.trials, "lifetime_trials": run.lifetime_trials, "trial_budget": run.cfg["trial_budget"],
                      "stage_caps": run.cfg["stage_caps"], "stage_trials": run.family_used, "source": run.source,
                      "finished": datetime.now().isoformat(timespec="seconds"), "trial_sharpe_std": sr_std,
                      "instruments": {s: {"screen_days": int(len(run.data(s)["screen_days"])), "valid_days": int(len(run.data(s)["valid_days"])),
                                          "excluded_days": int(run.data(s)["n_excluded"]), "holdout_days": int(run.data(s)["n_holdout"])}
                                      for s in run.cfg["instruments"]}})


# ============================================================================ Stage K: the book
def _load_oos(run: Run, v: dict) -> pd.DataFrame:
    return pd.read_csv(run.dir / v["oos_trades_csv"], parse_dates=["signal_time", "entry_time", "exit_time"])


def simulate_book(run: Run, comps: dict[str, pd.DataFrame], days, g: dict, n_sims: int, reading="strict", flip=False,
                  horizon=None):
    """The book on one account: size, combined limit, merge overlaps, then the two-stage FastPass Monte Carlo."""
    limit = int(run.firm.evaluation.contract_limit(True))   # every market in the book is a micro: one shared limit
    clusters, taken, info = bk.book(comps, float(g["risk_per_trade_usd"]), limit)
    ov = {k: g[k] for k in RISK_KEYS if k != "risk_per_trade_usd"}       # the clusters are already sized
    res = run.prop(clusters, days, "MES", ov, n_sims, reading, flip, horizon) if len(clusters) else None
    return res, clusters, taken, info


def stage_k(run: Run) -> dict:
    R, th, P = run.rules, run.thresholds, run.cfg["prop_sim"]
    run.ensure_cross()
    vrows = run.load("stage_V") or []
    comps = [v for v in vrows if v["survivor"]]
    if not comps:
        res = {"possible": False, "reason": "no component met every component gate, so no book was built (a book is never "
                                            "built from rejected components)", "components": [], "winner": False}
        run.save("stage_K", res)
        _meta(run)
        return res
    names = [v["name"] for v in comps]
    by = {v["name"]: v for v in comps}
    # ---- which components go in: best Deflated Sharpe first, low correlation preferred, at most 6
    vdays = bk.common_days([run.data(v["instrument"])["valid_days"] for v in comps])
    sdays = bk.common_days([run.data(v["instrument"])["screen_days"] for v in comps])
    win = lambda t, days: t[t["trading_day"].isin(set(days.tolist()))].reset_index(drop=True)
    oos = {n: win(_load_oos(run, by[n]), vdays) for n in names}
    scr = {n: win(run.bt(by[n]["instrument"], "screen", run.M.spec(by[n]["setup"], by[n]["setup_params"], (), by[n]["exit"])), sdays) for n in names}
    order = sorted(names, key=lambda n: -(by[n]["dsr"].get("dsr") or 0))
    picked, left = bk.pick_components({n: st.daily_pnl(scr[n], sdays) for n in names}, order, int(R["book_max_components"]),
                                      float(R["book_max_corr"]))
    corr = pd.DataFrame({n: st.daily_pnl(oos[n], vdays) for n in picked}).corr().round(3).to_dict()

    # ---- sizing and daily risk rules, chosen on SCREENING data (12 trials)
    grid = risk_grid(run, "MES")
    out = {"possible": True, "components": picked, "left_out": left, "correlation_validation": corr, "winner": False}
    if not run.count("K", "BOOK", [{"book": picked, "risk": g} for g in grid], "K", soft=True):
        out.update(possible=False, reason="stage trial cap reached before the book's sizing grid (not completed)")
        run.save("stage_K", out)
        return out
    risk = []
    for g in grid:
        r, _, _, _ = simulate_book(run, {n: scr[n] for n in picked}, sdays, g, int(P["n_sims_screen"]))
        risk.append({**g, "ev": r.ev_per_attempt if r else -1e18, "pass_rate": r.pass_rate if r else 0.0,
                     "blow_rate": r.blow_rate if r else None, "timeout_rate": r.timeout_rate if r else None})
    qs = sorted({g["risk_per_trade_usd"] for g in grid})
    for x in risk:
        near = [y["ev"] for y in risk if all(y[kk] == x[kk] for kk in RISK_KEYS[1:])
                and abs(qs.index(y["risk_per_trade_usd"]) - qs.index(x["risk_per_trade_usd"])) == 1]
        x["plateau_ev"] = min(x["ev"], float(np.mean(near))) if near else x["ev"]
    best = max(risk, key=lambda x: x["plateau_ev"])
    g = {k: best[k] for k in RISK_KEYS}

    # ---- the book on VALIDATION data (walk-forward out-of-sample trades of every component)
    n_final, info_h = int(P["n_sims_final"]), int(P.get("info_horizon_days", 0))
    book_oos = {n: oos[n] for n in picked}
    strict, clusters, taken, info = simulate_book(run, book_oos, vdays, g, n_final, "strict")
    gen, *_ = simulate_book(run, book_oos, vdays, g, n_final, "generous")
    zero, *_ = simulate_book(run, book_oos, vdays, g, n_final, "strict", flip=True)
    zero_g, *_ = simulate_book(run, book_oos, vdays, g, n_final, "generous", flip=True)
    long_h = simulate_book(run, book_oos, vdays, g, n_final, "strict", horizon=info_h)[0] if info_h else None
    summary = st.summarize(taken, vdays)
    daily = st.daily_pnl(taken, vdays)
    active = active_frac(taken, vdays)
    rdays = set(vdays[-int(th.get("recent_window_days", 252)):].tolist())
    recent_net = float(taken[taken["trading_day"].isin(rdays)]["net_pnl"].sum())
    all_sr = run.prior_sharpes + run.sharpes
    dsr = st.deflated_sharpe(daily.to_numpy(), n_trials=run.lifetime_trials, trial_sharpe_std=float(np.std(all_sr, ddof=1)))
    pbo = {"pbo": max(by[n]["pbo"]["pbo"] for n in picked), "note": "the worst PBO among the book's components"}
    sized_net = float(taken["net_pnl"].sum())
    g_strict = gates(th, summary, dsr, pbo, strict, strict.pass_rate - zero.pass_rate, sized_net, active, recent_net)
    g_gen = gates(th, summary, dsr, pbo, gen, gen.pass_rate - zero_g.pass_rate, sized_net, active, recent_net)
    per_comp = {n: {"trades": int((taken["component"] == n).sum()), "net": float(taken.loc[taken["component"] == n, "net_pnl"].sum())}
                for n in picked}
    out.update(risk=risk, chosen_risk=best, days={"screen": int(len(sdays)), "validation": int(len(vdays))},
               oos={**summary, "active": active, "recent_net": recent_net, "per_component": per_comp, "overlap": info},
               strict=_sim_row(strict), generous=_sim_row(gen), long_horizon=_sim_row(long_h) if long_h else None,
               zero_edge={"pass_rate": zero.pass_rate, "ev": zero.ev_per_attempt},
               edge_over_zero_edge=strict.pass_rate - zero.pass_rate, dsr=dsr, pbo=pbo,
               gates_strict=g_strict, gates_generous=g_gen, winner=bool(g_strict["all"]),
               generous_only=bool(g_gen["all"] and not g_strict["all"]))
    taken.to_csv(run.dir / "book_oos_trades.csv", index=False)
    run.save("stage_K", out)
    _meta(run)
    run.log(f"book of {len(picked)}: {active:.2f} trades a day, pass {strict.pass_rate:.0%}, EV {strict.ev_per_attempt:.0f}, "
            f"gates {'ALL MET' if g_strict['all'] else 'not met'}")
    return out


RUNNERS = {"A": stage_a, "C": stage_c, "V": stage_v, "K": stage_k}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="PropKilla Round 3 Track A: low-frequency components and the book")
    ap.add_argument("--config", default=CFG)
    ap.add_argument("--stage", default="all", choices=[*STAGES, "all"])
    ap.add_argument("--redo", action="store_true")
    args = ap.parse_args(argv)
    try:
        run = make_run(args.config)
    except Locked as e:
        print(f"LOCKED: {e}")
        return 4
    for s in (STAGES if args.stage == "all" else (args.stage,)):
        if run.load(f"stage_{s}") is not None and not args.redo:
            print(f"stage {s}: already done; skipped")
            continue
        t0 = time.time()
        try:
            res = RUNNERS[s](run)
        except BudgetExceeded as e:
            print(f"STOPPED: {e}")
            return 5
        n = len(res) if isinstance(res, list) else 1
        adv = sum(1 for r in res if r.get("advance", r.get("survivor"))) if isinstance(res, list) else int(bool(res.get("winner")))
        print(f"stage {s}: {n} rows, {adv} advance, {run.trials} of {run.cfg['trial_budget']} trials used, {time.time() - t0:.0f}s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
