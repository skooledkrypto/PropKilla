"""Ranked research report (Markdown + self-contained HTML).

Ranking is by EV per evaluation attempt. Each row shows the zero-edge baselines beside the strategy's own
pass rate, and a gate column checked against config/thresholds.yaml. A row meeting the gates is NOT a
recommendation: the thresholds are placeholders, and the decision is Connor's.
"""
from __future__ import annotations

import html
import math

GATE_LABELS = {
    "oos_trades": "enough OOS trades", "oos_profit": "OOS profit after costs", "pass_rate": "MC pass rate",
    "edge_over_zero_edge": "beats zero-edge by margin", "deflated_sharpe": "Deflated Sharpe",
    "pbo": "PBO", "positive_ev": "EV > 0", "flat_by": "flat by the firm's cut-off time",
}
RULE_LABELS = {
    "max_contracts_unit": "contract limit unit", "drawdown_lock": "drawdown lock at start balance",
    "eod_breach_check": "intraday dip below EOD floor", "flatten_by": "flat-by time",
}
FLAG_TEXT = {"generous_only": "PASSES ONLY UNDER THE GENEROUS RULE READING",
             "strict_only": "passes only under the strict rule reading"}


def _f(v, fmt="{:,.0f}", na="n/a"):
    if v is None or (isinstance(v, float) and (math.isnan(v) or math.isinf(v))):
        return "inf" if isinstance(v, float) and math.isinf(v) else na
    return fmt.format(v)


def _pct(v):
    return _f(v, "{:.1%}")


def flat_rows(out: dict) -> list[dict]:
    rows = []
    for r in out["results"]:
        for f in r["firms"]:
            failed = [GATE_LABELS[k] for k, v in f["gates"].items() if k != "all" and v is False]
            unknown = [GATE_LABELS[k] for k, v in f["gates"].items() if k != "all" and v is None]
            rows.append({
                "strategy": r["strategy"], "market": r["market"], "firm": f["firm"],
                "oos_trades": r["summary"]["trades"], "oos_net": r["summary"]["net_pnl"],
                "dsr": r["dsr"].get("dsr"), "pbo": r["pbo"].get("pbo"),
                "pass": f["pass_rate"], "ci": f["pass_rate_ci95"], "matched": f["matched_zero_edge_pass_rate"],
                "random": f["random_entry_pass_rate"], "edge": f["edge_over_matched"], "blow": f["blow_rate"],
                "timeout": f["timeout_rate"], "cost_per_pass": f["cost_per_pass"], "ev": f["ev_per_attempt"],
                "matched_ev": f["matched_zero_edge_ev"], "gates_all": f["gates"]["all"], "failed": failed,
                "unknown": unknown, "verified": f["verified"],
                "generous": f.get("generous"), "rule_effects": f.get("rule_effects") or {},
                "reading_flag": f.get("reading_flag"), "reading_flips": f.get("reading_flips") or [],
            })
    rows.sort(key=lambda x: (-(x["ev"] if x["ev"] is not None and not math.isnan(x["ev"]) else -1e18), -x["edge"]))
    return rows


def _verdict(row: dict) -> str:
    parts = []
    if row.get("reading_flag"):
        parts.append(FLAG_TEXT[row["reading_flag"]])
    elif row.get("reading_flips"):
        parts.append("rule reading changes: " + ", ".join(GATE_LABELS[k] for k in row["reading_flips"]))
    if row["gates_all"]:
        return "; ".join(["meets placeholder gates (strict reading)"] + parts)
    if row["failed"]:
        parts.append("fails: " + ", ".join(row["failed"]))
    if row["unknown"]:
        parts.append("cannot assess: " + ", ".join(row["unknown"]))
    return "; ".join(parts)


HEAD = ["#", "Strategy", "Market", "Firm profile", "OOS trades", "OOS net $", "DSR", "PBO", "Pass % (strict rules)",
        "95% CI", "Pass % (generous rules)", "Zero-edge (matched) pass %", "Zero-edge (random) pass %",
        "Edge vs zero-edge", "Blow %", "Timeout %", "Cost per pass $", "EV per attempt $ (strict rules)",
        "EV per attempt $ (generous rules)", "Zero-edge EV $", "Gates"]
COL = {name: i for i, name in enumerate(HEAD)}


