"""Order-flow features per 1-minute bar (Round 3, Track B pipeline).

Input: Databento `trades` or `tbbo` records (index ts_recv, columns ts_event, side, price, size and, for tbbo,
bid_px_00 / ask_px_00 / bid_sz_00 / ask_sz_00 = the best bid and ask immediately BEFORE the trade).
Side convention (Databento docs): B = the aggressor was a buyer, A = the aggressor was a seller, N = no side.

CAUSALITY. A feature on bar t (bar open time t, close t + 1 minute) uses only records KNOWN before the close:
a record is known at max(ts_event, ts_recv). A print whose receive time falls after the minute boundary is
counted in the next bar, where a live system would first see it. Large-trade thresholds come from earlier
trading days only. tests/test_orderflow.py removes all later ticks and checks that nothing changes.

LIVE BOT. These features are research-only. Live, the same numbers must be computed inside NinjaTrader from its
own tick feed (docs/ORDER_FLOW_NINJASCRIPT.md), because TradeDay forbids trading from an external data feed.

Reference patterns read (no code copied): Databento's microprice and book-imbalance examples, NautilusTrader's
book-imbalance indicator, greysun/Orderflow (cumulative delta, big-print filter, same-order aggregation).
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from config.loader import Instrument
from data import calendar as cal
from research.backtest.bars import SESSION_OPEN_MINUTE, session_minute

BAR = pd.Timedelta(minutes=1)
COUNT_COLS = ["buy_vol", "sell_vol", "none_vol", "buy_n", "sell_n", "large_buy_vol", "large_sell_vol", "large_buy_n",
              "large_sell_n", "late_n"]
QUOTE_COLS = ["book_imb_last", "book_imb_mean", "micro_dev_last", "micro_dev_mean", "spread_ticks_last", "spread_ticks_mean",
              "bid_sz_last", "ask_sz_last", "quote_n"]
MAX_SPREAD_TICKS = 20          # a wider or crossed quote is treated as bad data and left out of the quote features


def known_time(ticks: pd.DataFrame) -> pd.DatetimeIndex:
    """When each record is known to a listener: the later of the exchange time and the receive time."""
    recv = pd.DatetimeIndex(ticks.index).as_unit("ns")
    ev = pd.DatetimeIndex(ticks["ts_event"]).as_unit("ns")
    if recv.tz is None:
        recv, ev = recv.tz_localize("UTC"), ev.tz_localize("UTC")
    return pd.to_datetime(np.maximum(recv.asi8, ev.asi8), utc=True)        # nanoseconds since the epoch


def aggregate_orders(ticks: pd.DataFrame, known: pd.DatetimeIndex) -> pd.DataFrame:
    """One row per aggressor order: prints with the same exchange timestamp and side are one order sweeping several
    resting orders (CME prints each fill separately). The order is known when its last print is known."""
    g = pd.DataFrame({"ts_event": ticks["ts_event"].to_numpy(), "side": ticks["side"].to_numpy(),
                      "size": ticks["size"].to_numpy(dtype=float), "known": known.asi8})
    g = g[g["side"].isin(["A", "B"])]
    o = g.groupby(["ts_event", "side"], sort=False).agg(size=("size", "sum"), known=("known", "max"), prints=("size", "count")).reset_index()
    o["known"] = pd.to_datetime(o["known"], utc=True)
    return o


def large_thresholds(orders: pd.DataFrame, q: float = 0.99, days: int = 5, min_size: float = 5.0) -> pd.Series:
    """Large-trade size threshold per trading day: the q-quantile of aggressor-order sizes over the PREVIOUS `days`
    trading days (never today), at least `min_size`. NaN until `days` earlier days exist."""
    day = cal.trading_day_ordinals(pd.DatetimeIndex(orders["known"]))
    ud = np.unique(day)
    out = {}
    for i, d in enumerate(ud):
        if i < days:
            out[int(d)] = np.nan
            continue
        prev = orders["size"].to_numpy()[(day >= ud[i - days]) & (day < d)]
        out[int(d)] = max(float(np.quantile(prev, q)), float(min_size)) if len(prev) else np.nan
    return pd.Series(out, dtype=float)


def minute_features(ticks: pd.DataFrame, inst: Instrument, large_q: float = 0.99, large_days: int = 5,
                    large_min: float = 5.0) -> pd.DataFrame:
    """Per-minute aggregation, indexed by bar OPEN time (the convention of the stored 1-minute bars)."""
    known = known_time(ticks)
    bar = known.floor("1min")
    side = ticks["side"].to_numpy()
    size = ticks["size"].to_numpy(dtype=float)
    buy, sell = side == "B", side == "A"
    late = pd.DatetimeIndex(ticks["ts_event"]).floor("1min") != bar          # exchange time in an earlier minute than the receive time
    df = pd.DataFrame({"bar": bar, "buy_vol": np.where(buy, size, 0.0), "sell_vol": np.where(sell, size, 0.0),
                       "none_vol": np.where(~buy & ~sell, size, 0.0), "buy_n": buy.astype(float), "sell_n": sell.astype(float),
                       "late_n": np.asarray(late, dtype=float)})
    out = df.groupby("bar").sum()

    # ---- large aggressor orders (threshold from earlier days only)
    orders = aggregate_orders(ticks, known)
    thr = large_thresholds(orders, large_q, large_days, large_min)
    oday = cal.trading_day_ordinals(pd.DatetimeIndex(orders["known"]))
    big = orders["size"].to_numpy() >= thr.reindex(oday).to_numpy()            # NaN threshold -> False
    lo = orders[big]
    lg = pd.DataFrame({"bar": pd.DatetimeIndex(lo["known"]).floor("1min"), "b": (lo["side"] == "B").to_numpy(), "size": lo["size"].to_numpy()})
    lg = pd.DataFrame({"large_buy_vol": lg["size"].where(lg["b"], 0.0), "large_sell_vol": lg["size"].where(~lg["b"], 0.0),
                       "large_buy_n": lg["b"].astype(float), "large_sell_n": (~lg["b"]).astype(float), "bar": lg["bar"]}).groupby("bar").sum()
    out = out.join(lg, how="left")
    out[["large_buy_vol", "large_sell_vol", "large_buy_n", "large_sell_n"]] = out[["large_buy_vol", "large_sell_vol", "large_buy_n", "large_sell_n"]].fillna(0.0)
    out["large_thr"] = thr.reindex(cal.trading_day_ordinals(out.index)).to_numpy()

    # ---- top of book just before each trade (tbbo only)
    if {"bid_px_00", "ask_px_00", "bid_sz_00", "ask_sz_00"} <= set(ticks.columns):
        bid, ask = ticks["bid_px_00"].to_numpy(dtype=float), ticks["ask_px_00"].to_numpy(dtype=float)
        bs, as_ = ticks["bid_sz_00"].to_numpy(dtype=float), ticks["ask_sz_00"].to_numpy(dtype=float)
        spr = (ask - bid) / inst.tick_size
        ok = np.isfinite(bid) & np.isfinite(ask) & (spr > 0) & (spr <= MAX_SPREAD_TICKS) & (bs + as_ > 0)
        with np.errstate(invalid="ignore", divide="ignore"):
            imb = (bs - as_) / (bs + as_)
            micro = (bs * ask + as_ * bid) / (bs + as_)
            dev = (micro - (bid + ask) / 2.0) / inst.tick_size
        qd = pd.DataFrame({"bar": bar[ok], "imb": imb[ok], "dev": dev[ok], "spr": spr[ok], "bs": bs[ok], "as": as_[ok]})
        g = qd.groupby("bar")
        q = pd.DataFrame({"book_imb_last": g["imb"].last(), "book_imb_mean": g["imb"].mean(), "micro_dev_last": g["dev"].last(),
                          "micro_dev_mean": g["dev"].mean(), "spread_ticks_last": g["spr"].last(), "spread_ticks_mean": g["spr"].mean(),
                          "bid_sz_last": g["bs"].last(), "ask_sz_last": g["as"].last(), "quote_n": g["imb"].count().astype(float)})
        out = out.join(q, how="left")
        out["quote_n"] = out["quote_n"].fillna(0.0)
    return out


def join_bars(bars: pd.DataFrame, feat: pd.DataFrame, inst: Instrument) -> pd.DataFrame:
    """Order-flow features aligned to the stored 1-minute bars, plus the derived columns:
    volume, delta, delta_ratio, n_trades, count_imb, large_delta, cum_delta (resets at the 17:00 CT session open)
    and cum_delta_rth (resets at the regular-session open; NaN outside it). A bar with no ticks gets zeros."""
    f = feat.reindex(bars.index)
    for c in COUNT_COLS:
        f[c] = f[c].fillna(0.0)
    if "quote_n" in f.columns:
        f["quote_n"] = f["quote_n"].fillna(0.0)
    f["of_volume"] = f["buy_vol"] + f["sell_vol"] + f["none_vol"]
    f["delta"] = f["buy_vol"] - f["sell_vol"]
    f["n_trades"] = f["buy_n"] + f["sell_n"]
    with np.errstate(invalid="ignore", divide="ignore"):
        f["delta_ratio"] = np.where(f["buy_vol"] + f["sell_vol"] > 0, f["delta"] / (f["buy_vol"] + f["sell_vol"]), 0.0)
        f["count_imb"] = np.where(f["n_trades"] > 0, (f["buy_n"] - f["sell_n"]) / f["n_trades"], 0.0)
    f["large_delta"] = f["large_buy_vol"] - f["large_sell_vol"]
    day = cal.trading_day_ordinals(bars.index)
    smin = (cal.minute_of_day_ct(bars.index) - SESSION_OPEN_MINUTE) % 1440
    rth = (smin >= session_minute(inst.rth_start)) & (smin < session_minute(inst.rth_end))
    f["cum_delta"] = f["delta"].groupby(day).cumsum()
    f["cum_delta_rth"] = np.where(rth, f["delta"].where(rth, 0.0).groupby(day).cumsum(), np.nan)
    f["bar_volume"] = bars["volume"].to_numpy(dtype=float)
    return f


def volume_check(joined: pd.DataFrame) -> dict:
    """How well the tick volume agrees with the stored bars' volume (they come from different roll rules and time
    stamps, so a small mismatch is expected; a large one means the two series are different contracts)."""
    a, b = joined["of_volume"].to_numpy(), joined["bar_volume"].to_numpy()
    day = cal.trading_day_ordinals(joined.index)
    d = pd.DataFrame({"day": day, "a": a, "b": b, "eq": a == b}).groupby("day").agg(a=("a", "sum"), b=("b", "sum"), eq=("eq", "mean"))
    with np.errstate(invalid="ignore", divide="ignore"):
        ratio = d["a"] / d["b"]
    bad = d.index[(ratio < 0.9) | (ratio > 1.1) | ~np.isfinite(ratio)]
    return {"bars": int(len(joined)), "bars_equal_volume": float((a == b).mean()), "tick_volume": float(a.sum()), "bar_volume": float(b.sum()),
            "days": int(len(d)), "days_within_10pct": int(len(d) - len(bad)), "mismatch_days": [int(x) for x in bad]}


# ============================================================================ draft signals: FREQUENCY ONLY
def draft_signals(bars, joined: pd.DataFrame) -> dict[str, tuple[np.ndarray, np.ndarray]]:
    """The draft order-flow setups (docs/ORDER_FLOW_IDEA_BANK_DRAFT.md) as (long, short) boolean arrays on `bars`.
    Used ONLY to count how often they fire. No trade is simulated and no price outcome is read."""
    from research import compose as cp
    ctx = cp.get_ctx(bars)
    c, day, m = bars.close, bars.day, ctx.m
    f = joined
    roll = lambda col, n: f[col].rolling(n, min_periods=n).sum().to_numpy()
    d1, d5 = f["delta"].to_numpy(), roll("delta", 5)
    with np.errstate(invalid="ignore", divide="ignore"):
        v5 = roll("buy_vol", 5) + roll("sell_vol", 5)
        dr5 = np.where(v5 > 0, d5 / v5, 0.0)
        v3 = roll("buy_vol", 3) + roll("sell_vol", 3)
        dr3 = np.where(v3 > 0, roll("delta", 3) / v3, 0.0)
    cd = f["cum_delta_rth"].to_numpy()
    same = cp._prev(day) == day
    out = {}
    with np.errstate(invalid="ignore"):
        # 1. delta divergence: a new session high whose session delta is below the delta at the previous new high
        new_hi = same & ctx.rth & (m >= 30) & (c > cp._prev(ctx.run_hi)) & np.isfinite(cp._prev(ctx.run_hi))
        new_lo = same & ctx.rth & (m >= 30) & (c < cp._prev(ctx.run_lo)) & np.isfinite(cp._prev(ctx.run_lo))
        at_hi = pd.Series(np.where(new_hi, cd, np.nan)).groupby(day).ffill().groupby(day).shift(1).to_numpy()
        at_lo = pd.Series(np.where(new_lo, cd, np.nan)).groupby(day).ffill().groupby(day).shift(1).to_numpy()
        out["delta_divergence"] = (new_lo & (cd > at_lo), new_hi & (cd < at_hi))
        # 2. absorption: one-sided 5-minute delta (top decile of the previous 5 sessions) and price did not move with it
        a5 = pd.Series(np.where(ctx.rth, np.abs(d5), np.nan))
        thr = a5.rolling(5 * 390, min_periods=390).quantile(0.90).shift(1).to_numpy()
        ch5 = c - cp._lag(c, 5)
        at = ctx.rth & (m >= 5) & (m % 5 == 4)
        out["absorption"] = (at & (d5 <= -thr) & (ch5 >= 0), at & (d5 >= thr) & (ch5 <= 0))
        # 3. imbalance at a key level: within 0.03 ADR of the prior day's low / high with aggressive flow against the level
        near_lo = ctx.rth & (np.abs(bars.low - ctx.prev_low) <= 0.03 * ctx.adr)
        near_hi = ctx.rth & (np.abs(bars.high - ctx.prev_high) <= 0.03 * ctx.adr)
        out["level_imbalance"] = (near_lo & (dr3 >= 0.30), near_hi & (dr3 <= -0.30))
        # 4. aggressive-flow breakout: the first close beyond the range of the previous 30 minutes, with 5-minute delta
        #    and large trades behind it
        hi30 = pd.Series(bars.high).rolling(30).max().shift(1).to_numpy()
        lo30 = pd.Series(bars.low).rolling(30).min().shift(1).to_numpy()
        up, dn = ctx.rth & (m >= 30) & (c > hi30), ctx.rth & (m >= 30) & (c < lo30)
        l5 = roll("large_delta", 5)
        out["flow_breakout"] = (up & ~cp._prev(up) & (dr5 >= 0.20) & (l5 > 0), dn & ~cp._prev(dn) & (dr5 <= -0.20) & (l5 < 0))
        # 5. book pressure (tbbo only): mean top-of-book imbalance over 5 minutes and the microprice lean the same way
        if "book_imb_mean" in f.columns:
            bi = f["book_imb_mean"].rolling(5, min_periods=5).mean().to_numpy()
            md = f["micro_dev_mean"].rolling(5, min_periods=5).mean().to_numpy()
            out["book_pressure"] = (at & (bi >= 0.15) & (md > 0), at & (bi <= -0.15) & (md < 0))
    ok = ctx.rth & np.isfinite(ctx.adr) & (m < ctx.session_len - 20)
    return {k: (np.asarray(a, bool) & ok, np.asarray(b, bool) & ok) for k, (a, b) in out.items()}


def signal_frequency(bars, signals: dict, days: np.ndarray, max_per_day: int = 3) -> dict:
    """Signals per regular-session day, as an upper bound on trades: min(signal bars that day, max_per_day)."""
    out = {}
    for name, (lg, sh) in signals.items():
        any_ = lg | sh
        d = bars.day[any_]
        d = d[np.isin(d, days)]
        _, cnt = np.unique(d, return_counts=True)
        out[name] = {"signal_bars_per_day": float(len(d) / max(len(days), 1)), "days_with_signal": float(len(cnt) / max(len(days), 1)),
                     "trades_per_day_cap3": float(np.minimum(cnt, max_per_day).sum() / max(len(days), 1)),
                     "trades_per_day_cap1": float(len(cnt) / max(len(days), 1)),
                     "long_share": float(lg[any_].mean()) if any_.any() else None}
    return out
