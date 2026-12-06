from datetime import date, datetime, time
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import pytest

from data import calendar as cal
from data import databento_loader as dbl
from data import rolls, store
from data.synthetic import generate_bars, resample_bars

CT = ZoneInfo("America/Chicago")


# ------------------------------------------------------------------ calendar
def test_holidays_and_weekends():
    assert not cal.is_trading_day(date(2025, 1, 1))       # New Year
    assert not cal.is_trading_day(date(2025, 4, 18))      # Good Friday
    assert not cal.is_trading_day(date(2025, 12, 25))
    assert not cal.is_trading_day(date(2025, 1, 4))       # Saturday
    assert cal.is_trading_day(date(2025, 11, 27))         # Thanksgiving: early close
    assert cal.session_close_time(date(2025, 11, 27)) == time(12, 0)
    assert cal.session_close_time(date(2025, 11, 28)) == time(12, 15)
    assert cal.session_close_time(date(2025, 1, 7)) == time(16, 0)


def test_trading_day_assignment():
    # Sunday 17:30 CT belongs to Monday; Monday 16:30 CT is the maintenance break
    assert cal.trading_day_of(datetime(2025, 1, 5, 17, 30, tzinfo=CT)) == date(2025, 1, 6)
    assert cal.trading_day_of(datetime(2025, 1, 6, 15, 59, tzinfo=CT)) == date(2025, 1, 6)
    assert cal.trading_day_of(datetime(2025, 1, 6, 16, 30, tzinfo=CT)) is None
    assert cal.trading_day_of(datetime(2025, 1, 6, 17, 0, tzinfo=CT)) == date(2025, 1, 7)
    assert cal.trading_day_of(datetime(2025, 1, 4, 12, 0, tzinfo=CT)) is None  # Saturday
    assert cal.next_trading_day(date(2025, 1, 3)) == date(2025, 1, 6)
    assert len(cal.trading_days(date(2025, 1, 1), date(2025, 1, 10))) == 7


def test_vectorized_matches_scalar_across_dst():
    idx = pd.date_range("2025-03-06 00:00", "2025-03-12 00:00", freq="37min", tz="UTC")  # spans DST change
    ords = cal.trading_day_ordinals(idx)
    checked = 0
    for ts, o in zip(idx, ords):
        d = cal.trading_day_of(ts.to_pydatetime())
        if d is not None:
            assert d.toordinal() == o
            checked += 1
    assert checked > 100
    mod = cal.minute_of_day_ct(idx)
    assert mod[0] == idx[0].tz_convert(CT).hour * 60 + idx[0].tz_convert(CT).minute


# ----------------------------------------------------------------- synthetic
def test_synthetic_bars_valid(bars_30d, mnq):
    df = bars_30d
    store.validate_bars(df)
    assert len(np.unique(cal.trading_day_ordinals(df.index))) == 30
    assert len(df) == 29 * 23 * 60 + 19 * 60      # MLK day (Jan 20) closes at 12:00 CT
    ticks = df["close"].to_numpy() / mnq.tick_size
    assert np.allclose(ticks, np.round(ticks))
    # deterministic for a seed, different across seeds
    again = generate_bars(mnq, date(2025, 1, 6), 30, seed=1)
    pd.testing.assert_frame_equal(df, again)
    other = generate_bars(mnq, date(2025, 1, 6), 3, seed=2)
    assert not other["close"].equals(df["close"].iloc[:len(other)])


def test_synthetic_has_no_drift_and_rth_is_more_volatile(mnq):
    df = generate_bars(mnq, date(2024, 1, 2), 120, seed=3)
    r = np.log(df["close"]).diff().dropna()
    t = r.mean() / (r.std() / np.sqrt(len(r)))
    assert abs(t) < 4
    mod = cal.minute_of_day_ct(df.index[1:])
    rth = (mod >= 510) & (mod < 900)
    assert r[rth].std() > 2 * r[~rth].std()
    daily_vol = r.groupby(cal.trading_day_ordinals(df.index[1:])).std() * np.sqrt(1380 * 252)
    assert 0.05 < daily_vol.median() < 0.6


def test_resample(bars_30d):
    five = resample_bars(bars_30d, 5)
    store.validate_bars(five)
    assert len(five) == len(bars_30d) // 5
    first = bars_30d.iloc[:5]
    assert five["open"].iloc[0] == first["open"].iloc[0] and five["close"].iloc[0] == first["close"].iloc[-1]
    assert five["high"].iloc[0] == first["high"].max() and five["volume"].iloc[0] == first["volume"].sum()


