from datetime import date

import numpy as np
import pandas as pd
import pytest

from config.loader import Costs, load_yaml
from data.synthetic import generate_bars, resample_bars
from research.backtest.bars import Bars, session_minute
from research.backtest.engine import EngineConfig, Signal, run_backtest
from research.strategies import REGISTRY, build_strategy

COSTS = Costs(commission_per_contract_round_turn=1.5, slippage_ticks_per_side=1)
FREE = Costs(commission_per_contract_round_turn=0.0, slippage_ticks_per_side=0)


class Scripted:
    """Emits the given signals at the given bar indices."""
    name = "scripted"

    def __init__(self, signals: dict, exit_at=None):
        self.signals, self.exit_at = signals, exit_at

    def prepare(self, bars):
        pass

    def candidates(self):
        return None

    def on_bar(self, i):
        return self.signals.get(i)

    def exit_signal(self, i, pos):
        return self.exit_at == i

    def on_trade_closed(self, i, pnl):
        pass


def make_bars(mnq, ohlc, start="2025-01-07 09:00", tz="America/Chicago"):
    idx = pd.date_range(start, periods=len(ohlc), freq="1min", tz=tz).tz_convert("UTC")
    df = pd.DataFrame(ohlc, columns=["open", "high", "low", "close"], index=idx)
    df["volume"] = 100
    return Bars.from_df(df, mnq)


def flat(px, n):
    return [(px, px, px, px)] * n


def test_session_minute():
    assert session_minute("17:00") == 0 and session_minute("08:30") == 930 and session_minute("15:50") == 1370


def test_entry_next_open_with_slippage_and_target(mnq):
    # signal on bar 0 close; fill at bar 1 open 100.00 + 1 tick; target 20 ticks = +5.00
    ohlc = [(100, 100, 100, 100), (100, 101, 99.5, 100.5), (100.5, 106, 100.5, 105.5), (105, 105, 105, 105)]
    bars = make_bars(mnq, ohlc)
    res = run_backtest(bars, Scripted({0: Signal(1, 1, stop_ticks=20, target_ticks=20)}), COSTS)
    t = res.trades.iloc[0]
    assert t.entry_price == 100.25 and t.exit_price == 105.25 and t.exit_reason == "target"
    assert t.gross_pnl == pytest.approx(5.0 * 2) and t.commission == 1.5 and t.net_pnl == pytest.approx(8.5)
    assert t.entry_time == bars.index[1] and t.signal_time == bars.index[0]
    assert t.mae_usd == pytest.approx((99.5 - 100.25) * 2) and t.mfe_usd == pytest.approx(10.0)
    assert t.bars_held == 2 and t.hold_seconds == 120


def test_stop_wins_when_both_touched(mnq):
    ohlc = [(100, 100, 100, 100), (100, 110, 90, 100), (100, 100, 100, 100)]
    res = run_backtest(make_bars(mnq, ohlc), Scripted({0: Signal(1, 1, stop_ticks=20, target_ticks=20)}), COSTS)
    t = res.trades.iloc[0]
    assert t.exit_reason == "stop"
    assert t.exit_price == pytest.approx(100.25 - 5.0 - 0.25)    # stop price minus one tick of slippage
    assert t.net_pnl == pytest.approx(-5.25 * 2 - 1.5)
    # worst case inside the bar: ran to (just under) the target first, then to the stop fill
    assert t.mfe_usd == pytest.approx(5.0 * 2) and t.intra_dd_usd == pytest.approx((5.0 + 5.25) * 2)


def test_gap_through_stop_fills_at_open(mnq):
    ohlc = [(100, 100, 100, 100), (100, 100.5, 99.5, 100), (90, 91, 89, 90), (90, 90, 90, 90)]
    res = run_backtest(make_bars(mnq, ohlc), Scripted({0: Signal(1, 1, stop_ticks=20, target_ticks=40)}), COSTS)
    t = res.trades.iloc[0]
    assert t.exit_reason == "stop_gap" and t.exit_price == pytest.approx(89.75)
    assert t.exit_time == make_bars(mnq, ohlc).index[2]


def test_short_side_and_limit_trade_through(mnq):
    ohlc = [(100, 100, 100, 100), (100, 100.5, 95, 96), (96, 96, 94.5, 95), (95, 95, 95, 95)]
    sig = Signal(-1, 2, stop_ticks=20, target_ticks=20)     # short at 99.75, target 94.75
    touch = Costs(1.5, 1, 0, 0)
    through = Costs(1.5, 1, 0, 1)
    bars = make_bars(mnq, ohlc)
    t0 = run_backtest(bars, Scripted({0: sig}), touch).trades.iloc[0]
    assert t0.exit_reason == "target" and t0.exit_time == bars.index[2] + pd.Timedelta(minutes=1)   # 95 does not touch 94.75
    ohlc2 = [(100, 100, 100, 100), (100, 100.5, 94.75, 96), (96, 96, 94.5, 95), (95, 95, 95, 95)]
    bars2 = make_bars(mnq, ohlc2)
    a = run_backtest(bars2, Scripted({0: sig}), touch).trades.iloc[0]
    b = run_backtest(bars2, Scripted({0: sig}), through).trades.iloc[0]
    assert a.exit_time == bars2.index[1] + pd.Timedelta(minutes=1)      # touch fills
    assert b.exit_time == bars2.index[2] + pd.Timedelta(minutes=1)      # needs one tick through
    assert b.exit_price == 94.75 and b.gross_pnl == pytest.approx(5.0 * 2 * 2) and b.commission == 3.0


