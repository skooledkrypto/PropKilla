"""Parity checker: NinjaTrader trade list vs Python backtest trade list for the same dates.

Use it two ways:
  * Strategy Analyzer export vs Python backtest  -> does the C# port trade the same as the research code?
  * Sim / live account export vs Python backtest -> does reality match the backtest? (journal/compare.py)

Trades are paired by instrument, side and entry time (within a tolerance). Each pair is then checked for
entry price, exit price, exit time, quantity and P&L. Anything unpaired is reported as missing on one side.

Timestamp note: Python stamps a fill at the OPEN of the fill bar. NinjaTrader's Strategy Analyzer, without
tick replay, stamps it with the bar's CLOSE time. On 1-minute bars that is a constant 60-second offset, so
the default tolerance is 90 seconds and the report shows the median offset it found.

    uv run python -m journal.parity --nt export.csv --strategy orb --market MNQ --start 2025-01-01 --end 2025-03-01
"""
from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

from config.loader import load_costs, load_instruments, load_yaml
from journal import nt_import, schema


@dataclass(frozen=True)
class Tolerance:
    time_seconds: float = 90.0
    exit_time_seconds: float = 90.0
    price_ticks: float = 1.0
    pnl_usd: float = 1.0


@dataclass
class ParityResult:
    matched: pd.DataFrame            # one row per pair, with the differences
    only_a: pd.DataFrame
    only_b: pd.DataFrame
    mismatches: pd.DataFrame         # matched rows that break a tolerance
    labels: tuple[str, str] = ("ninjatrader", "python")
    summary: dict = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        return not len(self.only_a) and not len(self.only_b) and not len(self.mismatches)