# --------------------------------------------------------------------- store
def test_store_roundtrip_and_merge(tmp_path, bars_30d):
    a, b = bars_30d.iloc[:2000], bars_30d.iloc[1500:4000]
    store.save_bars(a, "synthetic", "MNQ", root=tmp_path)
    store.save_bars(b, "synthetic", "MNQ", root=tmp_path)
    out = store.load_bars("synthetic", "MNQ", root=tmp_path)
    assert len(out) == 4000 and out.index.is_monotonic_increasing and not out.index.has_duplicates
    part = store.load_bars("synthetic", "MNQ", root=tmp_path, start=bars_30d.index[100], end=bars_30d.index[200])
    assert len(part) == 100
    assert store.has_bars("synthetic", "MNQ", root=tmp_path) and not store.has_bars("synthetic", "MES", root=tmp_path)


def test_store_rejects_bad_bars(bars_30d):
    bad = bars_30d.iloc[:10].copy()
    bad.iloc[3, bad.columns.get_loc("high")] = bad["low"].iloc[3] - 1
    with pytest.raises(store.StoreError):
        store.validate_bars(bad)
    with pytest.raises(store.StoreError):
        store.validate_bars(bars_30d.iloc[:10].iloc[::-1])


# --------------------------------------------------------------------- rolls
def _two_contracts(mnq):
    base = generate_bars(mnq, date(2025, 2, 24), 20, seed=5)
    days = cal.trading_day_ordinals(base.index)
    uniq = np.unique(days)
    rank = np.searchsorted(uniq, days)
    front = base.assign(symbol="MNQH5")
    back = base.assign(symbol="MNQM5")
    back[["open", "high", "low", "close"]] += 50.0          # contango basis
    front["volume"] = np.where(rank < 10, 1000, 10)          # volume migrates on day index 10
    back["volume"] = np.where(rank < 10, 10, 1000)
    front = front[rank < 15]                                 # front expires after 15 days
    return pd.concat([front, back]).sort_index(kind="stable"), base, uniq


def test_parse_contract():
    assert rolls.parse_contract("MNQZ6", 2026) == ("MNQ", 2026, 12)
    assert rolls.parse_contract("MNQH7", 2026) == ("MNQ", 2027, 3)
    assert rolls.parse_contract("MESZ9", 2021) == ("MES", 2019, 12)
    assert rolls.parse_contract("M2KU25", 2024) == ("M2K", 2025, 9)
    with pytest.raises(rolls.RollError):
        rolls.parse_contract("garbage", 2025)


def test_volume_roll_and_difference_adjust(mnq):
    raw, base, uniq = _two_contracts(mnq)
    cont, rl = rolls.build_continuous(raw, rule="volume", adjust="difference")
    assert len(rl) == 1 and rl[0].from_symbol == "MNQH5" and rl[0].to_symbol == "MNQM5"
    assert rl[0].trading_day == uniq[11]         # crossover seen on day 10, effective next day
    assert rl[0].gap == pytest.approx(50.0)
    assert len(cont) == len(base) and not cont.index.has_duplicates
    # difference adjustment removes the 50-point jump: the series equals the back contract everywhere
    np.testing.assert_allclose(cont["close"].to_numpy(), base["close"].to_numpy() + 50.0)
    none, _ = rolls.build_continuous(raw, rule="volume", adjust="none")
    jump = none["close"].to_numpy() - base["close"].to_numpy()
    assert set(np.round(np.unique(jump), 6)) == {0.0, 50.0}
    ratio, _ = rolls.build_continuous(raw, rule="volume", adjust="ratio")
    assert ratio["close"].iloc[-1] == pytest.approx(base["close"].iloc[-1] + 50.0)


def test_no_roll_at_the_end_of_a_truncated_download(mnq):
    # Found on the first real download (M2K, Nov 2026): the front contract was still trading on the last
    # downloaded day, and the series switched to the thin back month for the final days.
    base = generate_bars(mnq, date(2025, 2, 24), 12, seed=5)
    front = base.assign(symbol="MNQH5", volume=1000)
    back = base.assign(symbol="MNQM5", volume=10)
    raw = pd.concat([front, back]).sort_index(kind="stable")
    for rule in ("volume", "calendar"):
        cont, rl = rolls.build_continuous(raw, rule=rule, adjust="difference")
        assert rl == [] and set(cont["contract"]) == {"MNQH5"} and len(cont) == len(base)


