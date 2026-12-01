"""Telegram notifier (Python side).

The live bot sends its own alerts from inside NinjaTrader (live/ninjascript/Core/PkLogging.cs), so there is
no Python process in the live path. This module is for everything around it: daily summaries from the
journal, research-run notifications, and testing that the bot token works.

The token is read from the gitignored .env (TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID). It is never printed, and
it is scrubbed from any error text.

    uv run python -m alerts.telegram --test
"""
from __future__ import annotations

import argparse
import os
import sys
import time
from dataclasses import dataclass

import pandas as pd
import requests
from dotenv import load_dotenv

from config.loader import ROOT

TOKEN_VAR, CHAT_VAR = "TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID"
MAX_LEN = 3800


@dataclass
class SendResult:
    ok: bool
    detail: str = ""


class TelegramNotifier:
    def __init__(self, token: str | None = None, chat_id: str | None = None, session=None, tag: str = "PropKilla",
                 retries: int = 2, timeout: float = 10.0, sleep=time.sleep):
        if token is None or chat_id is None:
            load_dotenv(ROOT / ".env")
        self._token = (token if token is not None else os.environ.get(TOKEN_VAR, "")).strip()
        self.chat_id = (chat_id if chat_id is not None else os.environ.get(CHAT_VAR, "")).strip()
        self.session = session or requests
        self.tag, self.retries, self.timeout, self._sleep = tag, retries, timeout, sleep

    @property
    def configured(self) -> bool:
        return bool(self._token and self.chat_id)

    def _scrub(self, text: str) -> str:
        return text.replace(self._token, "<token>") if self._token else text

    def send(self, text: str) -> SendResult:
        if not self.configured:
            return SendResult(False, f"not configured: set {TOKEN_VAR} and {CHAT_VAR} in .env")
        body = f"[{self.tag}] {text}"[:MAX_LEN]
        url = f"https://api.telegram.org/bot{self._token}/sendMessage"
        last = ""
        for attempt in range(self.retries + 1):
            try:
                r = self.session.post(url, data={"chat_id": self.chat_id, "text": body,
                                                 "disable_web_page_preview": "true"}, timeout=self.timeout)
                if r.status_code == 200:
                    return SendResult(True, "sent")
                last = f"HTTP {r.status_code}"
                if r.status_code in (400, 401, 403, 404):      # bad token / chat id: retrying will not help
                    break
            except Exception as e:  # network errors must never crash the caller
                last = self._scrub(f"{type(e).__name__}: {e}")
            if attempt < self.retries:
                self._sleep(1.5 * (attempt + 1))
        return SendResult(False, last)

    # ---- message helpers
    def fill(self, instrument: str, side: str, qty: int, price: float, position: int) -> SendResult:
        return self.send(f"FILL {instrument} {side} {qty} @ {price} | position {position:+d}")

    def kill_switch(self, reason: str, action: str) -> SendResult:
        return self.send(f"KILL SWITCH ({action}): {reason}")

    def incident(self, kind: str, detail: str) -> SendResult:
        return self.send(f"INCIDENT {kind}: {detail}\nAction: cancel all, flatten, disable. Check the account now.")

    def daily_summary(self, trades: pd.DataFrame, day=None) -> SendResult:
        return self.send(format_daily_summary(trades, day))


def format_daily_summary(trades: pd.DataFrame, day=None) -> str:
    title = f"Daily summary {day}" if day is not None else "Daily summary"
    if trades is None or not len(trades):
        return f"{title}\nNo trades."
    net = trades["net_pnl"].astype(float)
    lines = [title, f"Trades: {len(trades)}  |  Net: {net.sum():+,.2f}  |  Win rate: {(net > 0).mean():.0%}",
             f"Best: {net.max():+,.2f}  |  Worst: {net.min():+,.2f}"]
    if "mae_usd" in trades and trades["mae_usd"].notna().any():
        lines.append(f"Worst excursion: {trades['mae_usd'].min():,.2f}")
    if "instrument" in trades:
        per = trades.groupby("instrument")["net_pnl"].sum()
        lines.append("By market: " + ", ".join(f"{k} {v:+,.0f}" for k, v in per.items()))
    return "\n".join(lines)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Telegram notifier")
    ap.add_argument("--test", action="store_true", help="send a test message (never prints the token)")
    args = ap.parse_args(argv)
    n = TelegramNotifier()
    if not n.configured:
        print(f"BLOCKED: {TOKEN_VAR} / {CHAT_VAR} are not set in .env (see docs/CONNOR_TODO.md)")
        return 2
    if args.test:
        r = n.send("test message: the Telegram token and chat id work.")
        print("Telegram: OK (message sent)" if r.ok else f"Telegram: FAILED ({r.detail})")
        return 0 if r.ok else 1
    ap.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
