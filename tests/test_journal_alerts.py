import numpy as np
import pandas as pd
import pytest

from alerts import telegram as tg
from journal import compare, nt_import, parity, schema

NT_CSV = """Trade number,Instrument,Account,Strategy,Market pos.,Qty,Entry price,Exit price,Entry time,Exit time,Entry name,Exit name,Profit,Cum. net profit,Commission,MAE,MFE,ETD,Bars
1,MNQ 03-25,Sim101,PropKillaOrb,Long,1,21000.25,21010.25,1/7/2025 9:01:00 AM,1/7/2025 9:20:00 AM,PK_ENTRY,PK_TARGET,$18.50,$18.50,$1.50,$6.00,$22.00,$0.00,19
2,MNQ 03-25,Sim101,PropKillaOrb,Short,2,21050.00,21060.00,1/8/2025 9:05:00 AM,1/8/2025 9:07:00 AM,PK_ENTRY,PK_STOP,($43.00),($24.50),$3.00,$44.00,$4.00,$0.00,2
"""


# ------------------------------------------------------------------ number parsing
@pytest.mark.parametrize("text,value", [
    ("$18.50", 18.5), ("($43.00)", -43.0), ("-$43.00", -43.0), ("$1,234.50", 1234.5), ("1.234,50 $", 1234.5),
    ("-50,25", -50.25), ("21000.25", 21000.25), ("1,234", 1234.0), ("12,5", 12.5), ("", float("nan")), (7, 7.0),
])
def test_parse_number(text, value):
    got = nt_import.parse_number(text)
    assert (np.isnan(got) and np.isnan(value)) or got == pytest.approx(value)


# ------------------------------------------------------------------ NinjaTrader import
def test_read_nt_trades_and_normalize():
    raw = nt_import.read_nt_trades(NT_CSV, tz="America/Chicago")
    assert list(raw["instrument"]) == ["MNQ", "MNQ"] and list(raw["side"]) == [1, -1] and list(raw["qty"]) == [1, 2]
    assert raw["net_pnl"].tolist() == [18.5, -43.0] and raw["gross_pnl"].tolist() == [20.0, -40.0]
    assert raw["mae_usd"].tolist() == [-6.0, -44.0]
    assert raw["entry_time"].iloc[0] == pd.Timestamp("2025-01-07 15:01:00", tz="UTC")     # 09:01 CST
    j = schema.normalize(raw, source="nt_sim")
    assert list(j.columns) == schema.JOURNAL_COLUMNS
    assert j["exit_reason"].tolist() == ["PK_TARGET", "PK_STOP"] and j["account"].iloc[0] == "Sim101"
    assert j["trading_day"].iloc[0] == pd.Timestamp("2025-01-07").toordinal()


def test_read_nt_semicolon_and_missing_columns():
    semi = NT_CSV.replace(",", ";").replace("$1;234", "$1,234")
    assert len(nt_import.read_nt_trades(semi)) == 2
    with pytest.raises(nt_import.ImportError_) as e:
        nt_import.read_nt_trades("Foo,Bar\n1,2\n")
    assert "Headers found" in str(e.value)
    with pytest.raises(nt_import.ImportError_):
        nt_import.read_nt_trades(NT_CSV.replace("Long", "Sideways"))


def test_journal_store_roundtrip_and_dedup(tmp_path):
    db = tmp_path / "j.sqlite"
    j = schema.normalize(nt_import.read_nt_trades(NT_CSV), source="nt_sim")
    assert schema.insert_trades(j, db) == 2
    assert schema.insert_trades(j, db) == 0                    # same export again: nothing duplicated
    assert schema.insert_trades(schema.normalize(nt_import.read_nt_trades(NT_CSV), "nt_live"), db) == 2
    back = schema.load_trades("nt_sim", db)
    assert len(back) == 2 and back["entry_time"].iloc[0] == j["entry_time"].iloc[0]
    assert len(schema.load_trades("nt_sim", db, start="2025-01-08", end="2025-01-09")) == 1
    with pytest.raises(ValueError):
        schema.insert_trades(j.drop(columns="source"), db)


