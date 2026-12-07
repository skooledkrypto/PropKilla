"""Order-flow pipeline (Round 3 Track B): aggregation maths on hand-made ticks, the join to bars, and a look-ahead
test (features of a bar never change when later ticks are removed). Plus the pilot spend cap."""
from datetime import date

import numpy as np
import pandas as pd
import pytest

from config.loader import load_instruments
from data import orderflow_loader as ol
from data import spend
from data.synthetic import generate_bars
from research import orderflow as of
from research.backtest.bars import Bars

INST = load_instruments()["M2K"]          # tick 0.10
T0 = pd.Timestamp("2024-03-05 15:00:00", tz="UTC")       # 09:00 CT, inside the regular session


def _ticks(rows):
    """rows: (seconds after T0, side, size, price, bid, ask, bid_sz, ask_sz[, receive delay in seconds])"""
    ev = [T0 + pd.Timedelta(seconds=r[0]) for r in rows]
    recv = [e + pd.Timedelta(seconds=(r[8] if len(r) > 8 else 0.001)) for e, r in zip(ev, rows)]
    return pd.DataFrame({"ts_event": ev, "side": [r[1] for r in rows], "size": [r[2] for r in rows], "price": [r[3] for r in rows],
                         "bid_px_00": [r[4] for r in rows], "ask_px_00": [r[5] for r in rows], "bid_sz_00": [r[6] for r in rows],
                         "ask_sz_00": [r[7] for r in rows]}, index=pd.DatetimeIndex(recv, name="ts_recv"))


def test_minute_aggregation_delta_counts_and_quotes():
    t = _ticks([(1, "B", 3, 100.1, 100.0, 100.1, 6, 2), (2, "A", 1, 100.0, 100.0, 100.1, 6, 2), (30, "B", 2, 100.1, 100.0, 100.1, 1, 3),
                (61, "A", 5, 100.0, 100.0, 100.2, 4, 4), (62, "N", 7, 100.1, 100.0, 100.2, 4, 4),
                (120, "B", 1, 100.3, 100.3, 100.2, 1, 1)])                       # crossed quote: left out of quote features
    f = of.minute_features(t, INST)
    a, b, c = f.loc[T0], f.loc[T0 + of.BAR], f.loc[T0 + 2 * of.BAR]
    assert (a["buy_vol"], a["sell_vol"], a["buy_n"], a["sell_n"], a["none_vol"]) == (5, 1, 2, 1, 0)
    assert (b["buy_vol"], b["sell_vol"], b["none_vol"]) == (0, 5, 7)
    assert a["quote_n"] == 3 and c["quote_n"] == 0 and np.isnan(c["book_imb_last"])
    assert a["book_imb_last"] == pytest.approx((1 - 3) / 4) and a["book_imb_mean"] == pytest.approx((0.5 + 0.5 - 0.5) / 3)
    # microprice of bid 100.0 x 6, ask 100.1 x 2 = (6*100.1 + 2*100.0) / 8 = 100.075: +0.25 tick above the mid
    first = of.minute_features(t.iloc[:1], INST).iloc[0]
    assert first["micro_dev_last"] == pytest.approx(0.25) and first["spread_ticks_last"] == pytest.approx(1.0)
    assert b["spread_ticks_last"] == pytest.approx(2.0) and b["book_imb_last"] == 0.0


