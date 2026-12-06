import json

import pytest

from research import runner
from research.report import flat_rows

OVERRIDES = {
    "markets": ["MNQ", "MGC"],
    "strategies": ["orb", "vwap_reversion"],
    "firms": ["tradeday_25k_eod"],     # the intraday plan is disabled (Connor, 2026-12-05)
    "data": {"source": "synthetic", "bar_minutes": 5, "synthetic": {"start": "2024-01-02", "days": 60, "seed": 3}},
    "validation": {"holdout_frac": 0.2, "walk_forward": {"train_days": 24, "test_days": 8, "step_days": None,
                                                           "anchored": False, "selection_metric": "net_pnl",
                                                           "min_train_trades": 1},
                   "pbo_blocks": 6, "mc_reshuffle_sims": 100},
    "prop_sim": {"n_sims": 60, "horizon_days": 30, "funded_horizon_days": 20},
}


@pytest.fixture(scope="module")
def result(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("run")
    out = runner.run(overrides=OVERRIDES, out_dir=tmp / "reports", ledger_path=tmp / "ledger.json", log=lambda *_: None)
    return out, tmp


def test_end_to_end_outputs(result):
    out, tmp = result
    latest = tmp / "reports" / "latest"
    for name in ("report.md", "report.html", "results.json"):
        assert (latest / name).stat().st_size > 500
    data = json.loads((latest / "results.json").read_text(encoding="utf-8"))
    assert len(data["results"]) == 4                       # 2 strategies x 2 markets
    assert all(len(r["firms"]) == 1 for r in data["results"])
    assert data["n_trials_total"] == 4 * 9                 # 9 grid variants per combination, all counted
    assert set(data["baselines"]) == {"MNQ", "MGC"}


def test_report_is_honest_about_synthetic_and_unverified(result):
    out, tmp = result
    md = (tmp / "reports" / "latest" / "report.md").read_text(encoding="utf-8")
    assert "SYNTHETIC DATA" in md and "not fully verified" in md
    assert "Zero-edge (matched) pass %" in md and "Zero-edge (random) pass %" in md
    assert "locked, not used" in md
    html = (tmp / "reports" / "latest" / "report.html").read_text(encoding="utf-8")
    assert "SYNTHETIC DATA" in html and "<table>" in html


def test_rows_ranked_by_ev_and_gated(result):
    out, _ = result
    rows = flat_rows(out)
    assert len(rows) == 4
    evs = [r["ev"] for r in rows]
    assert evs == sorted(evs, reverse=True)
    for r in rows:
        assert 0 <= r["pass"] <= 1 and 0 <= r["matched"] <= 1 and 0 <= r["random"] <= 1
        assert r["gates_all"] is False        # 60 days of no-edge data cannot clear a 200-trade, DSR 0.95 bar
    assert all(r["holdout"] is None for r in out["results"])


def test_unconfirmed_rules_reported_under_both_readings(result):
    out, tmp = result
    for r in out["results"]:
        for f in r["firms"]:
            g = f["generous"]
            assert g is not None and set(g["gates"]) == set(f["gates"])
            # at 1 contract the drawdown rules are the only ones in play, and their generous reading is never
            # harder on the account (same random days in both runs)
            assert g["pass_rate"] >= f["pass_rate"] and g["blow_rate"] <= f["blow_rate"]
            eff = f["rule_effects"]
            assert eff["max_contracts_unit"]["pass_rate_change"] == 0      # 1 contract is under both limits
            assert "no effect" in eff["flatten_by"]["note"]                # engine flattens at 15:00
            assert ("eod_breach_check" in eff) == (f["firm"] == "tradeday_25k_eod")
            assert f["gates"]["flat_by"] is True
            assert f["reading_flag"] is None                               # nothing passes under either reading
    md = (tmp / "reports" / "latest" / "report.md").read_text(encoding="utf-8")
    assert "Unconfirmed firm rules: both readings side by side" in md
    assert "Pass % (strict rules)" in md and "Pass % (generous rules)" in md
    assert "ONLY under the generous reading" in md
    html = (tmp / "reports" / "latest" / "report.html").read_text(encoding="utf-8")
    assert "Unconfirmed firm rules: both readings side by side" in html


def test_generous_only_pass_is_flagged():
    from config.loader import load_firms, load_yaml
    from research.backtest.engine import EngineConfig
    from sim import prop_sim as ps
    import numpy as np

    firm = load_firms()["tradeday_25k_eod"]
    th = load_yaml("config/thresholds.yaml")
    # every day: dips 1,100 intraday, closes +400. Dies at once if intraday dips count on an EOD account.
    pool = [np.array([[400.0, 0.0, -1100.0, 400.0, 1100.0, 1500.0, 1, 600.0]])]
    pcfg = {"n_sims": 40, "horizon_days": 30, "funded_horizon_days": 30}
    engine = EngineConfig(flatten_time="15:00")
    good = ({"trades": 999, "net_pnl": 1.0}, {"dsr": 0.99}, {"pbo": 0.1})
    strict = firm.reading("strict")
    r = runner._firm_sim(pool, strict, True, pcfg, ps.Overlay(), 5)
    m = runner._firm_sim(ps.flip_pool(pool), strict, True, pcfg, ps.Overlay(), 6)
    row = {**r.to_dict(), "edge_over_matched": r.pass_rate - m.pass_rate}
    row["gates"] = runner._gates(*good, row, th, runner._flat_by_ok(engine, strict))
    extra = runner._rule_readings(pool, firm, True, pcfg, ps.Overlay(), 5, engine, row, *good, th)
    assert row["pass_rate"] == 0.0 and row["gates"]["all"] is False
    assert extra["generous"]["pass_rate"] == 1.0 and extra["generous"]["gates"]["all"] is True
    assert extra["reading_flag"] == "generous_only" and "pass_rate" in extra["reading_flips"]
    assert extra["rule_effects"]["eod_breach_check"]["pass_rate_change"] == 1.0
    assert extra["rule_effects"]["drawdown_lock"]["pass_rate_change"] == 0.0
    # an engine that flattens after the strict flat-by time fails the strict flat-by gate
    late = EngineConfig(flatten_time="15:30")
    assert runner._flat_by_ok(late, strict) is False and runner._flat_by_ok(late, firm.reading("generous")) is True


def test_real_data_research_is_locked_until_connor_confirms(tmp_path):
    # Connor opened the lock on 2026-12-02; the guard itself must still refuse when the flag is not true
    ov = {**OVERRIDES, "data": {**OVERRIDES["data"], "source": "databento"}, "real_data_research_confirmed": False}
    with pytest.raises(RuntimeError, match="locked"):
        runner.run(overrides=ov, out_dir=tmp_path / "r", ledger_path=tmp_path / "l.json", log=lambda *_: None)


def test_previously_failed_approaches_are_refused(tmp_path):
    ov = {**OVERRIDES, "strategies": ["orb", "atr_sweep"]}
    with pytest.raises(RuntimeError, match="previously_failed"):
        runner.run(overrides=ov, out_dir=tmp_path / "r", ledger_path=tmp_path / "l.json", log=lambda *_: None)


def test_holdout_only_scored_when_unlocked(tmp_path):
    ov = {**OVERRIDES, "markets": ["MNQ"], "strategies": ["orb"], "firms": ["tradeday_25k_eod"]}
    out = runner.run(overrides=ov, out_dir=tmp_path / "r", ledger_path=tmp_path / "l.json", unlock_holdout=True,
                     log=lambda *_: None)
    r = out["results"][0]
    assert r["holdout"] is not None and r["holdout"]["days"] == r["holdout_days"] == 12
    assert any("HOLDOUT WAS UNLOCKED" in w for w in out["warnings"])
    ledger = json.loads((tmp_path / "l.json").read_text(encoding="utf-8"))
    assert len(ledger["_holdout_unlocks/synthetic"]) == 1
    # the unlock marker is not counted as a tested variant
    out2 = runner.run(overrides=ov, out_dir=tmp_path / "r", ledger_path=tmp_path / "l.json", log=lambda *_: None)
    assert out2["n_trials_total"] == 9