def test_normalize_accepts_backtest_trades(mnq, bars_30d):
    from config.loader import Costs, load_yaml
    from research.backtest.bars import Bars
    from research.backtest.engine import run_backtest
    from research.strategies import build_strategy
    bars = Bars.from_df(bars_30d, mnq)
    p = load_yaml("config/strategies.yaml")["strategies"]["orb"]["params"]
    tr = run_backtest(bars, build_strategy("orb", p, mnq), Costs(1.5, 1)).trades
    j = schema.normalize(tr, "backtest")
    assert len(j) == len(tr) > 0 and (j["trading_day"] == tr["trading_day"]).all()


# ------------------------------------------------------------------ parity
def _trades(rows):
    df = pd.DataFrame(rows, columns=["entry_time", "exit_time", "side", "qty", "entry_price", "exit_price", "net_pnl"])
    df["entry_time"] = pd.to_datetime(df["entry_time"], utc=True)
    df["exit_time"] = pd.to_datetime(df["exit_time"], utc=True)
    df["instrument"], df["exit_reason"] = "MNQ", "x"
    return schema.normalize(df, "test")


BASE = [
    ("2025-01-07 15:01", "2025-01-07 15:20", 1, 1, 21000.25, 21010.25, 18.5),
    ("2025-01-08 15:05", "2025-01-08 15:07", -1, 1, 21050.00, 21060.00, -21.5),
    ("2025-01-09 15:10", "2025-01-09 15:40", 1, 1, 21100.00, 21120.00, 38.5),
]


def _shift(rows, seconds):
    return [((pd.Timestamp(r[0]) + pd.Timedelta(seconds=seconds)).isoformat(),
             (pd.Timestamp(r[1]) + pd.Timedelta(seconds=seconds)).isoformat(), *r[2:]) for r in rows]


def test_parity_match_with_constant_bar_offset():
    res = parity.compare_trades(_trades(_shift(BASE, 60)), _trades(BASE), tick_size=0.25)
    assert res.ok and res.summary["matched"] == 3 and res.summary["median_entry_offset_s"] == 60
    assert "MATCH" in parity.to_markdown(res)


def test_parity_flags_every_kind_of_difference():
    nt = list(BASE)
    nt[0] = (*nt[0][:4], 21001.00, *nt[0][5:])                    # entry 3 ticks different
    nt[1] = (*nt[1][:5], 21062.00, -25.5)                         # exit price and P&L different
    nt[2] = ("2025-01-09 16:30", "2025-01-09 16:45", 1, 1, 21100.00, 21120.00, 38.5)    # different time: unmatched
    nt.append(("2025-01-10 15:00", "2025-01-10 15:10", -1, 1, 21000.0, 20990.0, 18.5))  # extra trade
    res = parity.compare_trades(_trades(nt), _trades(BASE), tick_size=0.25)
    assert not res.ok
    assert res.summary["matched"] == 2 and res.summary["mismatched"] == 2
    assert res.summary["only_a"] == 2 and res.summary["only_b"] == 1
    probs = " | ".join(res.mismatches["problem"])
    assert "entry price differs +3.0 ticks" in probs and "exit price differs +8.0 ticks" in probs and "P&L differs" in probs
    md = parity.to_markdown(res)
    assert "MISMATCH" in md and "Trades only in ninjatrader" in md and "Trades only in python" in md


def test_parity_side_and_quantity():
    flipped = [(BASE[0][0], BASE[0][1], -1, *BASE[0][3:])]
    res = parity.compare_trades(_trades(flipped), _trades(BASE[:1]), 0.25)
    assert res.summary["matched"] == 0 and res.summary["only_a"] == 1 and res.summary["only_b"] == 1
    bigger = [(*BASE[0][:3], 2, *BASE[0][4:])]
    res = parity.compare_trades(_trades(bigger), _trades(BASE[:1]), 0.25)
    assert "quantity 2 vs 1" in res.mismatches["problem"].iloc[0]
    empty = parity.compare_trades(_trades([]), _trades(BASE), 0.25)
    assert empty.summary["only_b"] == 3 and not empty.ok