def test_flatten_time_and_no_new_entries_after(mnq):
    ohlc = flat(100, 10)
    bars = make_bars(mnq, ohlc, start="2025-01-07 15:45")
    strat = Scripted({0: Signal(1, 1, stop_ticks=40), 7: Signal(1, 1, stop_ticks=40)})
    res = run_backtest(bars, strat, COSTS, EngineConfig(flatten_time="15:50"))
    assert len(res.trades) == 1
    t = res.trades.iloc[0]
    assert t.exit_reason == "flatten_time" and t.exit_time == bars.index[5]
    assert res.rejected == {"signal_after_flatten_time": 1}


def test_session_end_exit_and_signal_expiry(mnq):
    # 15:57..15:59 CT then the next session's 17:00 bars
    a = make_bars(mnq, flat(100, 3), start="2025-01-07 15:57")
    b = make_bars(mnq, flat(102, 3), start="2025-01-07 17:00")
    df = pd.DataFrame({"open": np.r_[a.open, b.open], "high": np.r_[a.high, b.high], "low": np.r_[a.low, b.low],
                       "close": np.r_[a.close, b.close], "volume": 1.0}, index=a.index.append(b.index))
    bars = Bars.from_df(df, mnq)
    res = run_backtest(bars, Scripted({0: Signal(1, 1, stop_ticks=40)}), FREE)
    t = res.trades.iloc[0]
    assert t.exit_reason == "session_end" and t.exit_price == 100 and t.trading_day == bars.day[0]
    held = run_backtest(bars, Scripted({0: Signal(1, 1, stop_ticks=40)}), FREE, EngineConfig(hold_overnight=True))
    assert held.trades.iloc[0].exit_reason == "end_of_data" and held.trades.iloc[0].gross_pnl == pytest.approx(4.0)
    # the engine never asks for a signal on the last bar of a session, so nothing can carry over
    late = run_backtest(bars, Scripted({2: Signal(1, 1, stop_ticks=40)}), FREE)
    assert len(late.trades) == 0 and late.signals == 0


def test_rejections_and_clipping(mnq):
    bars = make_bars(mnq, flat(100, 6))
    r = run_backtest(bars, Scripted({0: Signal(1, 1)}), COSTS)
    assert len(r.trades) == 0 and r.rejected == {"no_stop": 1}
    r = run_backtest(bars, Scripted({0: Signal(1, 1, stop_price=101.0)}), COSTS)
    assert r.rejected == {"stop_on_wrong_side_of_fill": 1}
    r = run_backtest(bars, Scripted({0: Signal(1, 1, stop_ticks=10, target_price=99.0)}), COSTS)
    assert r.rejected == {"target_on_wrong_side_of_fill": 1}
    r = run_backtest(bars, Scripted({0: Signal(1, 5, stop_ticks=10)}), COSTS, EngineConfig(max_contracts=2))
    assert r.trades.iloc[0].qty == 2 and r.rejected == {"qty_clipped_to_max_contracts": 1}
    with pytest.raises(ValueError):
        run_backtest(bars, Scripted({0: Signal(0, 1, stop_ticks=10)}), COSTS)


def test_strategy_exit_signal_and_max_hold(mnq):
    bars = make_bars(mnq, [(100, 100, 100, 100), (100, 101, 100, 101), (101, 102, 101, 102), (103, 103, 103, 103),
                           (103, 103, 103, 103)])
    r = run_backtest(bars, Scripted({0: Signal(1, 1, stop_ticks=40)}, exit_at=2), FREE)
    t = r.trades.iloc[0]
    assert t.exit_reason == "signal" and t.exit_price == 103 and t.exit_time == bars.index[3]
    r = run_backtest(bars, Scripted({0: Signal(1, 1, stop_ticks=40, max_hold_bars=2)}), FREE)
    assert r.trades.iloc[0].exit_reason == "max_hold" and r.trades.iloc[0].exit_price == 102