def test_roll_skips_thin_serial_months(mnq):
    # Liquid months H and M with a thin serial month J listed between them: volume moves H -> M, never into J.
    base = generate_bars(mnq, date(2025, 2, 24), 20, seed=5)
    uniq = np.unique(cal.trading_day_ordinals(base.index))
    rank = np.searchsorted(uniq, cal.trading_day_ordinals(base.index))
    h = base.assign(symbol="MNQH5", volume=np.where(rank < 10, 1000, 10))[rank < 15]
    j = base.assign(symbol="MNQJ5", volume=2)
    m = base.assign(symbol="MNQM5", volume=np.where(rank < 10, 10, 1000))
    cont, rl = rolls.build_continuous(pd.concat([h, j, m]).sort_index(kind="stable"), rule="volume", adjust="none")
    assert [(r.from_symbol, r.to_symbol) for r in rl] == [("MNQH5", "MNQM5")]
    assert rl[0].trading_day == uniq[11] and "MNQJ5" not in set(cont["contract"])


def test_calendar_roll(mnq):
    raw, base, uniq = _two_contracts(mnq)
    cont, rl = rolls.build_continuous(raw, rule="calendar", adjust="difference", calendar_days_before_end=3)
    assert len(rl) == 1 and rl[0].trading_day == uniq[13]   # front's last day is index 14; roll 2 days earlier
    assert len(cont) == len(base)


# ----------------------------------------------------------------- databento
class _FakeStore:
    def __init__(self, df):
        self._df = df

    def to_df(self):
        return self._df


class FakeClient:
    def __init__(self, cost, df=None):
        self.cost, self.df, self.downloads = cost, df, 0
        self.metadata, self.timeseries = self, self

    def get_cost(self, **kw):
        assert kw["stype_in"] == "parent" and kw["symbols"][0].endswith(".FUT") and kw["dataset"] == "GLBX.MDP3"
        return self.cost

    def get_range(self, **kw):
        self.downloads += 1
        return _FakeStore(self.df)


def test_databento_refuses_over_cost_cap(tmp_path):
    client = FakeClient(cost=7.0)
    with pytest.raises(dbl.CostCapError):
        dbl.download(["MNQ", "MES"], "2024-01-01", "2024-02-01", client=client, store_root=tmp_path, log=lambda *_: None)
    assert client.downloads == 0


def test_spend_guard_never_buys_twice_and_never_passes_the_ceiling(tmp_path, mnq):
    from data import spend
    raw, base, _ = _two_contracts(mnq)
    client = FakeClient(cost=2.0, df=raw)
    quiet = lambda *_: None
    dbl.download(["MNQ"], "2025-02-01", "2025-03-01", client=client, store_root=tmp_path, log=quiet)
    assert client.downloads == 1
    ledger = spend.read_ledger(tmp_path / "spend_ledger.json")
    assert spend.spent(ledger) == 2.0 and ledger[0]["start"] == "2025-02-01"
    # same range again: nothing bought
    dbl.download(["MNQ"], "2025-02-01", "2025-03-01", client=client, store_root=tmp_path, log=quiet)
    assert client.downloads == 1
    # a wider range buys only the two missing pieces
    assert spend.missing_ranges(ledger, "MNQ", dbl.SCHEMA, "2025-01-01", "2025-04-01") == \
        [("2025-01-01", "2025-02-01"), ("2025-03-01", "2025-04-01")]
    dbl.download(["MNQ"], "2025-01-01", "2025-04-01", client=client, store_root=tmp_path, log=quiet)
    assert client.downloads == 3
    assert spend.spent(spend.read_ledger(tmp_path / "spend_ledger.json")) == 6.0
    # the ceiling cannot be lifted by --allow-cost-over
    limits = {"ceiling_usd": 10.0, "ask_above_usd": 5.0}
    spend.check(4.0, spend.read_ledger(tmp_path / "spend_ledger.json"), limits, None)
    with pytest.raises(spend.SpendLimitError, match="ceiling"):
        spend.check(4.01, spend.read_ledger(tmp_path / "spend_ledger.json"), limits, 100.0)
    with pytest.raises(spend.SpendLimitError, match="ask-first"):
        spend.check(5.5, [], {"ceiling_usd": 60.0, "ask_above_usd": 5.0}, None)
    spend.check(5.5, [], {"ceiling_usd": 60.0, "ask_above_usd": 5.0}, 6.0)
    # the real config: cap not above the credits
    real = spend.load_limits()
    assert real["ceiling_usd"] <= real["credits_usd"] and real["ask_above_usd"] == 5.0
    # ledger says bought but the store file is gone: refuse instead of silently paying again
    (tmp_path / "databento" / "MNQ" / "contracts-ohlcv-1m.parquet").unlink()
    with pytest.raises(spend.SpendLimitError, match="not in the local store"):
        dbl.download(["MNQ"], "2025-01-01", "2025-05-01", client=client, store_root=tmp_path, log=quiet)
    assert client.downloads == 3


