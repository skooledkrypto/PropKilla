"""Research runner: every strategy x every candidate market x every firm profile.

    uv run python -m research.runner --config config/research.yaml
    uv run python -m research.runner --quick            # small, fast plumbing run
    uv run python -m research.runner --unlock-holdout   # ALSO score the locked holdout (do this once, at the end)

Pipeline per strategy x market:
  bars -> holdout split -> walk-forward over the parameter grid -> out-of-sample trades
       -> stats, Monte Carlo reshuffle, Deflated Sharpe (trial count from the variant ledger), PBO, sensitivity
  then per firm profile: prop-rules Monte Carlo on the OOS trades, next to
       (a) the matched zero-edge baseline (same trades, direction flipped) and
       (b) the random-entry baseline for that market.
Writes reports/<timestamp>/report.md, report.html and results.json (also copied to reports/latest/).
"""
from __future__ import annotations

import argparse
import copy
import json
import shutil
import sys
import time
from datetime import date, datetime
from pathlib import Path

import numpy as np

from config.loader import ROOT, load_costs, load_firms, load_instruments, load_yaml, resolve
from data import store
from data.synthetic import generate_bars, resample_bars
from research import report as report_mod
from research.backtest.bars import Bars, session_minute
from research.backtest.engine import EngineConfig, run_backtest
from research.strategies import build_strategy
from sim import prop_sim as ps
from sim.zero_edge import analytic_static_pass_rate, random_entry_trades
from validation import montecarlo as mc
from validation import sensitivity as sens
from validation import stats as st
from validation.pbo import pbo_cscv
from validation.variants import VariantLedger
from validation.walkforward import split_holdout, walk_forward

QUICK = {"markets": 2, "days": 80, "n_sims": 150, "train_days": 30, "test_days": 10, "mc": 300}


def load_market_bars(cfg: dict, instrument, store_root=None) -> Bars:
    d = cfg["data"]
    minutes = int(d["bar_minutes"])
    if d["source"] == "synthetic":
        s = d["synthetic"]
        seed = int(s["seed"]) + sum(ord(c) for c in instrument.symbol)   # a different path per market
        df = generate_bars(instrument, date.fromisoformat(str(s["start"])), int(s["days"]), seed=seed)
    elif d["source"] == "databento":
        df = store.load_bars("databento", instrument.symbol, start=d.get("start"), end=d.get("end"), root=store_root)
        df = df[["open", "high", "low", "close", "volume"]]
    else:
        raise ValueError(f"unknown data source {d['source']!r}")
    return Bars.from_df(resample_bars(df, minutes), instrument, bar_minutes=minutes)


def _firm_sim(pool, firm, is_micro, pcfg, overlay, seed):
    return ps.monte_carlo(pool, firm, is_micro, n_sims=int(pcfg["n_sims"]), horizon_days=int(pcfg["horizon_days"]),
                          funded_horizon_days=int(pcfg["funded_horizon_days"]), seed=seed, overlay=overlay,
                          block_days=int(pcfg.get("block_days", 1)))


