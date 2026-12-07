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
from contextlib import contextmanager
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


class MenuR1:
    """The Round 1 menu (research/compose.py) behind the interface the funnel uses. Round 2: research/round2.py."""
    name, strategy = "round1", "composed"
    exits = cp.MENU_EXITS
    label = staticmethod(cp.label)

    def stage_a(self, sym):
        return [("round1", cp.spec(s, v)) for s, (variants, _) in cp.MENU_SETUPS.items() for v in variants]

    def family(self, setup):
        return "round1"

    def offered(self, setup, params, sym):
        return True

    def spec(self, *a, **k):
        return cp.spec(*a, **k)

    def filters(self, sym, index_symbols):
        return cp.filters_for(sym, index_symbols)

    def exit_neighbours(self, k):
        return exit_neighbours(k)

    def prepare(self, run):
        cp.CROSS.clear()
        for s in run.index_group:
            cp.CROSS[s] = cp.session_move(run.data(s)["research"])

    @contextmanager
    def cut(self, t_end):
        keep = dict(cp.CROSS)
        try:
            for k_, v_ in keep.items():
                cp.CROSS[k_] = v_[v_.index <= t_end]
            yield
        finally:
            cp.CROSS.clear()
            cp.CROSS.update(keep)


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
        self.act_min = float(self.thresholds["min_trades_per_day"])     # ACTIVITY GATE: average trades per trading day
        if int(self.cfg["prop_sim"]["horizon_days"]) != int(self.thresholds["max_eval_days"]):
            raise ValueError("prop_sim.horizon_days must equal thresholds.max_eval_days (the speed gate)")
        self.dir = resolve(self.cfg["run_dir"])
        self.dir.mkdir(parents=True, exist_ok=True)
        self.ledger = VariantLedger(self.dir / "trials.json")
        # lifetime ledger: every trial ever run on this dataset, across sessions. Never reset. Used by the Deflated Sharpe.
        self.lifetime = VariantLedger(resolve(self.cfg["lifetime_ledger"])) if self.cfg.get("lifetime_ledger") else None
        ex = d.get("excluded_days")
        self.excluded = json.loads(resolve(ex).read_text(encoding="utf-8")) if ex and resolve(ex).exists() else {}
        self._data: dict[str, dict] = {}
        self.sharpes: list[float] = self.load("sharpes") or []
        # Sharpe ratios of trials from earlier rounds on this dataset: the Deflated Sharpe uses the lifetime spread
        self.prior_sharpes: list[float] = [x for f in self.cfg.get("prior_sharpes", []) for x in json.loads(resolve(f).read_text(encoding="utf-8"))]
        if self.cfg.get("menu", "round1") == "round2":
            from research.round2 import MENU
            self.M = MENU
        elif self.cfg.get("menu") == "round3":
            from research.round3 import MENU
            self.M = MENU
        else:
            self.M = MenuR1()
        self.family_budget: dict = self.cfg.get("family_budget") or {}
        self.family_used: dict = self.load("family_trials") or {}
        self.index_group = [s for s in self.cfg.get("breadth_group", []) if s in self.cfg["instruments"]]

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
        research_all, n_holdout = days[:k_res], n - k_res
        df = df[day <= research_all[-1]]                  # the holdout is dropped here and never kept
        day = day[day <= research_all[-1]]
        # bad days found by the data checks (research days only) are removed; the split is made on what is left
        bad = set(int(x) for x in self.excluded.get(sym, []))
        if bad:
            keep = ~np.isin(day, list(bad))
            df = df[keep]
        research_days = np.array([x for x in research_all if int(x) not in bad])
        scr_share = sp["screen"] / (sp["screen"] + sp["validate"])
        k_scr = int(round(len(research_days) * scr_share))
        research = Bars.from_df(df, inst)
        out = {"research": research, "screen": research.slice_days(research_days[:k_scr]), "screen_days": research_days[:k_scr],
               "valid_days": research_days[k_scr:], "research_days": research_days, "n_holdout": n_holdout,
               "n_excluded": len(bad & set(research_all.tolist())),
               "engine": EngineConfig(flatten_time=inst.rth_end), "costs": load_costs(sym)}
        assert out["research"].unique_days()[-1] == research_days[-1]
        self._data[sym] = out
        self.log(f"[{sym}] {n} days: {k_scr} screening, {len(research_days) - k_scr} validation, {len(bad)} excluded, "
                 f"{n_holdout} holdout (locked, not loaded)")
        return out

    def ensure_cross(self) -> None:
        """Fill the cross-market data the menu needs from RESEARCH data only. No holdout."""
        self.M.prepare(self)

    # ------------------------------------------------------------------ trial accounting
    def count(self, stage: str, sym: str, param_sets: list[dict], family: str | None = None, soft: bool = False) -> bool:
        """Record trials. Refuses (raises, or returns False if soft) when the run budget or the family's
        pre-registered cap would be exceeded; nothing is recorded in that case."""
        before = self.ledger.total(self.source)
        key = self.ledger.key(self.source, f"stage{stage}", sym)
        new = {variant_hash(p) for p in param_sets} - set(self.ledger.data.get(key, []))
        msg = None
        if before + len(new) > int(self.cfg["trial_budget"]):
            msg = (f"stage {stage} on {sym} needs {len(new)} more trials; {before} of "
                   f"{self.cfg['trial_budget']} are used. The budget is fixed for this run.")
        elif family is not None and self.family_budget:
            used = sum(self.family_used.get(family, {}).values())
            if used + len(new) > int(self.family_budget.get(family, 0)):
                msg = (f"family {family}: stage {stage} on {sym} needs {len(new)} more trials; {used} of its cap of "
                       f"{self.family_budget.get(family, 0)} are used. Caps were fixed before Stage A.")
        if msg:
            if soft:
                self.log("TRIAL CAP: " + msg)
                return False
            raise BudgetExceeded(msg)
        if family is not None:
            fu = self.family_used.setdefault(family, {})
            fu[stage] = fu.get(stage, 0) + len(new)
            self.save("family_trials", self.family_used)
        self.ledger.record(self.source, f"stage{stage}", sym, param_sets)
        self.ledger.save()
        if self.lifetime is not None:
            self.lifetime.record(self.source, f"{self.dir.name}/stage{stage}", sym, param_sets)
            self.lifetime.save()
        return True

    @property
    def trials(self) -> int:
        return self.ledger.total(self.source)

    @property
    def lifetime_trials(self) -> int:
        return self.lifetime.total(self.source) if self.lifetime is not None else self.trials

    # ------------------------------------------------------------------ backtest + prop sim helpers
    def bt(self, sym: str, which: str, params: dict, costs=None, strategy: str | None = None) -> pd.DataFrame:
        d, strategy = self.data(sym), strategy or self.M.strategy
        return run_backtest(d[which], build_strategy(strategy, params, self.instruments[sym]), costs or d["costs"],
                            d["engine"]).trades

    def ref_overlay(self) -> dict:
        return {"risk_per_trade_usd": float(self.rules["reference_risk_usd"])}

    def eval_limit(self, sym: str) -> int:
        return int(self.firm.evaluation.contract_limit(self.instruments[sym].is_micro))

    def funded_limit(self, sym: str) -> int:
        return int(self.firm.funded.contract_limit(self.instruments[sym].is_micro))

    def prop(self, trades: pd.DataFrame, days, sym: str, overlay: dict | None = None, n_sims: int | None = None,
             reading="strict", flip: bool = False, horizon: int | None = None) -> ps.PropSimResult:
        pool = ps.build_day_pool(trades, days)
        if flip:
            pool = ps.flip_pool(pool)
        p = self.cfg["prop_sim"]
        return ps.monte_carlo(pool, self.firm.reading(reading), self.instruments[sym].is_micro,
                              n_sims=int(n_sims or p["n_sims_screen"]), horizon_days=int(horizon or p["horizon_days"]),
                              funded_horizon_days=int(p["funded_horizon_days"]), seed=int(p["seed"]) + (1 if flip else 0),
                              overlay=ps.Overlay(**(overlay or {})), block_days=int(p.get("block_days", 1)))

    def group(self, sym: str) -> list[str]:
        for g in self.cfg["related"]:
            if sym in g:
                return [s for s in g if s != sym and s in self.cfg["instruments"]]
        return []