# ------------------------------------------------------------------ live vs backtest
def test_live_vs_backtest_report_explains_the_gap():
    live = list(BASE[:2])
    live[0] = (*live[0][:4], 21000.75, 21010.25, 17.5)       # long entry 2 ticks worse: -$1.00
    live.append(("2025-01-10 15:00", "2025-01-10 15:10", -1, 1, 21000.0, 20990.0, 18.5))    # extra live trade
    text, stats = compare.build_report(_trades(live), _trades(BASE), tick_size=0.25, tick_value=0.5,
                                       assumed_slippage_ticks_per_side=1)
    assert stats["only_a"] == 1 and stats["only_b"] == 1
    assert stats["slippage_cost_vs_backtest"] == pytest.approx(1.0)
    assert stats["missed_trades_pnl"] == 38.5 and stats["extra_trades_pnl"] == 18.5
    assert stats["pnl_gap"] == pytest.approx((17.5 - 21.5 + 18.5) - (18.5 - 21.5 + 38.5))
    assert abs(stats["unexplained"]) < 1e-6
    assert any("does not contain" in f for f in stats["flags"]) and any("10%" in f for f in stats["flags"])
    assert "## By trading day" in text and "2025-01-10" in text


# ------------------------------------------------------------------ telegram
class FakeResp:
    def __init__(self, code):
        self.status_code = code


class FakeSession:
    def __init__(self, codes):
        self.codes, self.calls = list(codes), []

    def post(self, url, data=None, timeout=None):
        self.calls.append((url, data))
        c = self.codes.pop(0)
        if isinstance(c, Exception):
            raise c
        return FakeResp(c)


def test_telegram_send_and_helpers():
    s = FakeSession([200, 200, 200, 200])
    n = tg.TelegramNotifier("SECRET123", "42", session=s, sleep=lambda _: None)
    assert n.send("hello").ok
    url, data = s.calls[0]
    assert url.endswith("/botSECRET123/sendMessage") and data["chat_id"] == "42" and data["text"] == "[PropKilla] hello"
    assert n.fill("MNQ", "BUY", 1, 21000.25, 1).ok and "FILL MNQ BUY 1 @ 21000.25 | position +1" in s.calls[1][1]["text"]
    assert n.kill_switch("drawdown buffer hit", "flatten and disable").ok
    assert n.incident("MissingStop", "position 1 has no stop").ok and "flatten" in s.calls[3][1]["text"]


def test_telegram_retries_and_never_leaks_token():
    s = FakeSession([RuntimeError("boom https://api.telegram.org/botSECRET123/x"), 500, 200])
    n = tg.TelegramNotifier("SECRET123", "42", session=s, sleep=lambda _: None)
    assert n.send("x").ok and len(s.calls) == 3
    s = FakeSession([RuntimeError("fail botSECRET123")] * 3)
    r = tg.TelegramNotifier("SECRET123", "42", session=s, sleep=lambda _: None).send("x")
    assert not r.ok and "SECRET123" not in r.detail and "<token>" in r.detail
    s = FakeSession([401, 200])
    r = tg.TelegramNotifier("SECRET123", "42", session=s, sleep=lambda _: None).send("x")
    assert not r.ok and len(s.calls) == 1            # a bad token is not retried


def test_telegram_unconfigured_is_a_safe_no_op(monkeypatch, capsys):
    n = tg.TelegramNotifier("", "", session=FakeSession([]))
    assert not n.configured and not n.send("x").ok
    monkeypatch.setattr(tg, "load_dotenv", lambda *a, **k: None)
    monkeypatch.delenv(tg.TOKEN_VAR, raising=False)
    monkeypatch.delenv(tg.CHAT_VAR, raising=False)
    assert tg.main(["--test"]) == 2 and "BLOCKED" in capsys.readouterr().out


def test_daily_summary_text():
    assert "No trades" in tg.format_daily_summary(pd.DataFrame())
    trades = pd.DataFrame({"net_pnl": [100.0, -40.0, 25.0], "mae_usd": [-10.0, -60.0, -5.0], "instrument": ["MNQ", "MNQ", "MES"]})
    text = tg.format_daily_summary(trades, "2026-12-01")
    assert "Trades: 3" in text and "Net: +85.00" in text and "Win rate: 67%" in text and "MNQ +60" in text