def _cells(i: int, r: dict) -> list[str]:
    g = r.get("generous")
    return [str(i), r["strategy"], r["market"], r["firm"] + ("" if r["verified"] is True else " (unverified)"),
            _f(r["oos_trades"]), _f(r["oos_net"]), _f(r["dsr"], "{:.2f}"), _f(r["pbo"], "{:.2f}"),
            _pct(r["pass"]), f"{_pct(r['ci'][0])} to {_pct(r['ci'][1])}",
            _pct(g["pass_rate"]) if g else "same", _pct(r["matched"]), _pct(r["random"]),
            _f(r["edge"] * 100, "{:+.1f} pp"), _pct(r["blow"]), _pct(r["timeout"]), _f(r["cost_per_pass"]),
            _f(r["ev"]), _f(g["ev_per_attempt"]) if g else "same", _f(r["matched_ev"]), _verdict(r)]


def _headline(out: dict, rows: list[dict]) -> list[str]:
    n_ok = sum(r["gates_all"] for r in rows)
    lines = [f"- {len(out['results'])} strategy x market combinations, {len(out['firms'])} firm profiles, "
             f"{len(rows)} rows.",
             f"- Distinct parameter variants tested so far on '{out['source']}' data (cumulative, used as the "
             f"Deflated Sharpe trial count): **{out['n_trials_total']}**.",
             f"- Rows meeting every placeholder gate under the strict rule reading: **{n_ok} of {len(rows)}**.",
             f"- Rows meeting the gates ONLY under the generous reading of unconfirmed firm rules: "
             f"**{sum(r.get('reading_flag') == 'generous_only' for r in rows)}**."]
    if rows:
        beat = sum(r["edge"] > 0 for r in rows)
        lines.append(f"- Rows whose pass rate is above their matched zero-edge baseline at all: {beat} of {len(rows)} "
                     f"(about half is what pure noise produces).")
    hold = "UNLOCKED in this run" if out.get("holdout_unlocked") else "locked, not used"
    lines.append(f"- Holdout ({out['config']['validation']['holdout_frac']:.0%} of days): {hold}.")
    return lines


