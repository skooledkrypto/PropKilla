"""Overnight research funnel: staged composition, then validate, stress, prop fit and statistics.

    uv run python -m research.funnel --stage A        # base setups vs matched random direction (screening data)
    uv run python -m research.funnel --stage B        # context filters on Stage A survivors
    uv run python -m research.funnel --stage C        # exit templates + daily risk rules -> finalists
    uv run python -m research.funnel --stage V        # walk-forward, removal tests, stress, prop fit, stats (validation data)
    uv run python -m research.funnel --stage all
    ... --config config/overnight_synthetic.yaml      # plumbing run on synthetic data

Each stage writes research/runs/<run>/stage_<X>.json and later stages read the earlier files, so a restart
resumes at the first stage without a file. The selection rules are the ones pre-registered in
research/IDEA_BANK.md; the numbers live in the `rules` block of the config and must not change mid-run.

HOLDOUT: the last `holdout` share of every instrument's days is dropped inside `Run.data` before any bar
object is built. Nothing in this module can read it.
LOCK: real data needs real_data_research_confirmed: true in config/research.yaml (Connor sets it).
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from dataclasses import replace
from datetime import date, datetime
from pathlib import Path

import numpy as np
import pandas as pd

from config.loader import ROOT, load_costs, load_firm, load_instruments, load_yaml, resolve
from data import calendar as cal
from data import store
from data.synthetic import SyntheticSpec, generate_bars
from research import compose as cp
from research.backtest.bars import Bars
from research.backtest.engine import EngineConfig, run_backtest
from research.strategies import build_strategy
from sim import prop_sim as ps
from validation import stats as st
from validation.pbo import pbo_cscv
from validation.variants import VariantLedger, variant_hash

STAGES = ("A", "B", "C", "V")
SCALE_COLS = [ps.GROSS, ps.COMM, ps.MAE, ps.MFE, ps.DD, ps.RU, ps.QTY]


class Locked(RuntimeError):
    pass


class BudgetExceeded(RuntimeError):
    pass


def _py(o):
    if isinstance(o, np.integer):
        return int(o)
    if isinstance(o, np.floating):
        return None if np.isnan(o) else float(o)
    if isinstance(o, np.bool_):
        return bool(o)
    if isinstance(o, np.ndarray):
        return o.tolist()
    if isinstance(o, float) and np.isnan(o):
        return None
    return str(o) if isinstance(o, (date, datetime, Path)) else o


class Run:
    def __init__(self, config_path: str, log=print):
        self.cfg = load_yaml(config_path)
        self.log = log
        d = self.cfg["data"]
        self.source = d["source"]
        sp = self.cfg["split"]
        if self.source != "synthetic":
            if load_yaml("config/research.yaml").get("real_data_research_confirmed") is not True:
                raise Locked("Real-data research is locked. Connor sets real_data_research_confirmed: true in "
                             "config/research.yaml after confirming the search budget, gates and costs. Claude must not set it.")
            if sp.get("screen") is None or sp.get("validate") is None:
                raise Locked("split.screen and split.validate are not set in the run config (Connor's decision).")
        if sp.get("screen") is None:
            raise Locked("split.screen is not set")
        if abs(sp["screen"] + sp["validate"] + sp["holdout"] - 1) > 1e-9:
            raise ValueError("split must sum to 1")
        self.rules = self.cfg["rules"]
        self.instruments = load_instruments()
        self.firm = load_firm(resolve(f"config/firms/{self.cfg['firm']}.yaml"))
        self.thresholds = load_yaml("config/thresholds.yaml")
        self.dir = resolve(self.cfg["run_dir"])
        self.dir.mkdir(parents=True, exist_ok=True)
        self.ledger = VariantLedger(self.dir / "trials.json")
        self._data: dict[str, dict] = {}
        self.sharpes: list[float] = self.load("sharpes") or []

    # ------------------------------------------------------------------ files
    def load(self, name: str):
        p = self.dir / f"{name}.json"
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None

    def save(self, name: str, obj) -> None:
        (self.dir / f"{name}.json").write_text(json.dumps(obj, indent=1, default=_py), encoding="utf-8")

    # ------------------------------------------------------------------ data (holdout removed here)
    def data(self, sym: str) -> dict:
        if sym in self._data:
            return self._data[sym]
        inst, d, sp = self.instruments[sym], self.cfg["data"], self.cfg["split"]
        if self.source == "synthetic":
            s = d["synthetic"]
            spec = SyntheticSpec(start_price=5000.0, open_drive=float(s.get("open_drive", 0.0)))
            df = generate_bars(inst, date.fromisoformat(str(s["start"])), int(s["days"]),
                               seed=int(s["seed"]) + sum(ord(c) for c in sym), spec=spec)
        else:
            df = store.load_bars("databento", sym)[["open", "high", "low", "close", "volume"]]
        day = cal.trading_day_ordinals(df.index)
        days = np.unique(day)
        n = len(days)
        k_res = int(round(n * (1 - sp["holdout"])))
        k_scr = int(round(n * sp["screen"]))
        research_days, n_holdout = days[:k_res], n - k_res
        df = df[day <= research_days[-1]]                 # the holdout is dropped here and never kept
        research = Bars.from_df(df, inst)
        out = {"research": research, "screen": research.slice_days(days[:k_scr]), "screen_days": days[:k_scr],
               "valid_days": days[k_scr:k_res], "research_days": research_days, "n_holdout": n_holdout,
               "engine": EngineConfig(flatten_time=inst.rth_end), "costs": load_costs(sym)}
        assert out["research"].unique_days()[-1] == research_days[-1] and len(out["valid_days"]) + k_scr == k_res
        self._data[sym] = out
        self.log(f"[{sym}] {n} days: {k_scr} screening, {k_res - k_scr} validation, {n_holdout} holdout (locked, not loaded)")
        return out

    # ------------------------------------------------------------------ trial accounting
    def count(self, stage: str, sym: str, param_sets: list[dict]) -> None:
        before = self.ledger.total(self.source)
        key = self.ledger.key(self.source, f"stage{stage}", sym)
        new = {variant_hash(p) for p in param_sets} - set(self.ledger.data.get(key, []))
        if before + len(new) > int(self.cfg["trial_budget"]):
            raise BudgetExceeded(f"stage {stage} on {sym} needs {len(new)} more trials; {before} of "
                                 f"{self.cfg['trial_budget']} are used. The budget is fixed for this run.")
        self.ledger.record(self.source, f"stage{stage}", sym, param_sets)
        self.ledger.save()

    @property
    def trials(self) -> int:
        return self.ledger.total(self.source)

    # ------------------------------------------------------------------ backtest + prop sim helpers
    def bt(self, sym: str, which: str, params: dict, costs=None, strategy: str = "composed") -> pd.DataFrame:
        d = self.data(sym)
        return run_backtest(d[which], build_strategy(strategy, params, self.instruments[sym]), costs or d["costs"],
                            d["engine"]).trades

    def ref_qty(self, sym: str, stop_adr: float) -> int:
        """Contracts so that one stop-out costs about `reference_risk_usd` (fixed sizing rule for screening)."""
        d, inst = self.data(sym), self.instruments[sym]
        adr = np.nanmedian(cp.get_ctx(d["screen"]).adr)
        risk = stop_adr * adr * inst.point_value
        return int(np.clip(round(self.rules["reference_risk_usd"] / max(risk, 1e-9)), 1, self.max_qty(sym)))

    def max_qty(self, sym: str) -> int:
        return int(self.firm.reading("generous").funded.contract_limit(self.instruments[sym].is_micro))

    def prop(self, trades: pd.DataFrame, days, sym: str, qty: int = 1, overlay: dict | None = None,
             n_sims: int | None = None, reading="strict", flip: bool = False) -> ps.PropSimResult:
        pool = ps.build_day_pool(trades, days)
        if qty != 1:
            scaled = []
            for a in pool:
                b = a.copy()
                b[:, SCALE_COLS] *= qty
                scaled.append(b)
            pool = scaled
        if flip:
            pool = ps.flip_pool(pool)
        p = self.cfg["prop_sim"]
        return ps.monte_carlo(pool, self.firm.reading(reading), self.instruments[sym].is_micro,
                              n_sims=int(n_sims or p["n_sims_screen"]), horizon_days=int(p["horizon_days"]),
                              funded_horizon_days=int(p["funded_horizon_days"]), seed=int(p["seed"]) + (1 if flip else 0),
                              overlay=ps.Overlay(**(overlay or {})), block_days=int(p.get("block_days", 1)))

    def group(self, sym: str) -> list[str]:
        for g in self.cfg["related"]:
            if sym in g:
                return [s for s in g if s != sym and s in self.cfg["instruments"]]
        return []


def tstats(tr: pd.DataFrame) -> dict:
    n = len(tr)
    if not n:
        return {"trades": 0, "gross_exp": 0.0, "net_exp": 0.0, "net": 0.0, "target_first": None, "stop_first": None,
                "neither": None, "win_rate": None}
    reason = tr["exit_reason"]
    stop = reason.isin(["stop", "stop_gap"]).mean()
    tgt = (reason == "target").mean()
    return {"trades": int(n), "gross_exp": float(tr["gross_pnl"].mean()), "net_exp": float(tr["net_pnl"].mean()),
            "net": float(tr["net_pnl"].sum()), "target_first": float(tgt), "stop_first": float(stop),
            "neither": float(1 - tgt - stop), "win_rate": float((tr["net_pnl"] > 0).mean())}


# ============================================================================ Stage A
def stage_a(run: Run) -> list[dict]:
    R, rows = run.rules, []
    for sym in run.cfg["instruments"]:
        d = run.data(sym)
        bars, days = d["screen"], d["screen_days"]
        mid = days[len(days) // 2]
        specs = [cp.spec(s, v) for s, (variants, _) in cp.MENU_SETUPS.items() for v in variants]
        run.count("A", sym, specs)
        for p in specs:
            tr = run.bt(sym, "screen", p)
            row = {"instrument": sym, "setup": p["setup"], "setup_params": p["setup_params"], **tstats(tr)}
            run.sharpes.append(st.sharpe(st.daily_pnl(tr, days)))
            if len(tr) >= 20:
                idx = bars.index.get_indexer(pd.DatetimeIndex(tr["signal_time"]))
                p_long = float((tr["side"] > 0).mean())
                base = []
                for seed in range(int(R["baseline_seeds"])):
                    rng = np.random.default_rng([seed, len(idx)])
                    sides = np.where(rng.random(len(idx)) < p_long, 1, -1).tolist()
                    rp = {"qty": 1, "entry_start": "rth_start", "entry_end": "rth_end",
                          "max_trades_per_day": p["max_trades_per_day"], "bars_idx": idx.tolist(), "sides": sides,
                          "exit": cp.STAGE_A_EXIT}
                    base.append(float(run.bt(sym, "screen", rp, strategy="replay")["gross_pnl"].mean()))
                se = float(tr["gross_pnl"].std(ddof=1) / np.sqrt(len(tr)))
                bm, bsd = float(np.mean(base)), float(np.std(base, ddof=1))
                h1, h2 = tr[tr["trading_day"] < mid], tr[tr["trading_day"] >= mid]
                row.update(base_gross_exp=bm, lift=row["gross_exp"] - bm,
                           z=(row["gross_exp"] - bm) / max(np.hypot(se, bsd), 1e-9),
                           lift_h1=float(h1["gross_pnl"].mean() - bm) if len(h1) else None,
                           lift_h2=float(h2["gross_pnl"].mean() - bm) if len(h2) else None)
            else:
                row.update(base_gross_exp=None, lift=None, z=None, lift_h1=None, lift_h2=None)
            rows.append(row)
        run.log(f"[{sym}] stage A: {len(specs)} setups tested ({run.trials} trials used)")

    # ---- selection (pre-registered)
    zmap = {(r["instrument"], r["setup"], json.dumps(r["setup_params"], sort_keys=True)): (r["z"] or -9) for r in rows}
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
        me = json.dumps(r["setup_params"], sort_keys=True)
        sibs = [z for (i, s, v), z in zmap.items() if i == r["instrument"] and s == r["setup"] and v != me]
        if not sibs:    # one-variant setups: the neighbour is the same setup on a related instrument
            sibs = [z for (i, s, v), z in zmap.items() if s == r["setup"] and i in run.group(r["instrument"])]
        r["neighbour_z"] = max(sibs) if sibs else None
        if not sibs or max(sibs) < R["a_neighbour_z"]:
            why.append("no neighbour with lift (not a plateau)")
        r["killed_by"] = why
    ok = sorted([r for r in rows if not r["killed_by"]], key=lambda r: -r["z"])
    seen, n_adv = set(), 0
    for r in ok:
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


# ============================================================================ Stage B
def _score(run: Run, sym: str, p: dict, which="screen", days_key="screen_days") -> dict:
    tr = run.bt(sym, which, p)
    days = run.data(sym)[days_key]
    run.sharpes.append(st.sharpe(st.daily_pnl(tr, days)))
    qty = run.ref_qty(sym, p["exit"]["stop"])
    r = run.prop(tr, days, sym, qty) if len(tr) else None
    return {**tstats(tr), "qty": qty, "ev": r.ev_per_attempt if r else None, "pass_rate": r.pass_rate if r else None,
            "sharpe": st.sharpe(st.daily_pnl(tr, days))}


def stage_b(run: Run) -> list[dict]:
    R, out = run.rules, []
    for a in [r for r in run.load("stage_A") if r["advance"]]:
        sym, base_p = a["instrument"], cp.spec(a["setup"], a["setup_params"])
        base = _score(run, sym, base_p)
        singles = []
        specs = [cp.spec(a["setup"], a["setup_params"], [f]) for f in cp.MENU_FILTERS]
        run.count("B", sym, specs)
        for f, p in zip(cp.MENU_FILTERS, specs):
            s = _score(run, sym, p)
            s.update(filters=[list(f)], enough=s["trades"] >= R["b_min_trades"])
            s["helps"] = bool(s["enough"] and s["ev"] is not None and s["ev"] > base["ev"] and s["net_exp"] > base["net_exp"])
            singles.append(s)
        best_per_family = {}
        for s in sorted([s for s in singles if s["helps"]], key=lambda s: -s["ev"]):
            best_per_family.setdefault(s["filters"][0][0], s)
        top = list(best_per_family.values())[:3]
        pair_specs = [[top[i]["filters"][0], top[j]["filters"][0]] for i in range(len(top)) for j in range(i + 1, len(top))]
        pairs = []
        if pair_specs:
            run.count("B", sym, [cp.spec(a["setup"], a["setup_params"], f) for f in pair_specs])
        for f in pair_specs:
            s = _score(run, sym, cp.spec(a["setup"], a["setup_params"], f))
            s.update(filters=f, enough=s["trades"] >= R["b_min_trades"])
            pairs.append(s)
        cands = [{**base, "filters": []}] + [s for s in singles + pairs if s["enough"] and s.get("helps", True)]
        cands = [c for c in cands if c["ev"] is not None]
        best = max(cands, key=lambda c: (c["ev"], -len(c["filters"])))
        killed = [] if best["net_exp"] > 0 else ["no profit after costs with any allowed filter"]
        out.append({"instrument": sym, "setup": a["setup"], "setup_params": a["setup_params"], "base": base,
                    "singles": singles, "pairs": pairs, "chosen_filters": best["filters"], "chosen": best,
                    "killed_by": killed})
        run.log(f"[{sym}] stage B {a['setup']}: filters {best['filters'] or 'none'}, EV {best['ev']:.0f} ({run.trials} trials)")
    alive = sorted([r for r in out if not r["killed_by"]], key=lambda r: -r["chosen"]["ev"])
    for r in alive[int(R["b_max_advance"]):]:
        r["killed_by"] = [f"outside the top {R['b_max_advance']} by EV"]
    for r in out:
        r["advance"] = not r["killed_by"]
    run.save("sharpes", run.sharpes)
    run.save("stage_B", out)
    return out


# ============================================================================ Stage C
def exit_neighbours(k: int) -> list[int]:
    """Indices of the exits next to MENU_EXITS[k] (same template, one step away)."""
    ex, out = cp.MENU_EXITS[k], []
    for j, o in enumerate(cp.MENU_EXITS):
        if j == k or o["kind"] != ex["kind"]:
            continue
        if ex["kind"] == "bracket":
            ds = abs((0.15, 0.25, 0.35).index(o["stop"]) - (0.15, 0.25, 0.35).index(ex["stop"]))
            dr = abs((1.0, 1.5, 2.0).index(o["rr"]) - (1.0, 1.5, 2.0).index(ex["rr"]))
            if ds + dr == 1:
                out.append(j)
        elif ex["kind"] == "time":
            if abs((30, 60, 120).index(o["hold_min"]) - (30, 60, 120).index(ex["hold_min"])) == 1:
                out.append(j)
        else:
            out.append(j)
    return out


def risk_grid(run: Run, sym: str) -> list[dict]:
    g = run.cfg["risk_grid"]
    qtys = [q for q in (g["qty_micro"] if run.instruments[sym].is_micro else g["qty_full"]) if q <= run.max_qty(sym)]
    return [{"qty": q, "daily_profit_cap_usd": c, "daily_loss_stop": s, "payout_reserve": r}
            for q in qtys for c in g["daily_profit_cap_usd"] for s in g["daily_loss_stop"] for r in g["payout_reserve"]]


def stage_c(run: Run) -> list[dict]:
    out = []
    for b in [r for r in run.load("stage_B") if r["advance"]]:
        sym = b["instrument"]
        d = run.data(sym)
        specs = [cp.spec(b["setup"], b["setup_params"], b["chosen_filters"], ex) for ex in cp.MENU_EXITS]
        run.count("C", sym, specs)
        exits = [{"exit": ex, **_score(run, sym, p)} for ex, p in zip(cp.MENU_EXITS, specs)]
        for k, e in enumerate(exits):
            nb = [exits[j]["ev"] for j in exit_neighbours(k) if exits[j]["ev"] is not None]
            e["plateau_ev"] = None if e["ev"] is None or not nb else min(e["ev"], float(np.mean(nb)))
        ranked = [k for k in np.argsort([-(e["plateau_ev"] if e["plateau_ev"] is not None else -1e18) for e in exits])]
        k = int(ranked[0])
        chosen = exits[k]
        row = {"instrument": sym, "setup": b["setup"], "setup_params": b["setup_params"], "filters": b["chosen_filters"],
               "exits": exits, "chosen_exit": chosen["exit"], "exit_index": k, "exit_plateau_ev": chosen["plateau_ev"],
               "neighbour_exits": [cp.MENU_EXITS[j] for j in exit_neighbours(k)], "killed_by": []}
        if chosen["plateau_ev"] is None or chosen["plateau_ev"] <= 0:
            row["killed_by"].append("no exit plateau with positive EV")
            row.update(risk=[], chosen_risk=None)
            out.append(row)
            continue
        # ---- daily risk rules (prop simulator overlay) on the chosen exit
        tr = run.bt(sym, "screen", specs[k])
        grid = risk_grid(run, sym)
        run.count("C", sym, [{**specs[k], "risk": g} for g in grid])
        risk = []
        for g in grid:
            ov = {kk: v for kk, v in g.items() if kk != "qty"}
            r = run.prop(tr, d["screen_days"], sym, g["qty"], ov)
            risk.append({**g, "ev": r.ev_per_attempt, "pass_rate": r.pass_rate, "funded_blow": r.funded_blow_rate,
                         "payout": r.funded_payout_mean})
        qs = sorted({g["qty"] for g in grid})
        for x in risk:
            near = [y["ev"] for y in risk if all(y[kk] == x[kk] for kk in ("daily_profit_cap_usd", "daily_loss_stop", "payout_reserve"))
                    and abs(qs.index(y["qty"]) - qs.index(x["qty"])) == 1]
            x["plateau_ev"] = min(x["ev"], float(np.mean(near))) if near else x["ev"]
        best = max(risk, key=lambda x: x["plateau_ev"])
        row.update(risk=risk, chosen_risk=best)
        if best["plateau_ev"] <= 0:
            row["killed_by"].append("no daily-risk setting with positive EV on a plateau")
        out.append(row)
        run.log(f"[{sym}] stage C {b['setup']}: exit {chosen['exit']}, risk {best} ({run.trials} trials)")
    for r in out:
        r["advance"] = not r["killed_by"]
    run.save("sharpes", run.sharpes)
    run.save("stage_C", out)
    return out


# ============================================================================ Stage V (validation data)
def gates(th: dict, summary: dict, dsr: dict, pbo: dict, sim, edge: float) -> dict:
    def ge(v, lim):
        return None if v is None or (isinstance(v, float) and np.isnan(v)) else bool(v >= lim)
    g = {"oos_trades": ge(summary["trades"], th["min_oos_trades"]),
         "oos_profit": bool(summary["net_pnl"] > 0),
         "pass_rate": ge(sim.pass_rate, th["min_mc_pass_rate"]),
         "edge_over_zero_edge": ge(edge, th["min_edge_over_zero_edge_pass_rate"]),
         "deflated_sharpe": ge(dsr.get("dsr"), th["min_deflated_sharpe_prob"]),
         "pbo": None if pbo.get("pbo") is None or np.isnan(pbo["pbo"]) else bool(pbo["pbo"] <= th["max_pbo"]),
         "positive_ev": bool(sim.ev_per_attempt > 0)}
    g["all"] = all(v is True for v in g.values())
    return g


def _sim_row(r) -> dict:
    return {"pass_rate": r.pass_rate, "pass_ci95": list(r.pass_rate_ci95), "blow_rate": r.blow_rate,
            "timeout_rate": r.timeout_rate, "avg_days_to_pass": r.avg_days_to_pass,
            "funded_survival": 1 - r.funded_blow_rate, "funded_any_payout": r.funded_any_payout_rate,
            "expected_payout": r.funded_payout_mean, "ev": r.ev_per_attempt, "cost_per_pass": r.cost_per_pass}


def stage_v(run: Run) -> list[dict]:
    R, out = run.rules, []
    n_final = int(run.cfg["prop_sim"]["n_sims_final"])
    sr_std = float(np.std(run.sharpes, ddof=1)) if len(run.sharpes) > 1 else None
    for c in [r for r in run.load("stage_C") if r["advance"]]:
        sym = c["instrument"]
        d = run.data(sym)
        vdays, sdays = d["valid_days"], d["screen_days"]
        vset = set(vdays.tolist())
        risk = c["chosen_risk"]
        qty, ov = risk["qty"], {k: v for k, v in risk.items() if k in ("daily_profit_cap_usd", "daily_loss_stop", "payout_reserve")}
        mk = lambda ex, filters=None, delay=0: cp.spec(c["setup"], c["setup_params"], c["filters"] if filters is None else filters, ex, delay)
        base_p = mk(c["chosen_exit"])
        on_valid = lambda tr: tr[tr["trading_day"].isin(vset)].reset_index(drop=True)

        # ---- walk-forward: each validation fold trades the plateau member that did best on everything before it
        variants = [c["chosen_exit"]] + c["neighbour_exits"]
        vtr = [run.bt(sym, "research", mk(ex)) for ex in variants]
        vdaily = [st.daily_pnl(t, d["research_days"]) for t in vtr]
        folds, parts = [], []
        for te in np.array_split(vdays, int(R["v_folds"])):
            train = d["research_days"][d["research_days"] < te[0]]
            best = int(np.argmax([st.sharpe(x.loc[train].to_numpy()) for x in vdaily]))
            part = vtr[best][vtr[best]["trading_day"].isin(set(te.tolist()))]
            parts.append(part)
            folds.append({"test": [int(te[0]), int(te[-1])], "exit": variants[best], "trades": int(len(part)),
                          "net": float(part["net_pnl"].sum())})
        oos = pd.concat(parts, ignore_index=True)
        summary = st.summarize(oos, vdays)
        daily = st.daily_pnl(oos, vdays)

        # ---- look-ahead check: trades on the first 60% of days must not change when later days are removed
        cut = d["research_days"][: int(len(d["research_days"]) * 0.6)]
        full = run.bt(sym, "research", base_p)
        short = run_backtest(d["research"].slice_days(cut), build_strategy("composed", base_p, run.instruments[sym]),
                             d["costs"], d["engine"]).trades
        a = full[full["trading_day"].isin(set(cut.tolist()))].reset_index(drop=True)
        lookahead_ok = bool(len(a) == len(short) and np.allclose(a["net_pnl"], short["net_pnl"])
                            and (a["entry_time"].to_numpy() == short["entry_time"].to_numpy()).all())

        # ---- removal tests (Stage D): one component out at a time, fixed Stage C choice, validation days
        def measure(tr, q=qty, overlay=ov):
            tr = on_valid(tr)
            s = st.summarize(tr, vdays)
            r = run.prop(tr, vdays, sym, q, overlay) if len(tr) else None
            return {"trades": s["trades"], "net": s["net_pnl"] * q, "sharpe": s["sharpe_annual"], "ev": r.ev_per_attempt if r else None}
        full_m = measure(full)
        removal = [{"removed": "nothing (full strategy)", **full_m}]
        d_specs = []
        for f in c["filters"]:
            rest = [x for x in c["filters"] if x != f]
            d_specs.append((f"filter {f[0]}:{f[1]}", mk(c["chosen_exit"], rest)))
        ex = c["chosen_exit"]
        if ex["kind"] != "session":
            feature = {"bracket": "profit target", "trail": "trailing stop", "time": "time stop"}[ex["kind"]]
            d_specs.append((f"{feature} (stop and end-of-session exit only)", mk({"kind": "session", "stop": ex["stop"]})))
        run.count("D", sym, [p for _, p in d_specs] + [{**base_p, "risk": "none"}])
        for name, p in d_specs:
            m = measure(run.bt(sym, "research", p))
            removal.append({"removed": name, **m, "keep": bool(m["net"] < full_m["net"])})
        m = measure(full, overlay={})
        removal.append({"removed": "daily risk rules (cap, daily stop, reserve)", **m,
                        "keep": bool((m["ev"] or -1e18) < (full_m["ev"] or -1e18))})

        # ---- stress (fixed Stage C choice, validation days)
        costs = d["costs"]
        stress = []
        def add(name, tr):
            t = on_valid(tr)
            stress.append({"test": name, "trades": int(len(t)), "net": float(t["net_pnl"].sum()) * qty,
                           "ok": bool(t["net_pnl"].sum() > 0)})
        add("2x slippage", run.bt(sym, "research", base_p, replace(costs, slippage_ticks_per_side=2 * costs.slippage_ticks_per_side)))
        add("+$1 commission per round turn", run.bt(sym, "research", base_p,
                                                    replace(costs, commission_per_contract_round_turn=costs.commission_per_contract_round_turn + 1)))
        add("entries delayed one bar", run.bt(sym, "research", mk(c["chosen_exit"], delay=1)))
        dv = st.daily_pnl(on_valid(full), vdays).sort_values()
        k5 = max(1, int(np.ceil(0.05 * (dv != 0).sum())))
        stress.append({"test": "best 5% of trading days removed", "trades": None, "net": float(dv.iloc[:-k5].sum()) * qty,
                       "ok": bool(dv.iloc[:-k5].sum() > 0)})
        rel_ok = []
        for other in run.group(sym):
            do = run.data(other)
            t = run.bt(other, "research", base_p)
            t = t[t["trading_day"].isin(set(do["valid_days"].tolist()))]
            stress.append({"test": f"same rules on {other}", "trades": int(len(t)), "net": float(t["net_pnl"].sum()),
                           "ok": bool(t["net_pnl"].sum() > 0)})
            rel_ok.append(stress[-1]["ok"])
        stress_ok = all(s["ok"] for s in stress if not s["test"].startswith("same rules")) and (any(rel_ok) or not rel_ok)

        # ---- prop fit: two-stage Monte Carlo with intraday excursions, both readings, matched zero edge
        strict = run.prop(oos, vdays, sym, qty, ov, n_final, "strict")
        gen = run.prop(oos, vdays, sym, qty, ov, n_final, "generous")
        zero = run.prop(oos, vdays, sym, qty, ov, n_final, "strict", flip=True)
        zero_g = run.prop(oos, vdays, sym, qty, ov, n_final, "generous", flip=True)

        # ---- statistics
        dsr = st.deflated_sharpe(daily.to_numpy(), n_trials=run.trials, trial_sharpe_std=sr_std)
        etr = [run.bt(sym, "research", mk(e)) for e in cp.MENU_EXITS]
        mat = np.column_stack([st.daily_pnl(t, d["research_days"]).to_numpy() for t in etr])
        pbo = pbo_cscv(mat, n_blocks=10)
        g_strict = gates(run.thresholds, summary, dsr, pbo, strict, strict.pass_rate - zero.pass_rate)
        g_gen = gates(run.thresholds, summary, dsr, pbo, gen, gen.pass_rate - zero_g.pass_rate)
        out.append({
            "instrument": sym, "setup": c["setup"], "setup_params": c["setup_params"], "filters": c["filters"],
            "exit": c["chosen_exit"], "risk": risk, "label": cp.label(base_p), "folds": folds,
            "oos": {**summary, "net_at_size": summary["net_pnl"] * qty}, "lookahead_ok": lookahead_ok,
            "removal": removal, "stress": stress, "stress_ok": bool(stress_ok),
            "strict": _sim_row(strict), "generous": _sim_row(gen),
            "zero_edge": {"pass_rate": zero.pass_rate, "ev": zero.ev_per_attempt},
            "edge_over_zero_edge": strict.pass_rate - zero.pass_rate, "dsr": dsr, "pbo": pbo,
            "gates_strict": g_strict, "gates_generous": g_gen,
            "winner": bool(g_strict["all"] and stress_ok and lookahead_ok),
            "generous_only": bool(g_gen["all"] and not g_strict["all"]),
            "oos_trades_csv": f"oos_{sym}_{c['setup']}.csv",
        })
        oos.assign(qty=qty).to_csv(run.dir / out[-1]["oos_trades_csv"], index=False)
        run.log(f"[{sym}] stage V {c['setup']}: OOS trades {summary['trades']}, pass {strict.pass_rate:.0%}, "
                f"EV {strict.ev_per_attempt:.0f}, gates {'ALL MET' if g_strict['all'] else 'not met'}")
    run.save("stage_V", out)
    run.save("meta", {"trials_used": run.trials, "trial_budget": run.cfg["trial_budget"], "source": run.source,
                      "finished": datetime.now().isoformat(timespec="seconds"), "trial_sharpe_std": sr_std,
                      "instruments": {s: {"screen_days": int(len(run.data(s)["screen_days"])),
                                          "valid_days": int(len(run.data(s)["valid_days"])),
                                          "holdout_days": int(run.data(s)["n_holdout"])} for s in run.cfg["instruments"]}})
    return out


RUNNERS = {"A": stage_a, "B": stage_b, "C": stage_c, "V": stage_v}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="PropKilla overnight research funnel")
    ap.add_argument("--config", default="config/overnight.yaml")
    ap.add_argument("--stage", default="all", choices=[*STAGES, "all"])
    ap.add_argument("--redo", action="store_true", help="re-run a stage that already has a result file")
    args = ap.parse_args(argv)
    try:
        run = Run(args.config)
    except Locked as e:
        print(f"LOCKED: {e}")
        return 4
    for s in (STAGES if args.stage == "all" else (args.stage,)):
        if run.load(f"stage_{s}") is not None and not args.redo:
            print(f"stage {s}: already done ({run.dir / f'stage_{s}.json'}); skipped")
            continue
        t0 = time.time()
        try:
            rows = RUNNERS[s](run)
        except BudgetExceeded as e:
            print(f"STOPPED: {e}")
            return 5
        print(f"stage {s}: {len(rows)} rows, {sum(1 for r in rows if r.get('advance', r.get('winner')))} advance, "
              f"{run.trials} of {run.cfg['trial_budget']} trials used, {time.time() - t0:.0f}s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
