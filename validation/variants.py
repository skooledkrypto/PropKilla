"""Variant ledger: a persistent count of every distinct parameter set ever backtested.

The Deflated Sharpe needs the number of trials. Forgetting earlier attempts makes a lucky result look
significant, so the count is cumulative across runs and stored on disk (research/variant_ledger.json).
Keys are "<data source>/<strategy>/<instrument>", so synthetic plumbing runs do not pollute real research.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from config.loader import ROOT

DEFAULT_LEDGER = ROOT / "research" / "variant_ledger.json"


def variant_hash(params: dict, context: dict | None = None) -> str:
    blob = json.dumps({"params": params, "context": context or {}}, sort_keys=True, default=str)
    return hashlib.sha256(blob.encode()).hexdigest()[:16]


class VariantLedger:
    def __init__(self, path: str | Path | None = DEFAULT_LEDGER):
        self.path = Path(path) if path else None
        self.data: dict[str, list[str]] = {}
        if self.path and self.path.exists():
            self.data = json.loads(self.path.read_text(encoding="utf-8"))

    @staticmethod
    def key(source: str, strategy: str, instrument: str) -> str:
        return f"{source}/{strategy}/{instrument}"

    def record(self, source: str, strategy: str, instrument: str, param_sets: list[dict],
               context: dict | None = None) -> int:
        """Add variants (duplicates are ignored) and return the cumulative distinct count for the key."""
        k = self.key(source, strategy, instrument)
        seen = set(self.data.get(k, []))
        seen.update(variant_hash(p, context) for p in param_sets)
        self.data[k] = sorted(seen)
        return len(seen)

    def count(self, source: str, strategy: str, instrument: str) -> int:
        return len(self.data.get(self.key(source, strategy, instrument), []))

    def count_strategy(self, source: str, strategy: str) -> int:
        """Distinct variants of a strategy across ALL instruments (the honest trial count when the best market is picked)."""
        return sum(len(v) for k, v in self.data.items() if k.startswith(f"{source}/{strategy}/"))

    def total(self, source: str) -> int:
        return sum(len(v) for k, v in self.data.items() if k.startswith(f"{source}/"))

    def save(self) -> None:
        if self.path:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps(self.data, indent=1, sort_keys=True), encoding="utf-8")
