import numpy as np
import pandas as pd
import pytest

from config.loader import Costs, load_yaml
from research.backtest.bars import Bars
from research.backtest.engine import EngineConfig, run_backtest
from research.strategies import build_strategy
from data.synthetic import resample_bars
from validation import montecarlo as mc
from validation import sensitivity as sens
from validation import stats as st
from validation.pbo import pbo_cscv
from validation.variants import VariantLedger, variant_hash
from validation.walkforward import expand_grid, make_folds, split_holdout, walk_forward

COSTS = Costs(1.5, 1)


# --------------------------------------------------------------------- stats
def test_daily_pnl_fills_empty_days_and_drawdown():
    trades = pd.DataFrame({"trading_day": [1, 1, 3], "net_pnl": [10.0, -4.0, 5.0]})
    d = st.daily_pnl(trades, [1, 2, 3, 4])
    assert d.tolist() == [6.0, 0.0, 5.0, 0.0]
    assert st.max_drawdown([10, -4, -8, 5, 20]) == 12
    assert st.max_drawdown([-5, -5]) == 10 and st.max_drawdown([]) == 0


def test_probabilistic_sharpe_basics():
    assert st.probabilistic_sharpe(0.0, 100) == pytest.approx(0.5)
    assert st.probabilistic_sharpe(0.2, 250) > 0.99
    assert st.probabilistic_sharpe(0.2, 250, sr_benchmark=0.2) == pytest.approx(0.5)
    # more observations -> more confidence; fat tails / negative skew -> less
    assert st.probabilistic_sharpe(0.1, 400) > st.probabilistic_sharpe(0.1, 100)
    assert st.probabilistic_sharpe(0.1, 250, skew=-1, kurt=8) < st.probabilistic_sharpe(0.1, 250)


def test_expected_max_sharpe_grows_with_trials():
    assert st.expected_max_sharpe(1, 0.1) == 0
    e10, e100, e1000 = (st.expected_max_sharpe(n, 0.1) for n in (10, 100, 1000))
    assert 0 < e10 < e100 < e1000
    # check against simulation: best of 100 N(0, 0.1) draws
    rng = np.random.default_rng(0)
    sim = rng.normal(0, 0.1, size=(20000, 100)).max(axis=1).mean()
    assert e100 == pytest.approx(sim, rel=0.03)


def test_deflated_sharpe_punishes_many_trials():
    rng = np.random.default_rng(1)
    r = rng.normal(0.08, 1.0, 500)          # modest real edge
    one = st.deflated_sharpe(r, n_trials=1)
    many = st.deflated_sharpe(r, n_trials=500)
    assert one["dsr"] == pytest.approx(one["psr"])
    assert many["dsr"] < one["dsr"] and many["sr_benchmark"] > 0
    # the best of 200 pure-noise strategies looks great on PSR and is rejected by DSR
    noise = rng.normal(0, 1, size=(250, 200))
    sharpes = noise.mean(0) / noise.std(0, ddof=1)
    best = noise[:, np.argmax(sharpes)]
    res = st.deflated_sharpe(best, n_trials=200, trial_sharpe_std=sharpes.std(ddof=1))
    assert res["psr"] > 0.97 and res["dsr"] < 0.9


def test_min_track_record_length():
    assert st.min_track_record_length(0.0) == float("inf")
    assert st.min_track_record_length(0.1) > st.min_track_record_length(0.2) > 1


def test_summarize_empty_and_filled():
    empty = st.summarize(pd.DataFrame(columns=["trading_day", "net_pnl"]), [1, 2, 3])
    assert empty["trades"] == 0 and empty["net_pnl"] == 0
    tr = pd.DataFrame({"trading_day": [1, 2, 2], "net_pnl": [100.0, -50.0, 30.0], "gross_pnl": [103.0, -47.0, 33.0],
                       "commission": 3.0, "mae_usd": [-10.0, -60.0, -5.0], "intra_dd_usd": [20.0, 60.0, 8.0]})
    s = st.summarize(tr, [1, 2, 3])
    assert s["trades"] == 3 and s["net_pnl"] == 80 and s["win_rate"] == pytest.approx(2 / 3)
    assert s["profit_factor"] == pytest.approx(130 / 50) and s["worst_mae"] == -60 and s["costs"] == 9


