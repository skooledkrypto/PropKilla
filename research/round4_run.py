"""Round 4: the last free ideas, through the Round 3 component funnel (stages A, C, V, K).

    uv run python -m research.round4_run --stage all
    uv run python -m research.round4_run --counts        # raw signal counts on screening days (no P&L, not a trial)

Rules are pre-registered in research/IDEA_BANK_ROUND4.md; numbers live in config/round4.yaml. The stages are the
Round 3 ones (research/round3_run.py); this file only adds what the new ideas need:
  * two-leg pairs as synthetic instruments (built from the legs' research bars, so the holdout is never loaded);
  * the Round 4 menu, with random-timing baselines for one-sided setups and clock exits for overnight trades.
"""
from __future__ import annotations

import argparse
import sys
import time

import numpy as np

from research import compose as cp
from research import round3_run as r3r
from research import round4 as r4
from research.backtest.engine import EngineConfig
from research.funnel import BudgetExceeded, Locked, Run

CFG = "config/round4.yaml"


class Run4(Run):
    def __init__(self, config_path: str = CFG, log=print):
        super().__init__(config_path, log)
        self.M = r4.MENU
        self.family_budget = dict(self.cfg["stage_caps"])
        for name in r4.PAIRS:
            self.instruments[name] = r4.pair_instrument(name, self.instruments)

    def data(self, sym: str) -> dict:
        if sym not in r4.PAIRS or sym in self._data:
            return super().data(sym)
        a, qa, b, qb = r4.PAIRS[sym]
        da, db = super().data(a), super().data(b)
        bars = r4.pair_bars(sym, {a: da["research"], b: db["research"]}, self.instruments)
        have = set(bars.unique_days().tolist())
        scr = np.array([x for x in da["screen_days"] if x in set(db["screen_days"].tolist()) and x in have])
        val = np.array([x for x in da["valid_days"] if x in set(db["valid_days"].tolist()) and x in have])
        days = np.concatenate([scr, val])
        research = bars.slice_days(days)
        out = {"research": research, "screen": research.slice_days(scr), "screen_days": scr, "valid_days": val,
               "research_days": days, "n_holdout": da["n_holdout"], "n_excluded": int(len(da["research_days"]) - len(days)),
               "engine": EngineConfig(flatten_time=self.instruments[sym].rth_end),
               "costs": r4.pair_costs(sym, self.instruments, {a: da["costs"], b: db["costs"]})}
        self._data[sym] = out
        self.log(f"[{sym}] pair of {qa} {a} against {qb} {b}: {len(scr)} screening days, {len(val)} validation days")
        return out

    def eval_limit(self, sym: str) -> int:
        if sym in r4.PAIRS:
            _, qa, _, qb = r4.PAIRS[sym]
            return int(self.firm.evaluation.contract_limit(True)) // (qa + qb)
        return super().eval_limit(sym)


def signal_counts(run: Run4) -> list[dict]:
    """How often each candidate's RAW signal fires on screening days. No trade is simulated and no P&L is read, so
    this is not a trial (the same kind of count as the activity pre-check of Rounds 1 and 2)."""
    run.ensure_cross()
    rows = []
    for s, v, sym in r4.CANDIDATES:
        ctx = cp.get_ctx(run.data(sym)["screen"])
        long, short = r4.SETUPS4[s][0](ctx, v)
        ok = np.isfinite(ctx.adr) & (ctx.adr > 0)
        ok &= ctx.rth if r4.SETUPS4[s][2] == "rth" else (ctx.bars.smin < r4.session_minute(ctx.bars.instrument.rth_end))
        sig = (np.asarray(long, bool) | np.asarray(short, bool)) & ok
        days = len(np.unique(ctx.bars.day))
        rows.append({"setup": s, "variant": v, "instrument": sym, "signal_days": int(len(np.unique(ctx.bars.day[sig]))),
                     "long_bars": int((np.asarray(long, bool) & ok).sum()), "short_bars": int((np.asarray(short, bool) & ok).sum()),
                     "screen_days": days})
    return rows


def stage_k(run: Run4) -> dict:
    v = run.load("stage_V") or []
    if any(x["survivor"] and x["instrument"] in r4.PAIRS for x in v):
        raise NotImplementedError("a two-leg pair met every component gate: the book must count its contracts per leg "
                                  "before it can be simulated (see docs/KNOWN_ISSUES.md)")
    return r3r.stage_k(run)


RUNNERS = {**r3r.RUNNERS, "K": stage_k}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="PropKilla Round 4: the last free ideas")
    ap.add_argument("--config", default=CFG)
    ap.add_argument("--stage", default="all", choices=[*r3r.STAGES, "all"])
    ap.add_argument("--counts", action="store_true")
    ap.add_argument("--redo", action="store_true")
    args = ap.parse_args(argv)
    try:
        run = Run4(args.config)
    except Locked as e:
        print(f"LOCKED: {e}")
        return 4
    if args.counts:
        for r in signal_counts(run):
            print(f"{r['setup']:12s} {str(r['variant']):28s} {r['instrument']:8s} days {r['signal_days']:4d} of {r['screen_days']}  "
                  f"long {r['long_bars']:5d} short {r['short_bars']:5d}")
        return 0
    for s in (r3r.STAGES if args.stage == "all" else (args.stage,)):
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
