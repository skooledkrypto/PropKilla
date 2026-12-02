"""Phase 1 feasibility screen: can ONE contract of each TradeDay-permitted product be traded inside the
FastPass 50K drawdown, and are trading costs small next to a normal day's range?

    uv run python -m research.feasibility --estimate      # free cost estimate, nothing downloaded
    uv run python -m research.feasibility --download      # buy daily bars (through the spend guard), then report
    uv run python -m research.feasibility                 # report from the local store only

Data: Databento daily bars (ohlcv-1d) for the volume-ranked front contract (continuous symbol ROOT.v.0), which
costs about 1.5 cents per product for 5 years. Buying every contract month would cost about $15.
Daily bars are cut at midnight UTC, not at the session close, so a "day" here is a 24-hour window. That is
close enough for sizing a market; it is not used for any strategy test.

The pass rules below were fixed before any data was downloaded (see RULES). Nothing here tests a strategy.
"""
from __future__ import annotations

import argparse
import sys

import numpy as np
import pandas as pd

from config.loader import ROOT, load_firm
from data import spend, store
from data.databento_loader import DATASET, MissingKeyError, get_client

SCHEMA = "ohlcv-1d"
KIND = "contracts-ohlcv-1d"
START, END = "2021-12-01", "2026-12-01"
FIRM = "config/firms/tradeday_fastpass_50k_eod.yaml"

# TradeDay permitted products (help centre "permitted products" article, read 2026-12-01).
# symbol: (name, group, tick size, dollars per 1.00 of price, is_micro)
PRODUCTS = {
    "MES": ("Micro E-mini S&P 500", "Equity index", 0.25, 5, True),
    "MNQ": ("Micro E-mini Nasdaq-100", "Equity index", 0.25, 2, True),
    "M2K": ("Micro E-mini Russell 2000", "Equity index", 0.10, 5, True),
    "MYM": ("Micro E-mini Dow", "Equity index", 1.0, 0.5, True),
    "M6E": ("Micro EUR/USD", "FX", 0.0001, 12500, True),
    "MCL": ("Micro WTI Crude Oil", "Energy", 0.01, 100, True),
    "MGC": ("Micro Gold", "Metals", 0.10, 10, True),
    "SIL": ("Micro Silver (1,000 oz)", "Metals", 0.005, 1000, True),
    "ES": ("E-mini S&P 500", "Equity index", 0.25, 50, False),
    "NQ": ("E-mini Nasdaq-100", "Equity index", 0.25, 20, False),
    "RTY": ("E-mini Russell 2000", "Equity index", 0.10, 50, False),
    "YM": ("E-mini Dow", "Equity index", 1.0, 5, False),
    "NKD": ("Nikkei 225 (USD)", "Equity index", 5.0, 5, False),
    "6A": ("Australian Dollar", "FX", 0.00005, 100000, False),
    "6B": ("British Pound", "FX", 0.0001, 62500, False),
    "6C": ("Canadian Dollar", "FX", 0.00005, 100000, False),
    "6E": ("Euro FX", "FX", 0.00005, 125000, False),
    "6J": ("Japanese Yen", "FX", 0.0000005, 12500000, False),
    "6S": ("Swiss Franc", "FX", 0.00005, 125000, False),
    "6N": ("New Zealand Dollar", "FX", 0.00005, 100000, False),
    "ZT": ("2-Year T-Note", "Bonds", 0.00390625, 2000, False),
    "ZF": ("5-Year T-Note", "Bonds", 0.0078125, 1000, False),
    "ZN": ("10-Year T-Note", "Bonds", 0.015625, 1000, False),
    "TN": ("Ultra 10-Year T-Note", "Bonds", 0.015625, 1000, False),
    "ZB": ("30-Year T-Bond", "Bonds", 0.03125, 1000, False),
    "UB": ("Ultra T-Bond", "Bonds", 0.03125, 1000, False),
    "CL": ("WTI Crude Oil", "Energy", 0.01, 1000, False),
    "QM": ("E-mini Crude Oil", "Energy", 0.025, 500, False),
    "NG": ("Natural Gas", "Energy", 0.001, 10000, False),
    "QG": ("E-mini Natural Gas", "Energy", 0.005, 2500, False),
    "GC": ("Gold", "Metals", 0.10, 100, False),
    "SI": ("Silver", "Metals", 0.005, 5000, False),
    "HG": ("Copper", "Metals", 0.0005, 25000, False),
    "PL": ("Platinum", "Metals", 0.10, 50, False),
    "HE": ("Lean Hogs", "Agricultural", 0.025, 400, False),
    "LE": ("Live Cattle", "Agricultural", 0.025, 400, False),
    "ZS": ("Soybeans", "Agricultural", 0.25, 50, False),
    "ZC": ("Corn", "Agricultural", 0.25, 50, False),
    "ZW": ("Wheat", "Agricultural", 0.25, 50, False),
    "ZL": ("Soybean Oil", "Agricultural", 0.01, 600, False),
    "ZM": ("Soybean Meal", "Agricultural", 0.10, 100, False),
}