def run(config_path: str = "config/research.yaml", quick: bool = False, unlock_holdout: bool = False,
        out_dir: str | Path | None = None, ledger_path: str | Path | None = "config", overrides: dict | None = None,
        log=print) -> dict:
    cfg = copy.deepcopy(load_yaml(config_path))
    for k, v in (overrides or {}).items():
        cfg[k] = {**cfg.get(k, {}), **v} if isinstance(v, dict) and isinstance(cfg.get(k), dict) else v
    if quick:
        cfg["markets"] = cfg["markets"][:QUICK["markets"]]
        cfg["data"]["synthetic"]["days"] = min(cfg["data"]["synthetic"]["days"], QUICK["days"])
        cfg["prop_sim"]["n_sims"] = QUICK["n_sims"]
        cfg["validation"]["walk_forward"].update(train_days=QUICK["train_days"], test_days=QUICK["test_days"])
        cfg["validation"]["mc_reshuffle_sims"] = QUICK["mc"]
    t0 = time.time()
    source = cfg["data"]["source"]
    if source != "synthetic" and cfg.get("real_data_research_confirmed") is not True:
        raise RuntimeError(
            "Real-data research is locked. Connor must first confirm the search budget (config/strategies.yaml "
            "grids), the pass/fail gates (config/thresholds.yaml) and the cost assumptions (config/costs.yaml), "
            "then set real_data_research_confirmed: true in config/research.yaml. Claude must not set it.")
    instruments = load_instruments()
    scfg = load_yaml("config/strategies.yaml")
    thresholds = load_yaml("config/thresholds.yaml")
    names = [n for n, s in scfg["strategies"].items() if s.get("enabled", True)] if cfg["strategies"] == "all" \
        else list(cfg["strategies"])
    banned = sorted(set(names) & set(scfg.get("previously_failed") or []))
    if banned:
        raise RuntimeError(f"{banned} are listed under previously_failed in config/strategies.yaml (see "
                           f"docs/PRIOR_BOT_REVIEW.md). Bringing one back is Connor's decision.")
    firms = load_firms(ids=None if cfg["firms"] == "all" else list(cfg["firms"]))
    ecfg = cfg["engine"]
    engine = EngineConfig(flatten_time=ecfg.get("flatten_time"), hold_overnight=bool(ecfg.get("hold_overnight", False)),
                          require_stop=bool(ecfg.get("require_stop", True)))
    vcfg, wcfg, pcfg = cfg["validation"], cfg["validation"]["walk_forward"], cfg["prop_sim"]
    overlay = ps.Overlay(**pcfg.get("overlay", {}))
    ledger = VariantLedger(resolve(cfg["ledger"]) if ledger_path == "config" else ledger_path)
    context = {"bar_minutes": cfg["data"]["bar_minutes"], "engine": ecfg}
    warnings: list[str] = []
    if source == "synthetic":
        warnings.append("SYNTHETIC DATA: the generator has no edge by construction. This run tests the plumbing. "
                        "Every number below is noise and none of it is evidence about any strategy or market.")
    for f in firms.values():
        if not f.is_verified:
            warnings.append(f"Firm profile '{f.id}' is not fully verified (verified: {f.verified}). Values marked "
                            f"UNVERIFIED in its YAML are placeholders until checked against the firm's official pages.")
        for name in (("strict", "generous") if f.unknown_rules else ("strict",)):
            fb = f.reading(name).evaluation.flatten_by
            if _flat_by_ok(engine, f.reading(name)) is not True:
                label = f" ({name} reading)" if f.unknown_rules else ""
                warnings.append(f"Engine flatten_time {engine.flatten_time} is not at or before {f.id}'s flat-by "
                                f"time {fb}{label}. Rows for this profile fail the flat-by gate under that reading.")
        if f.unknown_rules:
            warnings.append(f"Firm profile '{f.id}' has unconfirmed rules ({', '.join(f.unknown_rules)}). Headline "
                            f"numbers use the STRICT reading; the generous reading is shown beside it.")

    # ---------------------------------------------------------------- pass 1: backtests + walk-forward
    combos, baselines, all_variant_sharpes = [], {}, []
    for sym in cfg["markets"]:
        inst = instruments[sym]
        costs = load_costs(sym)
        try:
            bars = load_market_bars(cfg, inst)
        except FileNotFoundError as e:
            warnings.append(f"{sym}: no data ({e}). Skipped.")
            continue
        days = bars.unique_days()
        research_days, holdout_days = split_holdout(days, float(vcfg["holdout_frac"]))
        log(f"[{sym}] {len(bars):,} bars, {len(days)} days ({len(research_days)} research / {len(holdout_days)} holdout locked)")

        ze = random_entry_trades(bars.slice_days(research_days), inst, costs, scfg["zero_edge"]["params"], engine)
        baselines[sym] = {"trades": ze, "days": research_days, "summary": st.summarize(ze, research_days)}

        for name in names:
            s = scfg["strategies"][name]
            wf = walk_forward(bars, name, s["params"], s.get("grid"), inst, costs, engine, research_days,
                              train_days=int(wcfg["train_days"]), test_days=int(wcfg["test_days"]),
                              step_days=wcfg.get("step_days"), anchored=bool(wcfg.get("anchored", False)),
                              metric=wcfg["selection_metric"], min_train_trades=int(wcfg["min_train_trades"]))
            ledger.record(source, name, sym, [v.params for v in wf.variants], context)
            all_variant_sharpes.extend(wf.variant_sharpes().tolist())
            combo = {"strategy": name, "market": sym, "wf": wf, "inst": inst, "costs": costs,
                     "research_days": research_days, "holdout_days": holdout_days, "bars": bars, "cfg": s}
            combos.append(combo)
            log(f"  {name:<16} {wf.n_variants} variants, {len(wf.folds)} folds, {len(wf.oos_trades)} OOS trades, "
                f"OOS net {wf.oos_trades['net_pnl'].sum() if len(wf.oos_trades) else 0:,.0f}")
    ledger.save()
    n_trials = ledger.total(source)
    sr_std = float(np.std(all_variant_sharpes, ddof=1)) if len(all_variant_sharpes) > 1 else None

    # ---------------------------------------------------------------- pass 2: validation + prop sim
    seed = int(pcfg["seed"])
    baseline_sims: dict[tuple[str, str], ps.PropSimResult] = {}
    for sym, b in baselines.items():
        pool = ps.build_day_pool(b["trades"], b["days"])
        for fid, firm in firms.items():
            baseline_sims[(sym, fid)] = _firm_sim(pool, firm.reading("strict"), instruments[sym].is_micro, pcfg,
                                                  overlay, seed)

    results = []
    for c in combos:
        wf, inst = c["wf"], c["inst"]
        oos, oos_days = wf.oos_trades, wf.oos_days
        summary = st.summarize(oos, oos_days)
        daily = st.daily_pnl(oos, oos_days)
        dsr = st.deflated_sharpe(daily.to_numpy(), n_trials=n_trials, trial_sharpe_std=sr_std)
        pbo = pbo_cscv(wf.returns_matrix(), n_blocks=int(vcfg["pbo_blocks"])) if wf.n_variants > 1 else \
            {"pbo": float("nan"), "reason": "single variant"}
        resh = mc.reshuffle(oos["net_pnl"].to_numpy() if len(oos) else [], int(vcfg["mc_reshuffle_sims"]), "bootstrap", seed)
        surf, stab = None, None
        sx = c["cfg"].get("sensitivity")
        if sx and wf.n_variants > 1:
            grid = sens.surface([(v.params, float(v.daily.sum())) for v in wf.variants], sx[0], sx[1])
            surf = {"x": sx[0], "y": sx[1], "columns": [_py(v) for v in grid.columns],
                    "index": [_py(v) for v in grid.index], "values": grid.to_numpy().tolist()}
            stab = sens.stability(grid)

        pool = ps.build_day_pool(oos, oos_days) if len(oos_days) else []
        firm_rows = []
        for fid, firm in firms.items():
            if not pool:
                continue
            # Headline numbers use the STRICT reading of every rule the firm has not confirmed.
            strict = firm.reading("strict")
            r = _firm_sim(pool, strict, inst.is_micro, pcfg, overlay, seed)
            m = _firm_sim(ps.flip_pool(pool), strict, inst.is_micro, pcfg, overlay, seed + 1)
            z = baseline_sims[(c["market"], fid)]
            row = {"firm": fid, "verified": firm.verified, **r.to_dict(),
                   "matched_zero_edge_pass_rate": m.pass_rate, "matched_zero_edge_ev": m.ev_per_attempt,
                   "random_entry_pass_rate": z.pass_rate, "random_entry_ev": z.ev_per_attempt,
                   "edge_over_matched": r.pass_rate - m.pass_rate,
                   "static_ceiling": analytic_static_pass_rate(firm.evaluation.max_drawdown, firm.evaluation.profit_target),
                   "hold_rule": ps.hold_rule_check(oos, firm.payout_hold_rule),
                   "history": [a.outcome for a in ps.replay_history(pool, strict, inst.is_micro, overlay)]}
            row["gates"] = _gates(summary, dsr, pbo, row, thresholds, _flat_by_ok(engine, strict))
            row.update(_rule_readings(pool, firm, inst.is_micro, pcfg, overlay, seed, engine, row,
                                      summary, dsr, pbo, thresholds))
            firm_rows.append(row)

        holdout = None
        if unlock_holdout and len(c["holdout_days"]) and wf.folds:
            last = next((f for f in reversed(wf.folds) if f["params"] is not None), None)
            if last:
                params = {**c["cfg"]["params"], **last["params"]}
                # run on research + holdout so indicators are warm, then keep only holdout-day trades
                tr = run_backtest(c["bars"], build_strategy(c["strategy"], params, inst), c["costs"], engine).trades
                tr = tr[tr["trading_day"].isin(set(c["holdout_days"].tolist()))]
                holdout = {"params": last["params"], **st.summarize(tr, c["holdout_days"])}

        results.append({"strategy": c["strategy"], "market": c["market"], "summary": summary, "dsr": dsr, "pbo": pbo,
                        "reshuffle": resh, "sensitivity": surf, "stability": stab, "folds": wf.folds,
                        "n_variants": wf.n_variants, "firms": firm_rows, "holdout": holdout,
                        "oos_days": int(len(oos_days)), "holdout_days": int(len(c["holdout_days"]))})
        log(f"  validated {c['strategy']} x {c['market']}: DSR {dsr['dsr']:.2f}, PBO {pbo['pbo']:.2f}")

    if unlock_holdout:
        ledger.data.setdefault(f"_holdout_unlocks/{source}", []).append(datetime.now().isoformat(timespec="seconds"))
        ledger.save()
        warnings.append(f"HOLDOUT WAS UNLOCKED in this run (total unlocks for '{source}': "
                        f"{len(ledger.data[f'_holdout_unlocks/{source}'])}). Each look weakens it as a clean test.")

    out = {
        "generated": datetime.now().isoformat(timespec="seconds"), "source": source, "config": cfg,
        "warnings": warnings, "n_trials_total": n_trials, "trial_sharpe_std": sr_std, "thresholds": thresholds,
        "holdout_unlocked": unlock_holdout,
        "baselines": {sym: {"summary": b["summary"],
                            "firms": {fid: baseline_sims[(sym, fid)].to_dict() for fid in firms}}
                      for sym, b in baselines.items()},
        "firms": {fid: {"firm": f.firm, "plan": f.plan, "verified": f.verified,
                        "profit_target": f.evaluation.profit_target, "max_drawdown": f.evaluation.max_drawdown,
                        "drawdown_type": f.evaluation.drawdown_type, "consistency_pct": f.evaluation.consistency_pct,
                        "min_trading_days": f.evaluation.min_trading_days,
                        "contract_limit": f.evaluation.max_contracts,
                        "contract_unit": f.reading("strict").evaluation.max_contracts_unit,
                        "unknown_rules": f.unknown_rules or {}}
                  for fid, f in firms.items()},
        "results": results, "runtime_seconds": round(time.time() - t0, 1),
    }
    base = resolve(out_dir or cfg["report"]["out_dir"])
    run_dir = base / datetime.now().strftime("%Y%m%d_%H%M%S")
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "results.json").write_text(json.dumps(out, indent=1, default=_py), encoding="utf-8")
    (run_dir / "report.md").write_text(report_mod.to_markdown(out), encoding="utf-8")
    (run_dir / "report.html").write_text(report_mod.to_html(out), encoding="utf-8")
    latest = base / "latest"
    if latest.exists():
        shutil.rmtree(latest)
    shutil.copytree(run_dir, latest)
    out["run_dir"] = str(run_dir)
    log(f"Report: {latest / 'report.html'}  ({out['runtime_seconds']}s)")
    return out