def test_databento_estimate_years_downloads_nothing():
    class ByLength(FakeClient):
        def get_cost(self, **kw):
            super().get_cost(**kw)
            return (pd.Timestamp(kw["end"]) - pd.Timestamp(kw["start"])).days / 365.25 * 2.0   # $2 per year

    client = ByLength(cost=0.0)
    table = dbl.estimate_years(["MNQ", "MES"], [1, 3, 5], "2026-12-01", client=client)
    assert set(table) == {"MNQ", "MES"} and client.downloads == 0
    assert table["MNQ"][1] == pytest.approx(2.0, abs=0.05) and table["MNQ"][5] == pytest.approx(10.0, abs=0.05)


def test_databento_download_with_mock(tmp_path, mnq):
    raw, base, _ = _two_contracts(mnq)
    spread = raw.iloc[:5].assign(symbol="MNQH5-MNQM5")
    client = FakeClient(cost=7.0, df=pd.concat([raw, spread]))
    out = dbl.download(["MNQ", "MES"], "2025-02-24", "2025-03-21", allow_cost_over=20, client=client,
                       store_root=tmp_path, log=lambda *_: None)
    assert client.downloads == 2 and len(out["MNQ"]) == len(base)
    stored = store.load_bars("databento", "MNQ", root=tmp_path)
    assert len(stored) == len(base)
    assert store.has_bars("databento", "MNQ", kind="contracts-ohlcv-1m", root=tmp_path)


def test_missing_key_is_reported_not_crashed(monkeypatch):
    monkeypatch.delenv(dbl.ENV_KEY, raising=False)
    monkeypatch.setattr(dbl, "load_dotenv", lambda *a, **k: None)
    with pytest.raises(dbl.MissingKeyError):
        dbl.get_client()
    assert dbl.main(["--check-key"]) == 2


def test_one_digit_contract_years_roll_correctly_over_five_years():
    """Regression (2026-12-05): on a 2021-2026 download, Z6 and H7 were read as 2016 and 2017 and the
    continuous series never rolled past the December 2025 contract."""
    frames = []
    contracts = [("MESZ1", "2021-12-01", "2021-12-17"), ("MESH2", "2021-12-01", "2022-03-18"),
                 ("MESZ5", "2025-09-01", "2025-12-19"), ("MESH6", "2025-12-01", "2026-03-20"),
                 ("MESM6", "2026-03-01", "2026-06-19"), ("MESH7", "2026-06-01", "2026-06-10")]
    for k, (sym, a, b) in enumerate(contracts):
        idx = pd.date_range(a + " 15:00", b + " 15:00", freq="1D", tz="UTC")
        idx = idx[idx.day_of_week < 5]
        front = pd.Timestamp(b, tz="UTC") - idx < pd.Timedelta(days=100)
        vol = np.where(front, 1000.0, 10.0)
        if sym == "MESH7":
            vol = np.full(len(idx), 1.0)                 # a far contract that is listed but barely trades
        px = 4000.0 + 10 * k
        frames.append(pd.DataFrame({"symbol": sym, "open": px, "high": px + 1, "low": px - 1, "close": px, "volume": vol}, index=idx))
    raw = pd.concat(frames).sort_index(kind="stable")
    raw.index.name = "ts"
    cont, roll_list = rolls.build_continuous(raw)
    assert cont["contract"].iloc[-1] == "MESM6"                      # still rolling in 2026
    assert [r.to_symbol for r in roll_list][-2:] == ["MESH6", "MESM6"]
    assert cont.index.max() == raw.index.max()