def compare_trades(a: pd.DataFrame, b: pd.DataFrame, tick_size: float, tol: Tolerance = Tolerance(),
                   labels: tuple[str, str] = ("ninjatrader", "python")) -> ParityResult:
    """a and b must be in the journal schema (journal.schema.normalize)."""
    a = a.sort_values("entry_time").reset_index(drop=True)
    b = b.sort_values("entry_time").reset_index(drop=True)
    used_b: set[int] = set()
    pairs = []
    b_times = b["entry_time"].dt.as_unit("ns").astype("int64").to_numpy() if len(b) else np.array([], dtype="int64")
    ns = int(tol.time_seconds * 1e9)
    for i, ra in a.iterrows():
        ta = ra["entry_time"].value
        lo, hi = np.searchsorted(b_times, ta - ns, "left"), np.searchsorted(b_times, ta + ns, "right")
        best, best_dt = None, None
        for j in range(lo, hi):
            if j in used_b or b.at[j, "side"] != ra["side"] or b.at[j, "instrument"] != ra["instrument"]:
                continue
            dt = abs(int(b_times[j]) - ta)
            if best is None or dt < best_dt:
                best, best_dt = j, dt
        if best is not None:
            used_b.add(best)
            pairs.append((i, best))

    rows = []
    for i, j in pairs:
        ra, rb = a.loc[i], b.loc[j]
        rows.append({
            "instrument": ra["instrument"], "side": int(ra["side"]),
            "entry_time_a": ra["entry_time"], "entry_time_b": rb["entry_time"],
            "entry_dt_s": (ra["entry_time"] - rb["entry_time"]).total_seconds(),
            "exit_dt_s": (ra["exit_time"] - rb["exit_time"]).total_seconds(),
            "qty_a": int(ra["qty"]), "qty_b": int(rb["qty"]),
            "entry_price_a": ra["entry_price"], "entry_price_b": rb["entry_price"],
            "entry_diff_ticks": (ra["entry_price"] - rb["entry_price"]) / tick_size,
            "exit_price_a": ra["exit_price"], "exit_price_b": rb["exit_price"],
            "exit_diff_ticks": (ra["exit_price"] - rb["exit_price"]) / tick_size,
            # slippage: how much worse side A filled than side B, in ticks (positive = worse)
            "entry_slip_ticks": (ra["entry_price"] - rb["entry_price"]) / tick_size * ra["side"],
            "exit_slip_ticks": (rb["exit_price"] - ra["exit_price"]) / tick_size * ra["side"],
            "net_pnl_a": ra["net_pnl"], "net_pnl_b": rb["net_pnl"], "pnl_diff": ra["net_pnl"] - rb["net_pnl"],
            "exit_reason_a": ra["exit_reason"], "exit_reason_b": rb["exit_reason"],
        })
    matched = pd.DataFrame(rows)
    only_a = a.drop(index=[i for i, _ in pairs]).reset_index(drop=True)
    only_b = b.drop(index=[j for _, j in pairs]).reset_index(drop=True)

    if len(matched):
        offset = float(matched["entry_dt_s"].median())
        problems = []
        for _, m in matched.iterrows():
            why = []
            if m["qty_a"] != m["qty_b"]:
                why.append(f"quantity {m['qty_a']} vs {m['qty_b']}")
            if abs(m["entry_diff_ticks"]) > tol.price_ticks + 1e-9:
                why.append(f"entry price differs {m['entry_diff_ticks']:+.1f} ticks")
            if abs(m["exit_diff_ticks"]) > tol.price_ticks + 1e-9:
                why.append(f"exit price differs {m['exit_diff_ticks']:+.1f} ticks")
            if abs(m["exit_dt_s"] - offset) > tol.exit_time_seconds:
                why.append(f"exit time differs {m['exit_dt_s'] - offset:+.0f} s beyond the usual offset")
            if abs(m["pnl_diff"]) > tol.pnl_usd * max(m["qty_a"], 1) + 1e-9:
                why.append(f"P&L differs {m['pnl_diff']:+.2f}")
            problems.append("; ".join(why))
        matched["problem"] = problems
        mism = matched[matched["problem"] != ""].reset_index(drop=True)
    else:
        matched = pd.DataFrame(columns=["entry_time_a", "instrument", "side", "problem", "entry_slip_ticks", "exit_slip_ticks", "qty_a"])
        offset, mism = float("nan"), matched
    summary = {
        "trades_a": int(len(a)), "trades_b": int(len(b)), "matched": int(len(matched)),
        "only_a": int(len(only_a)), "only_b": int(len(only_b)), "mismatched": int(len(mism)),
        "median_entry_offset_s": offset,
        "net_a": float(a["net_pnl"].sum()) if len(a) else 0.0, "net_b": float(b["net_pnl"].sum()) if len(b) else 0.0,
        "mean_entry_slip_ticks": float(matched["entry_slip_ticks"].mean()) if len(matched) else float("nan"),
        "mean_exit_slip_ticks": float(matched["exit_slip_ticks"].mean()) if len(matched) else float("nan"),
    }
    return ParityResult(matched, only_a, only_b, mism, labels, summary)


