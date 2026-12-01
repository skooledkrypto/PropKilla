"""Live-vs-backtest comparison report.

Takes the journal's live (or sim) trades and the backtest's trades for the same period and answers:
  * did the bot take the trades the backtest says it should have?
  * what did real fills cost compared with the assumed slippage?
  * is the gap between live and backtest P&L explained by slippage, by missed/extra trades, or by something else?

    uv run python -m journal.compare --live-source nt_sim --strategy orb --market MNQ --start 2026-01-05 --end 2026-02-01
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

from config.loader import load_costs, load_instruments
from journal import parity, schema


def build_report(live: pd.DataFrame, backtest: pd.DataFrame, tick_size: float, tick_value: float,
                 assumed_slippage_ticks_per_side: float, tol: parity.Tolerance = parity.Tolerance(),
                 title: str = "Live vs backtest") -> tuple[str, dict]:
    res = parity.compare_trades(live, backtest, tick_size, tol, labels=("live", "backtest"))
    s = res.summary
    m = res.matched
    gap = s["net_a"] - s["net_b"]
    # the backtest already charges the assumed slippage, so "slip" here is live fills vs backtest fills
    slip_cost = 0.0
    if len(m):
        slip_cost = float(((m["entry_slip_ticks"] + m["exit_slip_ticks"]) * tick_value * m["qty_a"]).sum())
    missed = float(res.only_b["net_pnl"].sum()) if len(res.only_b) else 0.0     # backtest trades the bot did not take
    extra = float(res.only_a["net_pnl"].sum()) if len(res.only_a) else 0.0      # live trades the backtest does not have
    unexplained = gap - (-slip_cost) - extra + missed
    stats = {**s, "pnl_gap": gap, "slippage_cost_vs_backtest": slip_cost, "missed_trades_pnl": missed,
             "extra_trades_pnl": extra, "unexplained": unexplained,
             "assumed_slippage_ticks_per_side": assumed_slippage_ticks_per_side}

    def daily(df):
        return df.groupby("trading_day")["net_pnl"].agg(["count", "sum"]) if len(df) else pd.DataFrame(columns=["count", "sum"])
    dl, db = daily(live), daily(backtest)
    days = sorted(set(dl.index) | set(db.index))

    L = [f"# {title}", "",
         "| | Live | Backtest |", "|---|---|---|",
         f"| Trades | {s['trades_a']} | {s['trades_b']} |",
         f"| Net P&L | {s['net_a']:,.2f} | {s['net_b']:,.2f} |",
         f"| Win rate | {_wr(live)} | {_wr(backtest)} |",
         f"| Average trade | {_avg(live)} | {_avg(backtest)} |", "",
         "## Where the gap comes from", "",
         f"- Live minus backtest: **{gap:+,.2f}**",
         f"- Fills on paired trades: live was {s['mean_entry_slip_ticks']:+.2f} ticks worse on entry and "
         f"{s['mean_exit_slip_ticks']:+.2f} on exit than the backtest's fills (the backtest already assumes "
         f"{assumed_slippage_ticks_per_side:g} tick(s) per side). Cost: {-slip_cost:+,.2f}.",
         f"- Trades in the backtest that the bot did not take: {s['only_b']} (their backtest P&L: {missed:+,.2f}).",
         f"- Trades the bot took that the backtest does not have: {s['only_a']} (their P&L: {extra:+,.2f}).",
         f"- Paired trades that break a tolerance: {s['mismatched']}.",
         f"- Unexplained remainder: {unexplained:+,.2f} (commissions and exit differences on paired trades).", ""]
    flags = []
    if s["only_a"]:
        flags.append("The bot took trades the backtest does not contain. Find out why before trusting either.")
    if s["trades_b"] and s["only_b"] / s["trades_b"] > 0.1:
        flags.append("More than 10% of backtest trades were not taken live.")
    if len(m) and s["mean_entry_slip_ticks"] + s["mean_exit_slip_ticks"] > 1.0:
        flags.append("Real fills are more than 1 tick per round turn worse than the backtest assumes: raise the slippage assumption and re-run research.")
    if flags:
        L += ["## Flags", ""] + [f"- {f}" for f in flags] + [""]
    stats["flags"] = flags
    L += ["## By trading day", "", "| Day | Live trades | Live net | Backtest trades | Backtest net | Gap |", "|---|---|---|---|---|---|"]
    for d in days:
        lc, ls = (int(dl.at[d, "count"]), float(dl.at[d, "sum"])) if d in dl.index else (0, 0.0)
        bc, bs = (int(db.at[d, "count"]), float(db.at[d, "sum"])) if d in db.index else (0, 0.0)
        L.append(f"| {pd.Timestamp.fromordinal(int(d)).date()} | {lc} | {ls:,.2f} | {bc} | {bs:,.2f} | {ls - bs:+,.2f} |")
    L += ["", parity.to_markdown(res, "Trade-by-trade differences").split("\n", 2)[2]]
    return "\n".join(L), stats


def _wr(df):
    return f"{(df['net_pnl'] > 0).mean():.0%}" if len(df) else "n/a"


def _avg(df):
    return f"{df['net_pnl'].mean():,.2f}" if len(df) else "n/a"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Live-vs-backtest comparison report")
    ap.add_argument("--live-source", default="nt_live", choices=["nt_live", "nt_sim", "nt_analyzer"])
    ap.add_argument("--strategy", required=True)
    ap.add_argument("--market", required=True)
    ap.add_argument("--start", required=True)
    ap.add_argument("--end", required=True)
    ap.add_argument("--data-source", default="databento")
    ap.add_argument("--out", default="reports/live_vs_backtest.md")
    args = ap.parse_args(argv)
    inst = load_instruments()[args.market]
    live = schema.load_trades(args.live_source, start=args.start, end=args.end)
    live = live[live["instrument"] == args.market]
    if not len(live):
        print(f"No '{args.live_source}' trades for {args.market} in the journal for that period. Import an export first: "
              f"uv run python -m journal.nt_import <file> --source {args.live_source}")
        return 2
    try:
        bt = schema.normalize(parity.python_trades(args.strategy, args.market, args.start, args.end, args.data_source), "backtest")
    except FileNotFoundError as e:
        print(f"BLOCKED: {e}. Pull the data first (docs/CONNOR_TODO.md).")
        return 2
    text, stats = build_report(live, bt, inst.tick_size, inst.tick_value, load_costs(args.market).slippage_ticks_per_side,
                               title=f"Live vs backtest: {args.strategy} on {args.market}, {args.start} to {args.end}")
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8")
    print(f"gap {stats['pnl_gap']:+,.2f}; {len(stats['flags'])} flag(s) -> {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