# ----------------------------------------------------------------------- pbo
def test_pbo_noise_is_about_half_and_real_edge_is_low():
    rng = np.random.default_rng(2)
    noise = rng.normal(0, 1, size=(500, 30))
    assert 0.3 < pbo_cscv(noise, n_blocks=10)["pbo"] < 0.7
    skilled = noise.copy()
    skilled[:, 0] += 0.5                     # one variant with a persistent edge
    res = pbo_cscv(skilled, n_blocks=10)
    assert res["pbo"] < 0.05 and res["mean_oos_sharpe_of_winner"] > 0.2


def test_pbo_overfit_case_is_high():
    """A variant that only shines in one block: winner in-sample when that block is in, loser otherwise."""
    rng = np.random.default_rng(3)
    m = rng.normal(0, 1, size=(400, 20))
    m[:40, 0] += 3.0
    m[40:, 0] -= 0.35
    assert pbo_cscv(m, n_blocks=10)["pbo"] > 0.4


def test_pbo_edge_cases():
    assert np.isnan(pbo_cscv(np.zeros((100, 1)))["pbo"])
    assert np.isnan(pbo_cscv(np.zeros((10, 5)), n_blocks=10)["pbo"])
    with pytest.raises(ValueError):
        pbo_cscv(np.zeros((100, 5)), n_blocks=7)
    assert pbo_cscv(np.random.default_rng(0).normal(size=(300, 6)), n_blocks=16, max_splits=200)["n_splits"] == 200


# -------------------------------------------------------------- walk-forward
def test_grid_folds_holdout():
    g = expand_grid({"a": 1, "b": 2, "c": 3}, {"a": [1, 2], "b": [5, 6, 7]})
    assert len(g) == 6 and all(x["c"] == 3 for x in g)
    assert expand_grid({"a": 1}, None) == [{"a": 1}]
    with pytest.raises(ValueError):
        expand_grid({"a": 1}, {"zz": [1]})
    days = np.arange(100)
    research, hold = split_holdout(days, 0.2)
    assert len(research) == 80 and hold[0] == 80
    folds = make_folds(research, train_days=40, test_days=10)
    assert len(folds) == 4
    for tr, te in folds:
        assert len(tr) == 40 and len(te) == 10 and tr[-1] < te[0]        # test strictly after train
    assert [te[0] for _, te in folds] == [40, 50, 60, 70]                # OOS windows tile without overlap
    anchored = make_folds(research, 40, 10, anchored=True)
    assert [len(tr) for tr, _ in anchored] == [40, 50, 60, 70]