def to_markdown(res: ParityResult, title: str = "Parity check") -> str:
    a, b = res.labels
    s = res.summary
    L = [f"# {title}", "", f"**Result: {'MATCH' if res.ok else 'MISMATCH'}**", "",
         f"| | {a} | {b} |", "|---|---|---|",
         f"| Trades | {s['trades_a']} | {s['trades_b']} |",
         f"| Net P&L | {s['net_a']:,.2f} | {s['net_b']:,.2f} |",
         f"| Unmatched trades | {s['only_a']} | {s['only_b']} |", "",
         f"- Paired trades: {s['matched']}, of which {s['mismatched']} break a tolerance.",
         f"- Median entry-time offset ({a} minus {b}): {s['median_entry_offset_s']:.0f} s "
         f"(a constant one-bar offset is expected: see journal/parity.py).",
         f"- Mean entry slippage of {a} vs {b}: {s['mean_entry_slip_ticks']:+.2f} ticks; exit: "
         f"{s['mean_exit_slip_ticks']:+.2f} ticks (positive = {a} filled worse).", ""]

    def table(df, cols, heading):
        if not len(df):
            return
        L.extend([f"## {heading}", "", "| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)])
        for _, r in df.head(50).iterrows():
            L.append("| " + " | ".join(str(r[c]) for c in cols) + " |")
        if len(df) > 50:
            L.append(f"\n({len(df) - 50} more rows not shown)")
        L.append("")

    table(res.mismatches, ["entry_time_a", "instrument", "side", "problem"], "Paired trades that differ")
    simple = ["entry_time", "instrument", "side", "qty", "entry_price", "exit_price", "net_pnl", "exit_reason"]
    table(res.only_a, simple, f"Trades only in {a}")
    table(res.only_b, simple, f"Trades only in {b}")
    return "\n".join(L)


def python_trades(strategy: str, market: str, start: str, end: str, source: str = "databento",
                  params: dict | None = None, store_root=None) -> pd.DataFrame:
    """Run the Python backtest for one strategy/market/date range with the params in config/strategies.yaml."""
    from data import store
    from data.synthetic import resample_bars
    from research.backtest.bars import Bars
    from research.backtest.engine import EngineConfig, run_backtest
    from research.strategies import build_strategy
    cfg = load_yaml("config/research.yaml")
    inst = load_instruments()[market]
    minutes = int(cfg["data"]["bar_minutes"])
    df = store.load_bars(source, market, start=start, end=end, root=store_root)[["open", "high", "low", "close", "volume"]]
    bars = Bars.from_df(resample_bars(df, minutes), inst, bar_minutes=minutes)
    p = params or load_yaml("config/strategies.yaml")["strategies"][strategy]["params"]
    e = cfg["engine"]
    eng = EngineConfig(flatten_time=e.get("flatten_time"), hold_overnight=bool(e.get("hold_overnight", False)))
    return run_backtest(bars, build_strategy(strategy, p, inst), load_costs(market), eng).trades


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Compare a NinjaTrader trades export with the Python backtest")
    ap.add_argument("--nt", required=True, help="NinjaTrader trades export (CSV)")
    ap.add_argument("--strategy", required=True)
    ap.add_argument("--market", required=True)
    ap.add_argument("--start", required=True)
    ap.add_argument("--end", required=True)
    ap.add_argument("--tz", default="America/Chicago", help="time zone NinjaTrader displays")
    ap.add_argument("--data-source", default="databento")
    ap.add_argument("--time-tolerance", type=float, default=90.0)
    ap.add_argument("--price-tolerance-ticks", type=float, default=1.0)
    ap.add_argument("--out", default="reports/parity.md")
    args = ap.parse_args(argv)
    inst = load_instruments()[args.market]
    nt = schema.normalize(nt_import.read_nt_trades(Path(args.nt), tz=args.tz), source="nt_analyzer")
    nt = nt[(nt["entry_time"] >= pd.Timestamp(args.start, tz="UTC")) & (nt["entry_time"] < pd.Timestamp(args.end, tz="UTC"))]
    try:
        py = schema.normalize(python_trades(args.strategy, args.market, args.start, args.end, args.data_source), "backtest")
    except FileNotFoundError as e:
        print(f"BLOCKED: {e}. Pull the data first (docs/CONNOR_TODO.md).")
        return 2
    res = compare_trades(nt, py, inst.tick_size, Tolerance(args.time_tolerance, args.time_tolerance, args.price_tolerance_ticks))
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(to_markdown(res, f"Parity: {args.strategy} on {args.market}, {args.start} to {args.end}"), encoding="utf-8")
    print(f"{'MATCH' if res.ok else 'MISMATCH'}: {res.summary}  -> {out}")
    return 0 if res.ok else 1


if __name__ == "__main__":
    sys.exit(main())