SIM_RULES_NOT_IN_PROP_SIM = ("flatten_by",)     # changes the backtest's trades, not the account maths


def _flat_by_ok(engine: EngineConfig, firm) -> bool | None:
    """True if the engine flattens at or before the firm's flat-by time. None = cannot tell (the engine has
    no flatten_time, so positions run to the session end)."""
    fb = firm.evaluation.flatten_by
    if not fb:
        return True
    if not engine.flatten_time:
        return None
    return session_minute(engine.flatten_time) <= session_minute(fb)


def _rule_readings(pool, firm, is_micro, pcfg, overlay, seed, engine, strict_row, summary, dsr, pbo, th) -> dict:
    """Results under the GENEROUS reading of the firm's unconfirmed rules, next to the strict headline row,
    plus one run per rule (strict everywhere except that rule) to show which rule moves the result.
    All runs share the strict run's seed, so a rule with no effect gives exactly the same numbers."""
    unknown = firm.unknown_rules or {}
    if not unknown:
        return {"generous": None, "rule_effects": {}, "reading_flag": None, "reading_flips": []}
    gen = firm.reading("generous")
    g = _firm_sim(pool, gen, is_micro, pcfg, overlay, seed)
    gm = _firm_sim(ps.flip_pool(pool), gen, is_micro, pcfg, overlay, seed + 1)
    grow = {"pass_rate": g.pass_rate, "pass_rate_ci95": g.pass_rate_ci95, "blow_rate": g.blow_rate,
            "timeout_rate": g.timeout_rate, "ev_per_attempt": g.ev_per_attempt, "cost_per_pass": g.cost_per_pass,
            "trades_clipped": g.trades_clipped, "matched_zero_edge_pass_rate": gm.pass_rate,
            "edge_over_matched": g.pass_rate - gm.pass_rate}
    grow["gates"] = _gates(summary, dsr, pbo, grow, th, _flat_by_ok(engine, gen))
    effects = {}
    for rule, opts in unknown.items():
        e = {"strict": opts["strict"], "generous": opts["generous"]}
        if rule in SIM_RULES_NOT_IN_PROP_SIM:
            ok = _flat_by_ok(engine, firm.reading("strict"))
            e["note"] = ("no effect: the engine flattens at or before the strict time" if ok else
                         "NOT SIMULATED under the strict time: the engine flattens later than it (or has no "
                         "flatten_time). Set engine.flatten_time at or before the strict time to remove this.")
        else:
            one = _firm_sim(pool, firm.reading((rule,)), is_micro, pcfg, overlay, seed)
            e.update(pass_rate=one.pass_rate, ev_per_attempt=one.ev_per_attempt,
                     pass_rate_change=one.pass_rate - strict_row["pass_rate"])
        effects[rule] = e
    sg, gg = strict_row["gates"], grow["gates"]
    flips = [k for k in sg if k != "all" and sg[k] is not gg[k]]
    flag = None
    if gg["all"] and not sg["all"]:
        flag = "generous_only"
    elif sg["all"] and not gg["all"]:
        flag = "strict_only"       # possible: a bigger contract limit lets oversized trades through
    return {"generous": grow, "rule_effects": effects, "reading_flag": flag, "reading_flips": flips}