def test_walk_forward_oos_only_and_matches_direct_run(mnq, bars_30d):
    bars = Bars.from_df(resample_bars(bars_30d, 5), mnq, bar_minutes=5)
    cfg = load_yaml("config/strategies.yaml")["strategies"]["orb"]
    days = bars.unique_days()
    research, hold = split_holdout(days, 0.2)
    eng = EngineConfig(flatten_time="15:50")
    wf = walk_forward(bars, "orb", cfg["params"], cfg["grid"], mnq, COSTS, eng, research,
                      train_days=12, test_days=4, metric="net_pnl", min_train_trades=1)
    assert wf.n_variants == 9 and wf.returns_matrix().shape == (len(research), 9)
    assert len(wf.folds) == 3
    test_days = set(wf.oos_days.tolist())
    assert test_days == set(research[12:24].tolist())
    assert set(wf.oos_trades["trading_day"]) <= test_days
    assert not set(wf.oos_trades["trading_day"]) & set(hold.tolist())        # holdout never touched
    # each fold's OOS trades equal a direct backtest of the chosen params restricted to that fold's test days
    f = wf.folds[0]
    direct = run_backtest(bars.slice_days(research), build_strategy("orb", {**cfg["params"], **f["params"]}, mnq),
                          COSTS, eng).trades
    lo, hi = f["test"]
    direct = direct[(direct["trading_day"] >= lo) & (direct["trading_day"] <= hi)]
    got = wf.oos_trades[(wf.oos_trades["trading_day"] >= lo) & (wf.oos_trades["trading_day"] <= hi)]
    assert got["net_pnl"].tolist() == direct["net_pnl"].tolist()
    # the chosen variant really is the best on the training window
    tr_days = research[:12]
    best = max(v.daily.loc[tr_days].sum() for v in wf.variants)
    assert f["is_score"] == pytest.approx(best)
    with pytest.raises(ValueError):
        walk_forward(bars, "orb", cfg["params"], cfg["grid"], mnq, COSTS, EngineConfig(hold_overnight=True),
                     research, 12, 4)


# --------------------------------------------------------------- monte carlo
def test_reshuffle():
    pnl = np.array([100.0, -50.0] * 100)
    sh = mc.reshuffle(pnl, 500, "shuffle", seed=1)
    assert sh["final_p05"] == sh["final_p95"] == 5000          # shuffling keeps the total
    assert sh["mdd_p95"] >= sh["mdd_p50"] >= 50
    bs = mc.reshuffle(pnl, 500, "bootstrap", seed=1)
    assert bs["final_p05"] < 5000 < bs["final_p95"] and bs["prob_profit"] > 0.99
    assert mc.reshuffle([1.0], 10)["n_sims"] == 0
    assert mc.prob_drawdown_exceeds(pnl, 50) == 1.0 and mc.prob_drawdown_exceeds(pnl, 5000) == 0.0
    with pytest.raises(ValueError):
        mc.reshuffle(pnl, 10, "nope")


# --------------------------------------------------------------- sensitivity
def test_surface_and_stability():
    plateau = [({"a": a, "b": b}, 10.0 - abs(a - 2) - abs(b - 2)) for a in (1, 2, 3) for b in (1, 2, 3)]
    g = sens.surface(plateau, "a", "b")
    assert g.shape == (3, 3) and g.loc[2, 2] == 10
    s = sens.stability(g)
    assert s["best"] == 10 and s["best_x"] == 2 and s["neighbour_ratio"] > 0.8 and s["frac_positive"] == 1
    spike = [({"a": a, "b": b}, 10.0 if (a, b) == (2, 2) else -5.0) for a in (1, 2, 3) for b in (1, 2, 3)]
    assert sens.stability(sens.surface(spike, "a", "b"))["neighbour_ratio"] < 0
    assert sens.stability(pd.DataFrame())["cells"] == 0


# ------------------------------------------------------------ variant ledger
def test_variant_ledger_counts_distinct_and_persists(tmp_path):
    path = tmp_path / "ledger.json"
    led = VariantLedger(path)
    assert led.record("synthetic", "orb", "MNQ", [{"a": 1}, {"a": 2}, {"a": 1}]) == 2
    assert led.record("synthetic", "orb", "MNQ", [{"a": 2}, {"a": 3}]) == 3
    assert led.record("synthetic", "orb", "MES", [{"a": 1}]) == 1
    assert led.record("databento", "orb", "MNQ", [{"a": 1}]) == 1
    led.save()
    again = VariantLedger(path)
    assert again.count("synthetic", "orb", "MNQ") == 3 and again.count_strategy("synthetic", "orb") == 4
    assert again.total("synthetic") == 4 and again.total("databento") == 1
    assert variant_hash({"a": 1, "b": 2}) == variant_hash({"b": 2, "a": 1})
    assert variant_hash({"a": 1}, {"bar": 1}) != variant_hash({"a": 1}, {"bar": 5})