# Pass rules, fixed before the download. A product passes only if all three hold on the last 2 years.
RULES = {
    "window_days": 504,              # last 2 years of trading days decide; 5-year numbers are shown for context
    "adr_window": 20,                # "average daily range" = mean range of the previous 20 days
    "risk_share_of_drawdown": 0.25,  # Connor: a 1-ADR loss on 1 contract should not use more than 25% of the drawdown
    "max_share_of_days_over": 0.20,  # ... on more than 20% of days
    "max_cost_pct_of_range": 5.0,    # commission + slippage, as % of the median daily range
    "min_median_volume": 10000,      # front-contract contracts per day, so 1 tick of slippage is believable
}
# Cost assumptions (TradeDay publishes no commission schedule; these are placeholders, see config/costs.yaml)
COMMISSION_RT = {True: 1.50, False: 5.00}      # micro / full-size, USD per round turn
SLIPPAGE_TICKS_RT = 2                          # 1 tick per side


def estimate(client, symbols) -> dict[str, float]:
    return {s: float(client.metadata.get_cost(dataset=DATASET, symbols=[f"{s}.v.0"], schema=SCHEMA,
                                              stype_in="continuous", start=START, end=END)) for s in symbols}


def normalize_daily(df: pd.DataFrame) -> pd.DataFrame:
    """Front-contract daily bars. 'symbol' holds the instrument id, so a change marks a roll."""
    out = df[["open", "high", "low", "close", "volume"]].copy()
    out.insert(0, "symbol", df["instrument_id"].astype(str).to_numpy())
    idx = pd.DatetimeIndex(df.index)
    out.index = idx.tz_localize("UTC") if idx.tz is None else idx.tz_convert("UTC")
    out.index.name = "ts"
    return out.sort_index(kind="stable")


def download(client, log=print, skip=()) -> None:
    limits, entries = spend.load_limits(), spend.read_ledger()
    todo = [s for s in PRODUCTS if s not in skip and spend.missing_ranges(entries, s, SCHEMA, START, END) == [(START, END)]]
    costs = estimate(client, todo)
    total = sum(costs.values())
    log(f"  daily bars for {len(todo)} products, {START} to {END}: estimated ${total:.2f}")
    if not todo:
        return
    spend.check(total, entries, limits, None)      # whole batch must be under the ask-first limit and the ceiling
    for s in todo:
        try:
            raw = normalize_daily(client.timeseries.get_range(dataset=DATASET, symbols=[f"{s}.v.0"], schema=SCHEMA,
                                                              stype_in="continuous", start=START, end=END).to_df())
        except Exception as e:                      # one bad symbol must not stop the screen
            log(f"  {s}: download failed ({type(e).__name__}: {e}); skipped")
            continue
        spend.record({"symbol": s, "schema": SCHEMA, "start": START, "end": END, "rows": int(len(raw)),
                      "cost_usd": costs[s], "note": "feasibility screen, front contract only"}, limits=limits)
        if len(raw):
            store.save_bars(raw, "databento", s, kind=KIND)
        log(f"  bought {s}: {len(raw):,} rows, ${costs[s]:.4f}")