def sized(tr: pd.DataFrame, risk_usd: float, limit: int) -> pd.DataFrame:
    """The trades at the size the bot would trade: contracts = floor(risk / stop-out cost of one contract), at most
    `limit`; trades where one contract already costs more than the risk cap are dropped. P&L columns are scaled."""
    if not len(tr):
        return tr.assign(size=pd.Series(dtype=float))
    unit = tr["stop_risk_usd"] / tr["qty"]
    q = np.minimum(np.floor(risk_usd / unit), limit)
    out = tr[q >= 1].copy()
    k = (q[q >= 1] / out["qty"]).to_numpy()
    for c in ("gross_pnl", "commission", "net_pnl", "mae_usd", "mfe_usd", "intra_dd_usd", "intra_ru_usd", "stop_risk_usd"):
        out[c] = out[c].to_numpy() * k
    out["size"] = q[q >= 1].to_numpy()
    return out.reset_index(drop=True)


def active_frac(tr: pd.DataFrame, days) -> float:
    """ACTIVITY (Connor, 2026-12-06): average trades per trading day. (The name is kept from the 60%-of-days rule.)"""
    return float(len(tr) / max(len(days), 1))


def tstats(tr: pd.DataFrame, days=None) -> dict:
    n = len(tr)
    act = None if days is None else active_frac(tr, days)
    if not n:
        return {"trades": 0, "gross_exp": 0.0, "net_exp": 0.0, "net": 0.0, "target_first": None, "stop_first": None,
                "neither": None, "win_rate": None, "active": act, "trades_per_day": 0.0}
    reason = tr["exit_reason"]
    stop = reason.isin(["stop", "stop_gap"]).mean()
    tgt = (reason == "target").mean()
    return {"trades": int(n), "gross_exp": float(tr["gross_pnl"].mean()), "net_exp": float(tr["net_pnl"].mean()),
            "net": float(tr["net_pnl"].sum()), "target_first": float(tgt), "stop_first": float(stop),
            "neither": float(1 - tgt - stop), "win_rate": float((tr["net_pnl"] > 0).mean()), "active": act,
            "trades_per_day": None if days is None else float(n / max(len(days), 1))}