def _readings_section(out: dict, rows: list[dict]) -> list[str]:
    """Unconfirmed firm rules: the strict and generous readings side by side."""
    firms = {fid: f for fid, f in out["firms"].items() if f.get("unknown_rules")}
    if not firms:
        return []
    L = ["", "## Unconfirmed firm rules: both readings side by side", "",
         "The firm has not confirmed these rules, so every result is simulated twice. Headline numbers and gates use "
         "the strict reading. A result that needs the generous reading is flagged. 'Generous' means kinder to "
         "the account for the drawdown rules; a larger contract limit only matters when a strategy trades more "
         "contracts than the strict limit, and it can raise the blow rate.", "",
         "| Profile | Rule | Strict reading | Generous reading |", "|---|---|---|---|"]
    for fid, f in firms.items():
        for rule, o in f["unknown_rules"].items():
            L.append(f"| {fid} | {RULE_LABELS.get(rule, rule)} | {o['strict']} | {o['generous']} |")
    rules = [r for r in RULE_LABELS if any(r in f["unknown_rules"] for f in firms.values())]
    rules += sorted({r for f in firms.values() for r in f["unknown_rules"]} - set(rules))
    head = (["Strategy", "Market", "Firm profile", "Pass % strict", "Pass % generous", "EV $ strict", "EV $ generous",
             "Gates strict", "Gates generous"]
            + [f"Pass % if only '{RULE_LABELS.get(r, r)}' is generous" for r in rules] + ["Flag"])
    L += ["", "| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    for r in rows:
        g = r.get("generous")
        if not g:
            continue
        cells = [r["strategy"], r["market"], r["firm"], _pct(r["pass"]), _pct(g["pass_rate"]), _f(r["ev"]),
                 _f(g["ev_per_attempt"]), "met" if r["gates_all"] else "not met",
                 "met" if g["gates"]["all"] else "not met"]
        for rule in rules:
            e = r["rule_effects"].get(rule)
            if e is None:
                cells.append("n/a")
            elif "pass_rate" in e:
                cells.append(f"{_pct(e['pass_rate'])} ({_f(e['pass_rate_change'] * 100, '{:+.1f} pp')})")
            else:
                cells.append(e["note"].split(":")[0])
        cells.append(FLAG_TEXT.get(r.get("reading_flag"), ""))
        L.append("| " + " | ".join(cells) + " |")
    return L


def to_markdown(out: dict) -> str:
    rows = flat_rows(out)
    L = [f"# PropKilla research report", "", f"Generated {out['generated']} | data source: **{out['source']}** | "
         f"runtime {out['runtime_seconds']}s", ""]
    if out["warnings"]:
        L += ["## Read this first", ""] + [f"- **{w}**" if w.startswith(("SYNTHETIC", "HOLDOUT")) else f"- {w}"
                                           for w in out["warnings"]] + [""]
    L += ["## Summary", ""] + _headline(out, rows) + [""]
    L += ["## Ranked results (by EV per evaluation attempt)", "",
          "Pass % means nothing alone: compare it with the two zero-edge columns. 'Matched' flips the direction of "
          "the strategy's own trades; 'random' is the random-entry strategy on the same market.", "",
          "| " + " | ".join(HEAD) + " |", "|" + "---|" * len(HEAD)]
    L += ["| " + " | ".join(_cells(i, r)) + " |" for i, r in enumerate(rows, 1)]
    L += _readings_section(out, rows)
    L += ["", "## Firm profiles used", "", "| Profile | Verified | Target | Max drawdown | Type | Consistency | Min days | Contracts |",
          "|---|---|---|---|---|---|---|---|"]
    for fid, f in out["firms"].items():
        L.append(f"| {fid} | {f['verified']} | {_f(f['profit_target'])} | {_f(f['max_drawdown'])} | {f['drawdown_type']} | "
                 f"{_f(f['consistency_pct'], '{:.0%}')} | {f['min_trading_days']} | {f['contract_limit']} ({f['contract_unit']}) |")
    L += ["", "## Zero-edge baseline (random entry) by market", "",
          "| Market | Trades | Net $ | Avg trade $ | " + " | ".join(f"{fid} pass %" for fid in out["firms"]) + " |",
          "|---|---|---|---|" + "---|" * len(out["firms"])]
    for sym, b in out["baselines"].items():
        s = b["summary"]
        L.append(f"| {sym} | {s['trades']} | {_f(s['net_pnl'])} | {_f(s['avg_trade'], '{:.2f}')} | "
                 + " | ".join(_pct(b["firms"][fid]["pass_rate"]) for fid in out["firms"]) + " |")
    L += ["", "## Per strategy x market detail", ""]
    for r in out["results"]:
        s, d, p, m = r["summary"], r["dsr"], r["pbo"], r["reshuffle"]
        L += [f"### {r['strategy']} on {r['market']}", "",
              f"- Out-of-sample: {s['trades']} trades over {r['oos_days']} days, net {_f(s['net_pnl'])}, "
              f"avg trade {_f(s['avg_trade'], '{:.2f}')}, win rate {_pct(s['win_rate'])}, profit factor "
              f"{_f(s['profit_factor'], '{:.2f}')}, t-stat {_f(s['t_stat'], '{:.2f}')}, costs paid {_f(s['costs'])}.",
              f"- Sharpe (annualised) {_f(s['sharpe_annual'], '{:.2f}')}; PSR {_f(d.get('psr'), '{:.2f}')}; "
              f"**Deflated Sharpe {_f(d.get('dsr'), '{:.2f}')}** against a best-of-{d.get('n_trials')} noise benchmark.",
              f"- **PBO {_f(p.get('pbo'), '{:.2f}')}** over {r['n_variants']} variants "
              f"({p.get('n_splits', 0)} CSCV splits){'; ' + p['reason'] if p.get('reason') else ''}.",
              f"- Worst trade excursion {_f(s['worst_mae'])}; worst intra-trade swing {_f(s['worst_intra_dd'])}; "
              f"closed-trade max drawdown {_f(s['max_drawdown'])}."]
        if m.get("n_sims"):
            L.append(f"- Bootstrap of trade order ({m['n_sims']} sims): final P&L 5%/50%/95% = {_f(m['final_p05'])} / "
                     f"{_f(m['final_p50'])} / {_f(m['final_p95'])}; P(profit) {_pct(m['prob_profit'])}; "
                     f"max drawdown 50%/95%/99% = {_f(m['mdd_p50'])} / {_f(m['mdd_p95'])} / {_f(m['mdd_p99'])}.")
        if r["stability"]:
            st = r["stability"]
            L.append(f"- Sensitivity ({r['sensitivity']['x']} x {r['sensitivity']['y']}): best cell {_f(st['best'])}, "
                     f"neighbour mean {_f(st['neighbour_mean'])}, neighbour ratio {_f(st['neighbour_ratio'], '{:.2f}')} "
                     f"(near 1 = plateau, low or negative = isolated spike), {_pct(st['frac_positive'])} of cells profitable.")
        if r["holdout"]:
            h = r["holdout"]
            L.append(f"- **Holdout** ({r['holdout_days']} days, params {h['params']}): {h['trades']} trades, net "
                     f"{_f(h['net_pnl'])}, Sharpe (annualised) {_f(h['sharpe_annual'], '{:.2f}')}.")
        for f in r["firms"]:
            if f.get("hold_rule"):
                hr = f["hold_rule"]
                L.append(f"- {f['firm']} hold-time payout rule: {_pct(hr['frac_trades'])} of trades and "
                         f"{_pct(hr['frac_profit'])} of profit from trades held long enough: "
                         f"{'ok' if hr['ok'] else 'FAILS'}.")
        if r["sensitivity"]:
            sv = r["sensitivity"]
            L += ["", f"Research-period net P&L by {sv['y']} (rows) and {sv['x']} (columns):", "",
                  "| | " + " | ".join(str(c) for c in sv["columns"]) + " |", "|---|" + "---|" * len(sv["columns"])]
            L += [f"| {idx} | " + " | ".join(_f(v) for v in row) + " |" for idx, row in zip(sv["index"], sv["values"])]
        L.append("")
    L += ["## How to read this", "",
          "- **OOS** = out of sample: trades from walk-forward test windows only, with parameters chosen on earlier data.",
          "- **DSR** (Deflated Sharpe): probability the Sharpe is real after correcting for how many variants were tried. "
          "Below 0.95 means it is not distinguishable from the best of that many random tries.",
          "- **PBO**: probability of backtest overfitting. Around 0.5 means picking the best variant in sample tells you "
          "nothing about out of sample.",
          "- **Strict / generous rules**: where the firm has not confirmed a rule, strict is the reading that is "
          "harder on the account (or the smaller contract limit). Gates are judged on the strict reading.",
          "- **EV per attempt** = pass rate x (expected funded payouts - activation fee) - expected evaluation fees.",
          "- Fills are conservative (stop first when stop and target share a bar, limits need a trade-through, gaps fill "
          "at the open). See research/backtest/engine.py.", ""]
    return "\n".join(L)


CSS = """
:root{--bg:#fbfbfa;--fg:#1c1c1a;--muted:#62625c;--line:#dcdcd6;--card:#fff;--warn:#8a4b00;--warnbg:#fff4de;--good:#0f6b3a;--bad:#a12a2a}
@media (prefers-color-scheme: dark){:root{--bg:#161614;--fg:#e9e9e4;--muted:#a2a29a;--line:#34342f;--card:#1e1e1b;--warn:#ffcf87;--warnbg:#3a2c12;--good:#6fd49b;--bad:#f08b8b}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--fg);font:15px/1.5 system-ui,Segoe UI,sans-serif}
main{max-width:1500px;margin:0 auto;padding:24px 16px 64px}h1{font-size:26px;margin:0 0 4px}h2{font-size:19px;margin:36px 0 10px}
h3{font-size:16px;margin:26px 0 8px}.meta{color:var(--muted)}.warn{background:var(--warnbg);color:var(--warn);border-radius:8px;padding:12px 16px;margin:16px 0}
.warn li{margin:4px 0}.scroll{overflow-x:auto;border:1px solid var(--line);border-radius:8px;background:var(--card)}
table{border-collapse:collapse;width:100%;font-size:13px}th,td{padding:6px 10px;border-bottom:1px solid var(--line);text-align:right;white-space:nowrap}
th{background:var(--card);position:sticky;top:0;font-weight:600;white-space:normal;vertical-align:bottom}td.l,th.l{text-align:left}td.wrap{white-space:normal;min-width:240px;text-align:left}
tr:last-child td{border-bottom:0}.good{color:var(--good)}.bad{color:var(--bad)}.base{color:var(--muted)}ul{padding-left:20px}
"""


def _table(head: list[str], body: list[list[str]], left: int = 1, wrap_last: bool = False) -> str:
    def td(j, v, n):
        cls = "wrap" if wrap_last and j == n - 1 else ("l" if j < left else "")
        return f"<td class='{cls}'>{v}</td>"
    h = "".join(f"<th class='{'l' if j < left else ''}'>{html.escape(c)}</th>" for j, c in enumerate(head))
    b = "".join("<tr>" + "".join(td(j, v, len(row)) for j, v in enumerate(row)) + "</tr>" for row in body)
    return f"<div class='scroll'><table><thead><tr>{h}</tr></thead><tbody>{b}</tbody></table></div>"


def to_html(out: dict) -> str:
    e = html.escape
    rows = flat_rows(out)
    P = [f"<!doctype html><html lang='en'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'>"
         f"<title>PropKilla research report</title><style>{CSS}</style></head><body><main>",
         "<h1>PropKilla research report</h1>",
         f"<div class='meta'>Generated {e(out['generated'])} · data source: <b>{e(out['source'])}</b> · runtime {out['runtime_seconds']}s</div>"]
    if out["warnings"]:
        P.append("<div class='warn'><b>Read this first</b><ul>" + "".join(f"<li>{e(w)}</li>" for w in out["warnings"]) + "</ul></div>")
    P.append("<h2>Summary</h2><ul>" + "".join(f"<li>{e(l[2:]).replace('**', '')}</li>" for l in _headline(out, rows)) + "</ul>")
    P.append("<h2>Ranked results (by EV per evaluation attempt)</h2><p class='meta'>Pass % means nothing alone: compare it "
             "with the two zero-edge columns. Meeting the gates is not a recommendation; the thresholds are placeholders.</p>")
    body = []
    for i, r in enumerate(rows, 1):
        c = [e(x) for x in _cells(i, r)]
        k = COL["Edge vs zero-edge"]
        c[k] = f"<span class='{'good' if r['edge'] > 0 else 'bad'}'>{c[k]}</span>"
        for name in ("Zero-edge (matched) pass %", "Zero-edge (random) pass %", "Zero-edge EV $"):
            c[COL[name]] = f"<span class='base'>{c[COL[name]]}</span>"
        ok = r["gates_all"] and not r.get("reading_flag")
        c[COL["Gates"]] = f"<span class='{'good' if ok else 'bad'}'>{c[COL['Gates']]}</span>"
        body.append(c)
    P.append(_table(HEAD, body, left=4, wrap_last=True))

    md = to_markdown(out)
    title = "Unconfirmed firm rules: both readings side by side"
    if "## " + title in md:
        sec = md.split("## " + title, 1)[1].split("## Firm profiles used", 1)[0]
        P.append(f"<h2>{title}</h2>" + _md_block(sec))
    P.append("<h2>Firm profiles used</h2>")
    P.append(_table(["Profile", "Verified", "Target", "Max drawdown", "Type", "Consistency", "Min days", "Contracts"],
                    [[e(fid), e(str(f["verified"])), _f(f["profit_target"]), _f(f["max_drawdown"]), e(f["drawdown_type"]),
                      _f(f["consistency_pct"], "{:.0%}"), str(f["min_trading_days"]),
                      e(f"{f['contract_limit']} ({f['contract_unit']})")] for fid, f in out["firms"].items()]))
    P.append("<h2>Zero-edge baseline (random entry) by market</h2>")
    P.append(_table(["Market", "Trades", "Net $", "Avg trade $"] + [f"{fid} pass %" for fid in out["firms"]],
                    [[e(sym), str(b["summary"]["trades"]), _f(b["summary"]["net_pnl"]), _f(b["summary"]["avg_trade"], "{:.2f}")]
                     + [_pct(b["firms"][fid]["pass_rate"]) for fid in out["firms"]] for sym, b in out["baselines"].items()]))

    P.append("<h2>Per strategy x market detail</h2>")
    detail = md.split("## Per strategy x market detail", 1)[1].split("## How to read this", 1)
    P.append(_md_block(detail[0]))
    P.append("<h2>How to read this</h2>" + _md_block(detail[1]))
    P.append("</main></body></html>")
    return "\n".join(P)


def _md_block(md: str) -> str:
    """Tiny Markdown subset -> HTML (headings, bullets, tables, paragraphs, **bold**)."""
    import re
    e = html.escape
    bold = lambda s: re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", e(s))
    out, lines, i = [], md.strip("\n").split("\n"), 0
    while i < len(lines):
        ln = lines[i]
        if ln.startswith("### "):
            out.append(f"<h3>{e(ln[4:])}</h3>")
        elif ln.startswith("- "):
            items = []
            while i < len(lines) and lines[i].startswith("- "):
                items.append(f"<li>{bold(lines[i][2:])}</li>")
                i += 1
            out.append("<ul>" + "".join(items) + "</ul>")
            continue
        elif ln.startswith("|"):
            tbl = []
            while i < len(lines) and lines[i].startswith("|"):
                tbl.append([c.strip() for c in lines[i].strip("|").split("|")])
                i += 1
            out.append(_table(tbl[0], [[e(c) for c in r] for r in tbl[2:]]))
            continue
        elif ln.strip():
            out.append(f"<p>{bold(ln)}</p>")
        i += 1
    return "\n".join(out)