def front_daily(raw: pd.DataFrame) -> pd.DataFrame:
    """One row per day: the contract with the most volume that day."""
    df = raw[raw["volume"] > 0].copy()
    df["date"] = df.index.normalize()
    df = df.sort_values(["date", "volume"]).groupby("date").tail(1).set_index("date").sort_index()
    return df


def analyse(sym: str, drawdown: float) -> dict | None:
    if not store.has_bars("databento", sym, kind=KIND):
        return None
    name, group, tick, mult, micro = PRODUCTS[sym]
    d = front_daily(store.load_bars("databento", sym, kind=KIND))
    if len(d) < 300:
        return None
    rng = (d["high"] - d["low"]) * mult
    same = d["symbol"] == d["symbol"].shift(1)
    chg = ((d["close"] - d["close"].shift(1)) * mult).where(same)
    adr = rng.rolling(RULES["adr_window"]).mean().shift(1)     # known before the day starts
    cost = COMMISSION_RT[micro] + SLIPPAGE_TICKS_RT * tick * mult
    w = RULES["window_days"]
    limit = RULES["risk_share_of_drawdown"] * drawdown

    def block(r, a, c, v):
        return {"median_range": float(r.median()), "mean_range": float(r.mean()), "p95_range": float(r.quantile(0.95)),
                "p99_range": float(r.quantile(0.99)), "max_range": float(r.max()),
                "worst_close_move": float(c.abs().max()), "share_over": float((a.dropna() > limit).mean()),
                "cost_pct": 100 * cost / float(r.median()), "median_volume": float(v.median()), "days": int(len(r))}
    recent = block(rng.iloc[-w:], adr.iloc[-w:], chg.iloc[-w:], d["volume"].iloc[-w:])
    full = block(rng, adr, chg, d["volume"])
    fails = []
    if recent["share_over"] > RULES["max_share_of_days_over"]:
        fails.append("too big for the drawdown")
    if recent["cost_pct"] > RULES["max_cost_pct_of_range"]:
        fails.append("costs too large")
    if recent["median_volume"] < RULES["min_median_volume"]:
        fails.append("too thin")
    return {"symbol": sym, "name": name, "group": group, "micro": micro, "cost": cost, "last_price": float(d["close"].iloc[-1]),
            "recent": recent, "full": full, "fails": fails, "passed": not fails}


def _usd(x) -> str:
    return f"${x:,.0f}"


