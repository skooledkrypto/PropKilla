import json

import pytest

from research import runner
from research.report import flat_rows

OVERRIDES = {
    "markets": ["MNQ", "MGC"],
    "strategies": ["orb", "vwap_reversion"],
    "firms": ["tradeday_25k_intraday", "tradeday_25k_eod"],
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
    assert all(len(r["firms"]) == 2 for r in data["results"])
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
    assert len(rows) == 8
    evs = [r["ev"] for r in rows]
    assert evs == sorted(evs, reverse=True)
    for r in rows:
        assert 0 <= r["pass"] <= 1 and 0 <= r["matched"] <= 1 and 0 <= r["random"] <= 1
        assert r["gates_all"] is False        # 60 days of no-edge data cannot clear a 200-trade, DSR 0.95 bar
    assert all(r["holdout"] is None for r in out["results"])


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
