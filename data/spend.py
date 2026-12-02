"""Data-spend guard: Connor's hard limits on paid data, a ledger of every purchase, and docs/DATA_SPEND.md.

Rules (config/data_spend.yaml, set by Connor):
  * total spend never exceeds the project cap, and never exceeds the available credits
  * any single download estimated above `ask_above_usd` needs Connor's explicit approval
  * a date range that was already bought is never bought again (the ledger records what was bought)
The ledger (data/spend_ledger.json) is committed to git so the running total survives; the data itself is not.
Amounts are Databento's own cost estimates (metadata.get_cost). The portal balance is the final word.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from config.loader import ROOT, load_yaml

CONFIG = "config/data_spend.yaml"
LEDGER = ROOT / "data" / "spend_ledger.json"
DOC = ROOT / "docs" / "DATA_SPEND.md"


class SpendLimitError(RuntimeError):
    pass


def load_limits(path: str | Path = CONFIG) -> dict:
    raw = load_yaml(path)
    credits = float(raw["credits_usd"])
    cap = raw.get("project_cap_usd")
    return {"credits_usd": credits, "project_cap_usd": None if cap is None else float(cap),
            "ask_above_usd": float(raw["ask_above_usd"]), "credits_expire": raw.get("credits_expire"),
            # the ceiling is the cap, and never more than the credits (no paid usage)
            "ceiling_usd": credits if cap is None else min(float(cap), credits)}


def read_ledger(path: Path = LEDGER) -> list[dict]:
    return json.loads(Path(path).read_text(encoding="utf-8")) if Path(path).exists() else []


def spent(entries: list[dict]) -> float:
    return round(sum(float(e["cost_usd"]) for e in entries), 6)


def missing_ranges(entries: list[dict], symbol: str, schema: str, start: str, end: str) -> list[tuple[str, str]]:
    """Parts of [start, end) not yet bought for this symbol and schema. Dates are 'YYYY-MM-DD', end exclusive."""
    s, e = pd.Timestamp(start), pd.Timestamp(end)
    if e <= s:
        raise ValueError("end must be after start")
    have = sorted((pd.Timestamp(x["start"]), pd.Timestamp(x["end"])) for x in entries
                  if x["symbol"] == symbol and x["schema"] == schema)
    out, cur = [], s
    for a, b in have:
        if b <= cur or a >= e:
            continue
        if a > cur:
            out.append((cur, a))
        cur = max(cur, b)
        if cur >= e:
            break
    if cur < e:
        out.append((cur, e))
    return [(a.strftime("%Y-%m-%d"), b.strftime("%Y-%m-%d")) for a, b in out]


def check(estimate_usd: float, entries: list[dict], limits: dict, approved_up_to: float | None) -> None:
    """Raise SpendLimitError unless this purchase is allowed. `approved_up_to` is Connor's approval for this run."""
    done = spent(entries)
    if done + estimate_usd > limits["ceiling_usd"] + 1e-9:
        raise SpendLimitError(
            f"REFUSED: estimated ${estimate_usd:.2f} plus ${done:.2f} already spent exceeds the ceiling of "
            f"${limits['ceiling_usd']:.2f} (project cap / available credits). This limit cannot be overridden "
            f"from the command line; Connor changes it in {CONFIG}.")
    if estimate_usd > limits["ask_above_usd"] + 1e-9 and (approved_up_to is None or estimate_usd > approved_up_to + 1e-9):
        raise SpendLimitError(
            f"REFUSED: estimated ${estimate_usd:.2f} is above the ${limits['ask_above_usd']:.2f} ask-first limit. "
            f"Nothing was downloaded. Re-run with --allow-cost-over only after Connor approves this spend.")


def record(entry: dict, path: Path = LEDGER, doc: Path | None = DOC, limits: dict | None = None) -> list[dict]:
    entries = read_ledger(path)
    entries.append({"when": datetime.now(timezone.utc).isoformat(timespec="seconds"), **entry})
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(entries, indent=1), encoding="utf-8")
    if doc is not None:
        write_doc(entries, limits or load_limits(), doc)
    return entries


def write_doc(entries: list[dict], limits: dict, doc: Path = DOC) -> None:
    done = spent(entries)
    cap = limits["project_cap_usd"]
    L = ["# DATA SPEND", "",
         "Written by `data/spend.py` after every download. Do not edit by hand; the source is "
         "`data/spend_ledger.json`. Amounts are Databento cost estimates taken just before each download; "
         "the portal balance is the final word.", "",
         "| | USD |", "|---|---|",
         f"| Databento historical credits (expire about {limits.get('credits_expire')}) | {limits['credits_usd']:.2f} |",
         f"| Project spend cap (Connor) | {'NOT SET' if cap is None else format(cap, '.2f')} |",
         f"| Ceiling enforced in code | {limits['ceiling_usd']:.2f} |",
         f"| Ask Connor before any single download above | {limits['ask_above_usd']:.2f} |",
         f"| **Spent so far** | **{done:.2f}** |",
         f"| **Remaining under the ceiling** | **{limits['ceiling_usd'] - done:.2f}** |",
         f"| Remaining credits | {limits['credits_usd'] - done:.2f} |", "",
         "## Purchases", "", "| When (UTC) | Market | Schema | From | To (exclusive) | Rows | Cost USD | Note |",
         "|---|---|---|---|---|---|---|---|"]
    for e in entries:
        L.append(f"| {e['when']} | {e['symbol']} | {e['schema']} | {e['start']} | {e['end']} | "
                 f"{e.get('rows', '')} | {float(e['cost_usd']):.4f} | {e.get('note', '')} |")
    if not entries:
        L.append("| (none yet) | | | | | | | |")
    Path(doc).write_text("\n".join(L) + "\n", encoding="utf-8")