def test_join_to_bars_derived_columns_and_cumulative_delta_resets():
    idx = pd.date_range(T0, periods=4, freq="1min")
    idx = idx.append(pd.date_range(T0 + pd.Timedelta(days=1), periods=2, freq="1min"))      # the next trading day
    bars = pd.DataFrame({"open": 100.0, "high": 100.5, "low": 99.5, "close": 100.0, "volume": [6, 12, 0, 4, 3, 1]}, index=idx)
    t = _ticks([(1, "B", 5, 100.1, 100.0, 100.1, 2, 2), (2, "A", 1, 100.0, 100.0, 100.1, 2, 2), (61, "A", 5, 100.0, 100.0, 100.1, 2, 2),
                (62, "N", 7, 100.0, 100.0, 100.1, 2, 2), (181, "B", 4, 100.1, 100.0, 100.1, 2, 2),
                (86400 + 1, "A", 3, 100.0, 100.0, 100.1, 2, 2), (86400 + 61, "B", 1, 100.1, 100.0, 100.1, 2, 2)])
    j = of.join_bars(bars, of.minute_features(t, INST), INST)
    assert j["delta"].tolist() == [4, -5, 0, 4, -3, 1]
    assert j["cum_delta"].tolist() == [4, -1, -1, 3, -3, -2]                 # resets on the new trading day
    assert j["cum_delta_rth"].tolist() == [4, -1, -1, 3, -3, -2]
    assert j["delta_ratio"].tolist()[:3] == [pytest.approx(4 / 6), -1.0, 0.0] and j["count_imb"].iloc[0] == 0.0
    assert j["of_volume"].tolist() == [6, 12, 0, 4, 3, 1] and of.volume_check(j)["bars_equal_volume"] == 1.0
    assert j["n_trades"].iloc[2] == 0 and j["quote_n"].iloc[2] == 0


def test_a_print_received_after_the_minute_boundary_counts_in_the_next_bar():
    t = _ticks([(59.9, "B", 4, 100.1, 100.0, 100.1, 2, 2, 0.3), (10, "A", 1, 100.0, 100.0, 100.1, 2, 2)]).sort_index()
    f = of.minute_features(t, INST)
    assert f.loc[T0, "buy_vol"] == 0 and f.loc[T0, "sell_vol"] == 1
    assert f.loc[T0 + of.BAR, "buy_vol"] == 4 and f.loc[T0 + of.BAR, "late_n"] == 1


def _random_ticks(n_days=9, seed=0):
    rng = np.random.default_rng(seed)
    rows = []
    for d in range(n_days):
        base = d * 86400 + (2 * 86400 if d >= 4 else 0)                   # skip a weekend
        secs = np.sort(rng.uniform(0, 3600, 600))
        for s in secs:
            side = "B" if rng.random() < 0.5 else "A"
            n_prints = 1 + int(rng.random() < 0.15) * int(rng.integers(1, 4))     # some orders sweep several resting orders
            for _ in range(n_prints):
                rows.append((base + float(s), side, int(rng.integers(1, 6)), 100.0, 100.0, 100.1, int(rng.integers(1, 9)), int(rng.integers(1, 9)),
                             float(rng.uniform(0.0002, 0.02))))
    return _ticks(rows).sort_index(kind="stable")


def test_large_trades_use_aggregated_orders_and_only_earlier_days():
    t = _random_ticks()
    known = of.known_time(t)
    orders = of.aggregate_orders(t, known)
    assert len(orders) < len(t) and orders["size"].sum() == t["size"].sum() and (orders["prints"] > 1).any()
    thr = of.large_thresholds(orders, q=0.9, days=3, min_size=2)
    assert thr.iloc[:3].isna().all() and thr.iloc[3:].notna().all()
    f = of.minute_features(t, INST, large_q=0.9, large_days=3, large_min=2)
    day = of.cal.trading_day_ordinals(f.index)
    early = np.isin(day, thr.index[:3])
    assert f.loc[early, "large_buy_n"].sum() == 0 and f.loc[~early, "large_buy_n"].sum() > 0
    # raising one earlier day's sizes changes later thresholds; changing TODAY's sizes does not change today's threshold
    t2 = t.copy()
    last_day = of.cal.trading_day_ordinals(known) == thr.index[-1]
    t2.loc[last_day, "size"] = t2.loc[last_day, "size"] * 50
    thr2 = of.large_thresholds(of.aggregate_orders(t2, of.known_time(t2)), q=0.9, days=3, min_size=2)
    assert thr2.iloc[-1] == thr.iloc[-1]