def signal_day_frac(run: Run, sym: str, p: dict) -> float:
    """Upper bound on trades per screening day from the raw entry signals: the mean over days of
    min(signal bars that day, max trades per day). No trade is simulated and no P&L is seen."""
    bars = run.data(sym)["screen"]
    strat = build_strategy(run.M.strategy, p, run.instruments[sym])
    strat.prepare(bars)
    _, counts = np.unique(bars.day[strat.candidates()], return_counts=True)
    return float(np.minimum(counts, int(p["max_trades_per_day"])).sum() / max(len(run.data(sym)["screen_days"]), 1))


# ============================================================================ Stage A
def stage_a(run: Run) -> list[dict]:
    R, rows = run.rules, []
    run.ensure_cross()
    partial = run.load("stage_A_partial") or {}      # per-market checkpoint: a restart never repeats a finished market
    for sym in run.cfg["instruments"]:
        if sym in partial:
            rows += partial[sym]
            run.log(f"[{sym}] stage A: loaded from the checkpoint")
            continue
        n0 = len(rows)
        d = run.data(sym)
        bars, days = d["screen"], d["screen_days"]
        mid = days[len(days) // 2]
        menu_a = run.M.stage_a(sym)
        fam_of = {variant_hash(p): fam for fam, p in menu_a}
        all_specs = [p for _, p in menu_a]
        # activity pre-check: a setup whose raw signal fires on too few days cannot meet the activity floor
        specs = []
        for p in all_specs:
            f = signal_day_frac(run, sym, p)
            if f < run.act_min:
                rows.append({"instrument": sym, "family": fam_of[variant_hash(p)], "setup": p["setup"], "setup_params": p["setup_params"], **tstats(pd.DataFrame(), days),
                             "signal_days": f, "precheck_dropped": True, "base_gross_exp": None, "lift": None, "z": None,
                             "lift_h1": None, "lift_h2": None, "base_target_first": None,
                             "killed_by": [f"pre-check: at most {f:.2f} trades a day from its signals, below the activity gate (not run, not a trial)"]})
            else:
                specs.append((p, f))
        sig = [f for _, f in specs]
        specs = [p for p, _ in specs]
        for fam in sorted({fam_of[variant_hash(p)] for p in specs}):
            run.count("A", sym, [p for p in specs if fam_of[variant_hash(p)] == fam], fam)
        for p, f in zip(specs, sig):
            tr = run.bt(sym, "screen", p)
            row = {"instrument": sym, "family": fam_of[variant_hash(p)], "setup": p["setup"], "setup_params": p["setup_params"], **tstats(tr, days),
                   "signal_days": f, "precheck_dropped": False}
            run.sharpes.append(st.sharpe(st.daily_pnl(tr, days)))
            if len(tr) >= 20:
                idx = bars.index.get_indexer(pd.DatetimeIndex(tr["signal_time"]))
                p_long = float((tr["side"] > 0).mean())
                base, base_tf = [], []
                for seed in range(int(R["baseline_seeds"])):
                    rng = np.random.default_rng([seed, len(idx)])
                    sides = np.where(rng.random(len(idx)) < p_long, 1, -1).tolist()
                    rp = {"qty": 1, "entry_start": "rth_start", "entry_end": "rth_end",
                          "max_trades_per_day": p["max_trades_per_day"], "bars_idx": idx.tolist(), "sides": sides,
                          "exit": p["exit"]}
                    bt_ = run.bt(sym, "screen", rp, strategy="replay")
                    base.append(float(bt_["gross_pnl"].mean()))
                    base_tf.append(float((bt_["exit_reason"] == "target").mean()))
                se = float(tr["gross_pnl"].std(ddof=1) / np.sqrt(len(tr)))
                bm, bsd = float(np.mean(base)), float(np.std(base, ddof=1))
                h1, h2 = tr[tr["trading_day"] < mid], tr[tr["trading_day"] >= mid]
                row.update(base_gross_exp=bm, lift=row["gross_exp"] - bm, base_target_first=float(np.mean(base_tf)),
                           z=(row["gross_exp"] - bm) / max(np.hypot(se, bsd), 1e-9),
                           lift_h1=float(h1["gross_pnl"].mean() - bm) if len(h1) else None,
                           lift_h2=float(h2["gross_pnl"].mean() - bm) if len(h2) else None)
            else:
                row.update(base_gross_exp=None, lift=None, z=None, lift_h1=None, lift_h2=None, base_target_first=None)
            rows.append(row)
        run.log(f"[{sym}] stage A: {len(specs)} setups tested, {len(all_specs) - len(specs)} dropped by the activity "
                f"pre-check ({run.trials} trials used)")
        run.save("sharpes", run.sharpes)
        partial[sym] = rows[n0:]
        run.save("stage_A_partial", partial)

    # ---- selection (pre-registered)
    tested = [r for r in rows if not r["precheck_dropped"]]
    zmap = {(r["instrument"], r["setup"], json.dumps(r["setup_params"], sort_keys=True)): (r["z"] if r["z"] is not None else -9) for r in tested}
    for r in tested:
        why = []
        if r["trades"] < R["a_min_trades"]:
            why.append(f"fewer than {R['a_min_trades']} trades")
        if (r["active"] or 0) < run.act_min:
            why.append(f"fewer than {run.act_min:g} trades per day (activity gate)")
        if r["z"] is None or r["z"] < R["a_min_z"]:
            why.append(f"lift over random below z {R['a_min_z']}")
        if r["gross_exp"] <= 0:
            why.append("no profit before costs")
        if not ((r["lift_h1"] or -1) > 0 and (r["lift_h2"] or -1) > 0):
            why.append("lift not positive in both halves")
        me = json.dumps(r["setup_params"], sort_keys=True)
        sibs = [z for (i, s, v), z in zmap.items() if i == r["instrument"] and s == r["setup"] and v != me]
        if not sibs:    # one-variant setups: the neighbour is the same setup on a related instrument
            sibs = [z for (i, s, v), z in zmap.items() if s == r["setup"] and i != r["instrument"]
                    and (i in run.group(r["instrument"]) or not run.group(r["instrument"]))]
        r["neighbour_z"] = max(sibs) if sibs else None
        if not sibs or max(sibs) < R["a_neighbour_z"]:
            why.append("no neighbour with lift (not a plateau)")
        r["killed_by"] = why
    ok = sorted([r for r in tested if not r["killed_by"]], key=lambda r: -r["z"])
    seen, n_adv, reserved = set(), 0, {}
    path, short = int(R.get("path_trials", 0)), R.get("short_path") or {}
    for r in ok:
        k = (r["instrument"], r["setup"])
        fam = r.get("family")
        if k in seen:
            r["killed_by"] = ["a better variant of the same setup advanced"]
        elif n_adv >= R["a_max_advance"]:
            r["killed_by"] = [f"outside the top {R['a_max_advance']} by z"]
        else:
            if run.family_budget and path:      # a survivor starts only if its family can pay for its whole path
                need = int(short.get(fam, path))
                room = int(run.family_budget.get(fam, 0)) - sum(run.family_used.get(fam, {}).values()) - reserved.get(fam, 0)
                if room < need:
                    r["killed_by"] = [f"passed Stage A, but the family's trial cap has no room for another full run "
                                      f"({room} left, {need} needed): not started, not a winner"]
                    continue
                reserved[fam] = reserved.get(fam, 0) + need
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
    r = run.prop(tr, days, sym, run.ref_overlay()) if len(tr) else None
    return {**tstats(tr, days), "ev": r.ev_per_attempt if r else None, "pass_rate": r.pass_rate if r else None,
            "avg_qty": r.avg_qty_eval if r else None, "sharpe": st.sharpe(st.daily_pnl(tr, days))}


def stage_b(run: Run) -> list[dict]:
    R, out = run.rules, []
    run.ensure_cross()
    for a in [r for r in run.load("stage_A") if r["advance"]]:
        sym, base_p = a["instrument"], run.M.spec(a["setup"], a["setup_params"])
        fam = run.M.family(a["setup"])
        base = _score(run, sym, base_p)
        singles = []
        menu = [] if fam in (R.get("short_path") or {}) else run.M.filters(sym, run.index_group)   # short path: no filters
        specs = [run.M.spec(a["setup"], a["setup_params"], [f]) for f in menu]
        if not run.count("B", sym, specs, fam, soft=True):
            out.append({"instrument": sym, "family": fam, "setup": a["setup"], "setup_params": a["setup_params"], "base": base,
                        "singles": [], "pairs": [], "chosen_filters": [], "chosen": {**base, "filters": []},
                        "rejected_for_activity": 0, "killed_by": ["family trial cap reached before Stage B (not completed)"]})
            continue
        ok = lambda s: bool(s["trades"] >= R["b_min_trades"] and (s["active"] or 0) >= run.act_min)
        for f, p in zip(menu, specs):
            s = _score(run, sym, p)
            s.update(filters=[list(f)], enough=ok(s))
            s["helps"] = bool(s["enough"] and s["ev"] is not None and s["ev"] > base["ev"] and s["net_exp"] > base["net_exp"])
            singles.append(s)
        best_per_family = {}
        for s in sorted([s for s in singles if s["helps"]], key=lambda s: -s["ev"]):
            best_per_family.setdefault(s["filters"][0][0], s)
        top = list(best_per_family.values())[:3]
        pair_specs = [[top[i]["filters"][0], top[j]["filters"][0]] for i in range(len(top)) for j in range(i + 1, len(top))]
        pairs = []
        if pair_specs and not run.count("B", sym, [run.M.spec(a["setup"], a["setup_params"], f) for f in pair_specs], fam, soft=True):
            pair_specs = []
        for f in pair_specs:
            s = _score(run, sym, run.M.spec(a["setup"], a["setup_params"], f))
            s.update(filters=f, enough=ok(s))
            pairs.append(s)
        cands = [{**base, "filters": []}] + [s for s in singles + pairs if s["enough"] and s.get("helps", True)]
        cands = [c for c in cands if c["ev"] is not None]
        best = max(cands, key=lambda c: (c["ev"], -len(c["filters"])))
        killed = [] if best["net_exp"] > 0 else ["no profit after costs with any allowed filter"]
        out.append({"instrument": sym, "family": fam, "setup": a["setup"], "setup_params": a["setup_params"], "base": base,
                    "singles": singles, "pairs": pairs, "chosen_filters": best["filters"], "chosen": best,
                    "rejected_for_activity": sum(1 for s in singles + pairs if (s["active"] or 0) < run.act_min),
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
            ds = abs(cp.BRACKET_STOPS.index(o["stop"]) - cp.BRACKET_STOPS.index(ex["stop"]))
            dr = abs(cp.BRACKET_RRS.index(o["rr"]) - cp.BRACKET_RRS.index(ex["rr"]))
            if ds + dr == 1:
                out.append(j)
        elif ex["kind"] == "time":
            if abs(cp.TIME_HOLDS.index(o["hold_min"]) - cp.TIME_HOLDS.index(ex["hold_min"])) == 1:
                out.append(j)
        else:
            out.append(j)
    return out


RISK_KEYS = ("risk_per_trade_usd", "daily_profit_cap_usd", "daily_loss_stop", "payout_reserve")


def risk_grid(run: Run, sym: str) -> list[dict]:
    g = run.cfg["risk_grid"]
    return [{"risk_per_trade_usd": q, "daily_profit_cap_usd": c, "daily_loss_stop": s, "payout_reserve": r}
            for q in g["risk_per_trade_usd"] for c in g["daily_profit_cap_usd"] for s in g["daily_loss_stop"]
            for r in g["payout_reserve"]]


def stage_c(run: Run) -> list[dict]:
    out = []
    run.ensure_cross()
    info_h = int(run.cfg["prop_sim"].get("info_horizon_days", 0))
    for b in [r for r in run.load("stage_B") if r["advance"]]:
        sym = b["instrument"]
        d = run.data(sym)
        fam, EX = run.M.family(b["setup"]), run.M.exits
        specs = [run.M.spec(b["setup"], b["setup_params"], b["chosen_filters"], ex) for ex in EX]
        if not run.count("C", sym, specs, fam, soft=True):
            out.append({"instrument": sym, "family": fam, "setup": b["setup"], "setup_params": b["setup_params"],
                        "filters": b["chosen_filters"], "exits": [], "risk": [], "chosen_risk": None, "chosen_exit": None,
                        "killed_by": ["family trial cap reached before Stage C (not completed)"]})
            continue
        exits = [{"exit": ex, **_score(run, sym, p)} for ex, p in zip(EX, specs)]
        for k, e in enumerate(exits):
            e["active_ok"] = bool((e["active"] or 0) >= run.act_min)
            nb = [exits[j]["ev"] for j in run.M.exit_neighbours(k) if exits[j]["ev"] is not None]
            e["plateau_ev"] = None if e["ev"] is None or not nb or not e["active_ok"] else min(e["ev"], float(np.mean(nb)))
        ranked = [k for k in np.argsort([-(e["plateau_ev"] if e["plateau_ev"] is not None else -1e18) for e in exits])]
        k = int(ranked[0])
        chosen = exits[k]
        row = {"instrument": sym, "family": fam, "setup": b["setup"], "setup_params": b["setup_params"], "filters": b["chosen_filters"],
               "exits": exits, "chosen_exit": chosen["exit"], "exit_index": k, "exit_plateau_ev": chosen["plateau_ev"],
               "neighbour_exits": [EX[j] for j in run.M.exit_neighbours(k)], "killed_by": []}
        if chosen["plateau_ev"] is None:
            row["killed_by"].append("no exit meets the activity floor on a plateau")
            row.update(risk=[], chosen_risk=None)
            out.append(row)
            continue
        # ---- sizing and daily risk rules (prop simulator overlay) on the chosen exit
        tr = run.bt(sym, "screen", specs[k])
        grid = risk_grid(run, sym)
        if fam in (run.rules.get("short_path") or {}):     # short path: the three risk sizes only
            grid = [g for g in grid if g["daily_profit_cap_usd"] is None and g["daily_loss_stop"] is None and not g["payout_reserve"]]
        if not run.count("C", sym, [{**specs[k], "risk": g} for g in grid], fam, soft=True):
            row["killed_by"].append("family trial cap reached before the sizing grid (not completed)")
            row.update(risk=[], chosen_risk=None)
            out.append(row)
            continue
        risk = []
        for g in grid:
            r = run.prop(tr, d["screen_days"], sym, g)
            risk.append({**g, "ev": r.ev_per_attempt, "pass_rate": r.pass_rate, "blow_rate": r.blow_rate,
                         "timeout_rate": r.timeout_rate, "funded_blow": r.funded_blow_rate, "payout": r.funded_payout_mean,
                         "avg_qty_eval": r.avg_qty_eval, "avg_qty_funded": r.avg_qty_funded, "risk_skip": r.risk_skip_rate})
        qs = sorted({g["risk_per_trade_usd"] for g in grid})
        for x in risk:
            near = [y["ev"] for y in risk if all(y[kk] == x[kk] for kk in RISK_KEYS[1:])
                    and abs(qs.index(y["risk_per_trade_usd"]) - qs.index(x["risk_per_trade_usd"])) == 1]
            x["plateau_ev"] = min(x["ev"], float(np.mean(near))) if near else x["ev"]
        best = max(risk, key=lambda x: x["plateau_ev"])
        row.update(risk=risk, chosen_risk=best)
        if info_h:      # information only: the same setting with more time than the speed gate allows (screening data)
            r = run.prop(tr, d["screen_days"], sym, {kk: best[kk] for kk in RISK_KEYS}, horizon=info_h)
            row["info_long_horizon"] = {"days": info_h, "pass_rate": r.pass_rate, "ev": r.ev_per_attempt,
                                        "median_days_to_pass": r.median_days_to_pass}
        if best["plateau_ev"] <= 0:
            row["killed_by"].append("no sizing / daily-risk setting with positive EV on a plateau (evaluation inside the speed gate)")
        out.append(row)
        run.log(f"[{sym}] stage C {b['setup']}: exit {chosen['exit']}, risk {best} ({run.trials} trials)")
    for r in out:
        r["advance"] = not r["killed_by"]
    run.save("sharpes", run.sharpes)
    run.save("stage_C", out)
    return out


# ============================================================================ Stage V (validation data)
def gates(th: dict, summary: dict, dsr: dict, pbo: dict, sim, edge: float, sized_net: float, active: float,
          recent_net: float) -> dict:
    def ge(v, lim):
        return None if v is None or (isinstance(v, float) and np.isnan(v)) else bool(v >= lim)
    g = {"oos_trades": ge(summary["trades"], th["min_oos_trades"]),
         "oos_profit": bool(summary["net_pnl"] > 0 and sized_net > 0),
         "pass_rate": ge(sim.pass_rate, th["min_mc_pass_rate"]),            # on the speed-gate horizon: a timeout is a fail
         "edge_over_zero_edge": ge(edge, th["min_edge_over_zero_edge_pass_rate"]),
         "deflated_sharpe": ge(dsr.get("dsr"), th["min_deflated_sharpe_prob"]),
         "pbo": None if pbo.get("pbo") is None or np.isnan(pbo["pbo"]) else bool(pbo["pbo"] <= th["max_pbo"]),
         "positive_ev": bool(sim.ev_per_attempt > 0),
         "activity": bool(active >= th["min_trades_per_day"]),
         "recency": bool(recent_net > 0) if th.get("require_recent_12m_profit") else True}
    g["all"] = all(v is True for v in g.values())
    return g


def _sim_row(r) -> dict:
    return {"pass_rate": r.pass_rate, "pass_ci95": list(r.pass_rate_ci95), "blow_rate": r.blow_rate,
            "timeout_rate": r.timeout_rate, "avg_days_to_pass": r.avg_days_to_pass,
            "median_days_to_pass": r.median_days_to_pass, "pass_within": r.pass_within, "horizon_days": r.horizon_days,
            "eval_dip_rate": r.eval_dip_rate, "pass_rate_no_dip": r.pass_rate_no_dip, "funded_dip_rate": r.funded_dip_rate,
            "avg_qty_eval": r.avg_qty_eval, "avg_qty_funded": r.avg_qty_funded, "funded_clip_rate": r.funded_clip_rate,
            "risk_skip_rate": r.risk_skip_rate,
            "funded_survival": 1 - r.funded_blow_rate, "funded_any_payout": r.funded_any_payout_rate,
            "funded_payout_count": r.funded_payout_count_mean,
            "expected_payout": r.funded_payout_mean, "ev": r.ev_per_attempt, "cost_per_pass": r.cost_per_pass}


def _same_trades(a: pd.DataFrame, b: pd.DataFrame) -> bool:
    return bool(len(a) == len(b) and np.allclose(a["net_pnl"], b["net_pnl"])
                and (a["entry_time"].to_numpy() == b["entry_time"].to_numpy()).all())


def stage_v(run: Run) -> list[dict]:
    R, out, th = run.rules, [], run.thresholds
    run.ensure_cross()
    P = run.cfg["prop_sim"]
    n_final, info_h = int(P["n_sims_final"]), int(P.get("info_horizon_days", 0))
    all_sr = run.prior_sharpes + run.sharpes          # every trial ever run on this dataset
    sr_std = float(np.std(all_sr, ddof=1)) if len(all_sr) > 1 else None
    for c in [r for r in run.load("stage_C") if r["advance"]]:
        sym = c["instrument"]
        d = run.data(sym)
        vdays = d["valid_days"]
        vset = set(vdays.tolist())
        risk = c["chosen_risk"]
        ov = {k: risk[k] for k in RISK_KEYS}
        rk, e_lim, f_lim = float(risk["risk_per_trade_usd"]), run.eval_limit(sym), run.funded_limit(sym)
        on_valid = lambda tr: tr[tr["trading_day"].isin(vset)].reset_index(drop=True)
        mk0 = lambda ex, filters, delay=0: run.M.spec(c["setup"], c["setup_params"], filters, ex, delay)
        fam = run.M.family(c["setup"])

        # ---- Stage D removal tests: one component out at a time, fixed Stage C choice, validation days
        def measure(tr, overlay=ov):
            tr = on_valid(tr)
            z = sized(tr, rk, e_lim)
            r = run.prop(tr, vdays, sym, overlay) if len(tr) else None
            return {"trades": int(len(z)), "net": float(z["net_pnl"].sum()), "active": active_frac(z, vdays),
                    "ev": r.ev_per_attempt if r else None, "pass_rate": r.pass_rate if r else None}
        ex = c["chosen_exit"]
        full0 = run.bt(sym, "research", mk0(ex, c["filters"]))
        full_m = measure(full0)
        removal = [{"removed": "nothing (strategy as chosen in Stage C)", **full_m}]
        d_specs = [(f"filter {f[0]}:{f[1]}", f, mk0(ex, [x for x in c["filters"] if x != f])) for f in c["filters"]]
        if ex["kind"] != "session":
            feature = {"bracket": "profit target", "trail": "trailing stop", "time": "time stop"}[ex["kind"]]
            d_specs.append((f"{feature} (stop and end-of-session exit only)", None, mk0({"kind": "session", "stop": ex["stop"]}, c["filters"])))
        if not run.count("D", sym, [p for _, _, p in d_specs] + [{**mk0(ex, c["filters"]), "risk": "none"}], fam, soft=True):
            out.append({"instrument": sym, "family": fam, "setup": c["setup"], "setup_params": c["setup_params"], "filters": c["filters"],
                        "exit": ex, "risk": risk, "label": run.M.label(mk0(ex, c["filters"])), "winner": False,
                        "not_completed": "family trial cap reached before validation"})
            continue
        drop = []
        for name, f, p in d_specs:
            m = measure(run.bt(sym, "research", p))
            keep = bool(m["net"] < full_m["net"])
            removal.append({"removed": name, **m, "keep": keep})
            if f is not None and not keep:
                drop.append(f)
        m = measure(full0, overlay={"risk_per_trade_usd": rk})
        removal.append({"removed": "daily risk rules (profit cap, daily stop, payout reserve)", **m,
                        "keep": bool((m["ev"] or -1e18) < (full_m["ev"] or -1e18))})
        # keep only the filters whose removal made out-of-sample results worse
        filters = [f for f in c["filters"] if f not in drop]
        mk = lambda ex_, delay=0: mk0(ex_, filters, delay)
        base_p = mk(ex)
        full = full0 if not drop else run.bt(sym, "research", base_p)
        if drop:
            run.count("D", sym, [base_p], fam, soft=True)
            removal.append({"removed": "FINAL: " + ", ".join(f"{a}:{b}" for a, b in drop) + " dropped (not worse without)",
                            **measure(full)})

        # ---- walk-forward: each validation fold trades the plateau member that did best on everything before it
        variants = [ex] + c["neighbour_exits"]
        vtr = [full] + [run.bt(sym, "research", mk(e)) for e in c["neighbour_exits"]]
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
        z_eval, z_fund = sized(oos, rk, e_lim), sized(oos, rk, f_lim)
        active = active_frac(z_eval, vdays)
        rdays = set(vdays[-int(th.get("recent_window_days", 252)):].tolist())
        recent = z_eval[z_eval["trading_day"].isin(rdays)]
        recent_net = float(recent["net_pnl"].sum())

        # ---- look-ahead checks: trades on the first 60% of days must not change when later data is removed,
        # first from this instrument's bars, then also from the other instruments' series used by the breadth filter
        cut = d["research_days"][: int(len(d["research_days"]) * 0.6)]
        cut_bars = d["research"].slice_days(cut)
        strat = lambda: build_strategy(run.M.strategy, base_p, run.instruments[sym])
        a = full[full["trading_day"].isin(set(cut.tolist()))].reset_index(drop=True)
        short = run_backtest(cut_bars, strat(), d["costs"], d["engine"]).trades
        lookahead_ok = _same_trades(a, short)
        with run.M.cut(cut_bars.index[-1]):
            cut_bars2 = d["research"].slice_days(cut)          # a fresh object, so nothing cached is reused
            short2 = run_backtest(cut_bars2, strat(), d["costs"], d["engine"]).trades
            lookahead_ok = lookahead_ok and _same_trades(a, short2)

        # ---- stress (fixed choice, validation days, at evaluation size)
        costs = d["costs"]
        stress = []
        def add(name, tr, s_=sym):
            t = sized(on_valid(tr) if s_ == sym else tr, rk, run.eval_limit(s_))
            stress.append({"test": name, "trades": int(len(t)), "net": float(t["net_pnl"].sum()), "ok": bool(t["net_pnl"].sum() > 0)})
        add("2x slippage", run.bt(sym, "research", base_p, replace(costs, slippage_ticks_per_side=2 * costs.slippage_ticks_per_side)))
        add("+$1 commission per round turn", run.bt(sym, "research", base_p,
                                                    replace(costs, commission_per_contract_round_turn=costs.commission_per_contract_round_turn + 1)))
        add("entries delayed one bar", run.bt(sym, "research", mk(ex, delay=1)))
        dv = st.daily_pnl(sized(on_valid(full), rk, e_lim), vdays).sort_values()
        k5 = max(1, int(np.ceil(0.05 * (dv != 0).sum())))
        stress.append({"test": "best 5% of trading days removed", "trades": None, "net": float(dv.iloc[:-k5].sum()),
                       "ok": bool(dv.iloc[:-k5].sum() > 0)})
        rel_ok = []
        for other in run.group(sym):
            if not run.M.offered(c["setup"], c["setup_params"], other):
                continue
            do = run.data(other)
            t = run.bt(other, "research", base_p)
            add(f"same rules on {other}", t[t["trading_day"].isin(set(do["valid_days"].tolist()))], other)
            rel_ok.append(stress[-1]["ok"])
        stress_ok = all(x["ok"] for x in stress if not x["test"].startswith("same rules")) and (any(rel_ok) or not rel_ok)

        # ---- prop fit: two-stage Monte Carlo, drawdown checked at the close; both drawdown-lock readings; zero edge
        strict = run.prop(oos, vdays, sym, ov, n_final, "strict")
        gen = run.prop(oos, vdays, sym, ov, n_final, "generous")
        zero = run.prop(oos, vdays, sym, ov, n_final, "strict", flip=True)
        zero_g = run.prop(oos, vdays, sym, ov, n_final, "generous", flip=True)
        long_h = run.prop(oos, vdays, sym, ov, n_final, "strict", horizon=info_h) if info_h else None

        # ---- statistics (Deflated Sharpe with the lifetime trial count)
        dsr = st.deflated_sharpe(daily.to_numpy(), n_trials=run.lifetime_trials, trial_sharpe_std=sr_std)
        etr = [run.bt(sym, "research", mk(e)) for e in run.M.exits]
        mat = np.column_stack([st.daily_pnl(t, d["research_days"]).to_numpy() for t in etr])
        pbo = pbo_cscv(mat, n_blocks=10)
        sized_net = float(z_eval["net_pnl"].sum())
        g_strict = gates(th, summary, dsr, pbo, strict, strict.pass_rate - zero.pass_rate, sized_net, active, recent_net)
        g_gen = gates(th, summary, dsr, pbo, gen, gen.pass_rate - zero_g.pass_rate, sized_net, active, recent_net)
        funded_net = float(z_fund["net_pnl"].sum())
        eval_size_only = bool(funded_net <= 0 or (strict.funded_clip_rate > 0.25 and strict.funded_any_payout_rate < 0.5))
        out.append({
            "instrument": sym, "family": fam, "setup": c["setup"], "setup_params": c["setup_params"], "filters": filters,
            "filters_dropped": drop, "exit": ex, "risk": risk, "label": run.M.label(base_p), "folds": folds,
            "oos": {**summary, "net_at_eval_size": sized_net, "net_at_funded_size": funded_net,
                    "avg_size_eval": float(z_eval["size"].mean()) if len(z_eval) else None,
                    "avg_size_funded": float(z_fund["size"].mean()) if len(z_fund) else None,
                    "trades_sized": int(len(z_eval)), "active": active, "recent_net": recent_net,
                    "recent_trades": int(len(recent)), "best_day_sized": float(st.daily_pnl(z_eval, vdays).max())},
            "lookahead_ok": bool(lookahead_ok),
            "removal": removal, "stress": stress, "stress_ok": bool(stress_ok),
            "strict": _sim_row(strict), "generous": _sim_row(gen),
            "long_horizon": _sim_row(long_h) if long_h else None,
            "zero_edge": {"pass_rate": zero.pass_rate, "ev": zero.ev_per_attempt},
            "edge_over_zero_edge": strict.pass_rate - zero.pass_rate, "dsr": dsr, "pbo": pbo,
            "gates_strict": g_strict, "gates_generous": g_gen,
            "winner": bool(g_strict["all"] and stress_ok and lookahead_ok),
            "generous_only": bool(g_gen["all"] and not g_strict["all"]),
            "eval_size_only": eval_size_only,
            "passes_only_with_more_time": bool(long_h is not None and not g_strict["pass_rate"]
                                               and long_h.pass_rate >= th["min_mc_pass_rate"]),
            "oos_trades_csv": f"oos_{sym}_{c['setup']}.csv",
        })
        z_eval.to_csv(run.dir / out[-1]["oos_trades_csv"], index=False)
        run.log(f"[{sym}] stage V {c['setup']}: OOS trades {summary['trades']}, pass {strict.pass_rate:.0%}, "
                f"EV {strict.ev_per_attempt:.0f}, gates {'ALL MET' if g_strict['all'] else 'not met'}")
    run.save("stage_V", out)
    run.save("meta", {"trials_used": run.trials, "lifetime_trials": run.lifetime_trials, "trial_budget": run.cfg["trial_budget"],
                      "source": run.source, "finished": datetime.now().isoformat(timespec="seconds"), "trial_sharpe_std": sr_std,
                      "family_trials": run.family_used, "family_budget": run.family_budget,
                      "instruments": {s: {"screen_days": int(len(run.data(s)["screen_days"])),
                                          "valid_days": int(len(run.data(s)["valid_days"])),
                                          "excluded_days": int(run.data(s)["n_excluded"]),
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