def write_doc(rows: list[dict], missing: list[str], drawdown: float, path=ROOT / "docs" / "FEASIBILITY.md") -> None:
    limit = RULES["risk_share_of_drawdown"] * drawdown
    passed = [r for r in rows if r["passed"]]
    failed = [r for r in rows if not r["passed"]]
    L = ["# FEASIBILITY SCREEN (Phase 1)", "",
         "Written by `research/feasibility.py`. Question: can **one contract** of each TradeDay-permitted product be "
         f"traded inside the FastPass 50K drawdown (${drawdown:,.0f}), and are costs small next to a normal day's range?",
         "", f"Data: Databento daily bars, {START} to {END}, most active contract each day. A day is a 24-hour UTC window, "
         "not the exchange session. No strategy was tested here.", "",
         "## Result", "",
         f"**{len(passed)} of {len(rows)} products pass:** " + (", ".join(r["symbol"] for r in passed) or "none") + ".", "",
         "## Pass rules (fixed before the download)", "",
         f"Judged on the last {RULES['window_days']} trading days (about 2 years). A product passes only if all three hold:", "",
         f"1. **Size:** the average daily range of one contract (previous {RULES['adr_window']} days) is above "
         f"{_usd(limit)} (25% of the drawdown) on no more than {RULES['max_share_of_days_over']:.0%} of days.",
         f"2. **Costs:** commission plus slippage for one round turn is at most {RULES['max_cost_pct_of_range']:.0f}% of the "
         "median daily range.",
         f"3. **Liquidity:** the most active contract trades at least {RULES['min_median_volume']:,} contracts on a median day.",
         "", f"Cost assumptions (placeholders; TradeDay publishes no commission schedule): ${COMMISSION_RT[True]:.2f} per round "
         f"turn for micros, ${COMMISSION_RT[False]:.2f} for full-size contracts, plus 1 tick of slippage per side.", ""]

    def table(rs, with_reason):
        head = "| Product | Name | Median day range | Worst 1% of days | Biggest day | Days a 1-range loss tops $" \
               f"{limit:,.0f} | Costs per trade | Costs as % of range | Median volume |"
        sep = "|---|---|---|---|---|---|---|---|---|"
        if with_reason:
            head, sep = head + " Fails on |", sep + "---|"
        out = [head, sep]
        for r in rs:
            x = r["recent"]
            line = (f"| {r['symbol']} | {r['name']} | {_usd(x['median_range'])} | {_usd(x['p99_range'])} | "
                    f"{_usd(x['max_range'])} | {x['share_over']:.0%} | ${r['cost']:.2f} | {x['cost_pct']:.1f}% | "
                    f"{x['median_volume']:,.0f} |")
            out.append(line + (f" {'; '.join(r['fails'])} |" if with_reason else ""))
        return out

    L += ["## Products that pass (last 2 years, 1 contract)", ""] + (table(passed, False) if passed else ["None."]) + [""]
    L += ["## Products that fail", ""] + (table(failed, True) if failed else ["None."]) + [""]
    L += ["## Five-year context (all products)", "",
          "| Product | Group | Median day range | Worst 1% of days | Biggest day | Biggest close-to-close move | "
          f"Days a 1-range loss tops ${limit:,.0f} | Trading days |", "|---|---|---|---|---|---|---|---|"]
    for r in rows:
        x = r["full"]
        L.append(f"| {r['symbol']} | {r['group']} | {_usd(x['median_range'])} | {_usd(x['p99_range'])} | "
                 f"{_usd(x['max_range'])} | {_usd(x['worst_close_move'])} | {x['share_over']:.0%} | {x['days']} |")
    if missing:
        L += ["", "## No data", "", "No usable daily bars for: " + ", ".join(missing) + "."]
    L += ["", "## Limits", "",
          "- A full day's range is a ceiling on a 1-contract intraday loss without a stop, not the expected loss. "
          "Strategies use stops far smaller than a day's range.",
          "- The cost column uses placeholder commissions. If TradeDay's real commissions are higher, the costs test "
          "tightens.",
          "- Passing here says a market is tradable at 1 contract. It says nothing about whether any strategy has an edge.",
          ""]
    path.write_text("\n".join(L), encoding="utf-8")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--estimate", action="store_true")
    ap.add_argument("--download", action="store_true")
    ap.add_argument("--skip", nargs="*", default=[], help="products to leave out of the download")
    args = ap.parse_args(argv)
    if args.estimate or args.download:
        try:
            client = get_client()
        except MissingKeyError as e:
            print(f"BLOCKED: {e}")
            return 2
        if args.estimate:
            c = estimate(client, list(PRODUCTS))
            print(f"  estimated total for {len(c)} products of daily bars: ${sum(c.values()):.4f} "
                  f"(largest: {max(c, key=c.get)} ${max(c.values()):.4f}); nothing downloaded")
            return 0
        try:
            download(client, skip=args.skip)
        except spend.SpendLimitError as e:
            print(str(e))
            return 3
    drawdown = load_firm(FIRM).evaluation.max_drawdown
    rows, missing = [], []
    for s in PRODUCTS:
        r = analyse(s, drawdown)
        (rows.append(r) if r else missing.append(s))
    write_doc(rows, missing, drawdown)
    for r in rows:
        x = r["recent"]
        print(f"  {r['symbol']:<4} {'PASS' if r['passed'] else 'fail'}  median ${x['median_range']:>8,.0f}  "
              f"over {x['share_over']:>4.0%}  cost {x['cost_pct']:>5.1f}%  vol {x['median_volume']:>10,.0f}  "
              f"last {r['last_price']:.5g}  {'; '.join(r['fails'])}")
    print(f"  no data: {missing}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