def test_features_never_use_ticks_after_the_bar_close():
    """The look-ahead test: cut the tick stream at several points; every bar that closed before the cut must have
    exactly the same features as in the full run (including large-trade flags and cumulative delta)."""
    t = _random_ticks(seed=3)
    known = of.known_time(t)
    idx = pd.date_range(t.index.min().floor("1min"), t.index.max().ceil("1min"), freq="1min")
    bars = pd.DataFrame({"open": 100.0, "high": 100.2, "low": 99.9, "close": 100.0, "volume": 0}, index=idx)
    full = of.join_bars(bars, of.minute_features(t, INST, large_q=0.9, large_days=3, large_min=2), INST)
    for frac in (0.35, 0.6, 0.85):
        cut = known[int(len(t) * frac)].floor("1min")                     # a minute boundary: bars opening before it are closed
        part_t = t[np.asarray(known < cut)]
        part_b = bars[bars.index < cut]
        part = of.join_bars(part_b, of.minute_features(part_t, INST, large_q=0.9, large_days=3, large_min=2), INST)
        pd.testing.assert_frame_equal(part, full.loc[part.index], check_exact=False, rtol=1e-12)
    assert full["large_buy_n"].sum() > 0 and full["late_n"].sum() >= 0


def test_draft_signals_are_causal_and_counted_without_prices_ahead():
    inst = load_instruments()["MES"]
    df = generate_bars(inst, date(2024, 1, 2), 40, seed=5)
    rng = np.random.default_rng(1)
    feat = pd.DataFrame({"buy_vol": rng.integers(0, 50, len(df)).astype(float), "sell_vol": rng.integers(0, 50, len(df)).astype(float)}, index=df.index)
    feat["none_vol"] = 0.0
    feat["buy_n"], feat["sell_n"], feat["late_n"] = feat["buy_vol"] / 2, feat["sell_vol"] / 2, 0.0
    feat["large_buy_vol"], feat["large_sell_vol"] = np.where(feat["buy_vol"] > 45, feat["buy_vol"], 0.0), np.where(feat["sell_vol"] > 45, feat["sell_vol"], 0.0)
    feat["large_buy_n"], feat["large_sell_n"] = (feat["large_buy_vol"] > 0).astype(float), (feat["large_sell_vol"] > 0).astype(float)
    feat["book_imb_mean"], feat["micro_dev_mean"], feat["quote_n"] = rng.uniform(-1, 1, len(df)), rng.uniform(-0.5, 0.5, len(df)), 1.0
    bars = Bars.from_df(df, inst)
    sig = of.draft_signals(bars, of.join_bars(df, feat, inst))
    days = bars.unique_days()
    cut = days[:25]
    cb = bars.slice_days(cut)
    keep = np.isin(bars.day, cut)
    sig_cut = of.draft_signals(cb, of.join_bars(df[keep], feat[keep], inst))
    for k in sig:
        assert (sig[k][0][keep] == sig_cut[k][0]).all() and (sig[k][1][keep] == sig_cut[k][1]).all(), k
    freq = of.signal_frequency(bars, sig, days)
    assert set(freq) == {"delta_divergence", "absorption", "level_imbalance", "flow_breakout", "book_pressure"}
    assert all(0 <= v["days_with_signal"] <= 1 and v["trades_per_day_cap3"] <= 3 for v in freq.values())
    assert sum(v["signal_bars_per_day"] for v in freq.values()) > 0


def test_pilot_cap_is_eight_dollars_and_counts_every_tick_purchase():
    assert ol.PILOT_CAP_USD == 8.0
    entries = [{"schema": "ohlcv-1m", "cost_usd": 50.0, "symbol": "MNQ", "start": "2021-12-01", "end": "2026-12-01"},
               {"schema": "tbbo", "cost_usd": 5.39, "symbol": "M2K", "start": "2025-08-01", "end": "2025-11-01"}]
    assert ol.pilot_spent(entries) == 5.39
    ol.check_pilot(2.60, entries)
    with pytest.raises(spend.SpendLimitError):
        ol.check_pilot(2.62, entries)
    with pytest.raises(spend.SpendLimitError):
        ol.check_pilot(8.01, [])
    real = spend.read_ledger()
    assert ol.pilot_spent(real) <= ol.PILOT_CAP_USD and spend.spent(real) <= spend.load_limits()["ceiling_usd"]