def _gates(summary: dict, dsr: dict, pbo: dict, row: dict, th: dict, flat_by_ok: bool | None = True) -> dict:
    """Check a result against config/thresholds.yaml (placeholders). True = gate met, None = cannot tell."""
    def ge(v, lim):
        return None if v is None or (isinstance(v, float) and np.isnan(v)) else bool(v >= lim)
    g = {
        "oos_trades": ge(summary["trades"], th["min_oos_trades"]),
        "oos_profit": (summary["net_pnl"] > 0) if th.get("require_oos_profit_after_costs") else True,
        "pass_rate": ge(row["pass_rate"], th["min_mc_pass_rate"]),
        "edge_over_zero_edge": ge(row["edge_over_matched"], th["min_edge_over_zero_edge_pass_rate"]),
        "deflated_sharpe": ge(dsr.get("dsr"), th["min_deflated_sharpe_prob"]),
        "pbo": None if np.isnan(pbo.get("pbo", np.nan)) else bool(pbo["pbo"] <= th["max_pbo"]),
        "positive_ev": bool(row["ev_per_attempt"] > 0),
        "flat_by": flat_by_ok,
    }
    g["all"] = all(v is True for v in g.values())
    return g


def _py(o):
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (np.floating,)):
        return float(o)
    if isinstance(o, np.ndarray):
        return o.tolist()
    if isinstance(o, (np.bool_,)):
        return bool(o)
    if isinstance(o, (date, datetime, Path)):
        return str(o)
    return o if isinstance(o, (int, float, str, bool, type(None))) else str(o)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="PropKilla research runner")
    ap.add_argument("--config", default="config/research.yaml")
    ap.add_argument("--quick", action="store_true", help="small fast run (plumbing check)")
    ap.add_argument("--unlock-holdout", action="store_true",
                    help="also score the locked holdout. Use once, after all choices are final")
    ap.add_argument("--out-dir", default=None)
    args = ap.parse_args(argv)
    run(args.config, quick=args.quick, unlock_holdout=args.unlock_holdout, out_dir=args.out_dir)
    return 0


if __name__ == "__main__":
    sys.exit(main())