def test_intra_trade_drawdown_and_runup(mnq):
    # long from 100: up to 104, down to 98, up to 103, exit by max_hold at 103
    ohlc = [(100, 100, 100, 100), (100, 104, 100, 104), (104, 104, 98, 98), (98, 103, 98, 103), (103, 103, 103, 103)]
    r = run_backtest(make_bars(mnq, ohlc), Scripted({0: Signal(1, 1, stop_ticks=40, max_hold_bars=3)}), FREE)
    t = r.trades.iloc[0]
    assert t.mfe_usd == pytest.approx(8.0) and t.mae_usd == pytest.approx(-4.0)
    assert t.intra_dd_usd == pytest.approx(12.0)     # 104 -> 98
    assert t.intra_ru_usd == pytest.approx(12.0)     # worst case for the flipped trade: bar 2 low (98) before its high (104)
    assert t.gross_pnl == pytest.approx(6.0)


# ---------------------------------------------------------------- strategy library
def _params(name):
    cfg = load_yaml("config/strategies.yaml")
    return cfg["zero_edge"]["params"] if name == "random_entry" else cfg["strategies"][name]["params"]


@pytest.fixture(scope="module")
def bars5(mnq, bars_30d):
    return Bars.from_df(resample_bars(bars_30d, 5), mnq, bar_minutes=5)


@pytest.mark.parametrize("name", sorted(REGISTRY))
def test_strategy_runs_and_respects_limits(name, mnq, bars5):
    p = _params(name)
    res = run_backtest(bars5, build_strategy(name, p, mnq), COSTS, EngineConfig(flatten_time="15:50"))
    tr = res.trades
    assert len(tr) > 0, "strategy produced no trades on 30 synthetic days"
    assert tr.groupby("trading_day").size().max() <= p["max_trades_per_day"]
    assert (tr["exit_time"] > tr["entry_time"]).all() and (tr["entry_time"] > tr["signal_time"]).all()
    assert (tr["mae_usd"] <= 1e-9).all() and (tr["mfe_usd"] >= -1e-9).all()
    assert (tr["intra_dd_usd"] >= -tr["mae_usd"] - 1e-9).all()
    # positions never overlap
    assert (tr["entry_time"].iloc[1:].to_numpy() >= tr["exit_time"].iloc[:-1].to_numpy()).all()
    # nothing held past the flatten time
    local = pd.DatetimeIndex(tr["exit_time"]).tz_convert("America/Chicago")
    assert ((local.hour * 60 + local.minute) <= 15 * 60 + 50).all() or name == "x"


@pytest.mark.parametrize("name", sorted(REGISTRY))
def test_strategy_is_causal(name, mnq, bars5):
    """Signals on the first half must not change when the second half of the data is removed."""
    full = build_strategy(name, _params(name), mnq)
    r_full = run_backtest(bars5, full, COSTS, EngineConfig(flatten_time="15:50")).trades
    days = bars5.unique_days()
    half = bars5.slice_days(days[:15])
    r_half = run_backtest(half, build_strategy(name, _params(name), mnq), COSTS, EngineConfig(flatten_time="15:50")).trades
    cut = r_full[r_full["trading_day"].isin(days[:15])].reset_index(drop=True)
    pd.testing.assert_frame_equal(cut.drop(columns="trade_id"), r_half.drop(columns="trade_id"), check_dtype=False)


@pytest.mark.parametrize("name", sorted(REGISTRY))
def test_candidate_skipping_matches_bar_by_bar(name, mnq, bars5):
    fast = run_backtest(bars5, build_strategy(name, _params(name), mnq), COSTS).trades
    slow_strat = build_strategy(name, _params(name), mnq)
    slow_strat.candidates = lambda: None
    slow = run_backtest(bars5, slow_strat, COSTS).trades
    pd.testing.assert_frame_equal(fast, slow)


def test_missing_or_unknown_params_rejected(mnq):
    p = dict(_params("orb"))
    p.pop("reward_risk")
    with pytest.raises(ValueError):
        build_strategy("orb", p, mnq)
    with pytest.raises(ValueError):
        build_strategy("orb", {**_params("orb"), "bogus": 1}, mnq)
    with pytest.raises(KeyError):
        build_strategy("nope", {}, mnq)


def test_random_entry_has_no_edge_before_costs(mnq):
    """Zero-edge baseline: gross expectation ~0 on 1-minute bars. On coarser bars the conservative
    stop-first rule pushes it negative, never positive."""
    df1 = generate_bars(mnq, date(2024, 1, 2), 250, seed=11)
    p = {**_params("random_entry"), "trades_per_day": 6, "max_trades_per_day": 10}

    def run(minutes, costs):
        bars = Bars.from_df(resample_bars(df1, minutes), mnq, bar_minutes=minutes)
        return run_backtest(bars, build_strategy("random_entry", p, mnq), costs).trades

    one = run(1, FREE)["gross_pnl"]
    assert len(one) > 600
    assert abs(one.mean() / (one.std() / np.sqrt(len(one)))) < 3.5
    five = run(5, FREE)["gross_pnl"]
    assert five.mean() < 1.0                       # the fill model never manufactures an edge
    assert run(1, COSTS)["net_pnl"].mean() < one.mean() - 2.0   # 1.50 commission + 2 ticks slippage
