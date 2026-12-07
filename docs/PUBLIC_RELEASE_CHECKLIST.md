# Public release checklist

Steps to publish a portfolio-safe public version of PropKilla later. Nothing here has been done. The private repo
stays as the full record; the public version is a **separate repo with fresh history**.

## 1. Start from a clean copy, not from this history

- [ ] Do not make the private repo public and do not push its history. The 40-odd commits hold personal paths,
      internal notes and a pointer to where an old secret sits in the previous bot's history.
- [ ] Export the current tree into a new folder (`git archive HEAD | tar -x -C ../propkilla-public`), run
      `git init` there, and work through the rest of this list before the first commit.

## 2. Secrets

- [ ] **Rotate the old Tradovate secret first.** It is still open housekeeping. Publishing anything related while
      it is live is an avoidable risk.
- [ ] Confirm `.env` is absent. Keep `.env.example` only if it holds names and no values.
- [ ] Remove or rewrite `docs/PRIOR_BOT_REVIEW.md`: it names the file, line and commit where the old bot's secret
      was stored, and lists its environment variable names.
- [ ] Run a secret scanner over the new folder (`gitleaks detect --no-git` or `trufflehog filesystem .`) and read
      every hit.
- [ ] Search for account numbers, API keys, Telegram bot tokens and chat IDs: `git grep -nIiE "key|secret|token|password|chat_id"`.

## 3. Purchased and third-party data

- [ ] No `data/store/` (Databento bars and ticks, Kronos weights, the VIX and Treasury files). It is gitignored;
      confirm it is not in the export.
- [ ] Read Databento's licence terms on derived data before publishing anything computed from their data. The
      cautious choice: leave out `research/runs/**/oos_*.csv` (trade lists with prices and times) and
      `research/runs/**/orderflow_pilot.json`; keep summary numbers in the reports.
- [ ] Decide whether `data/spend_ledger.json` and `docs/DATA_SPEND.md` stay (they show purchase history, not data).

## 4. Reference repos and borrowed ideas

- [ ] No `reference/` clones (gitignored; keep `reference/README.md` as a list of links only).
- [ ] Nothing from the old bot (`reference/NinjaKing`): no code, no architecture notes beyond one sentence.
- [ ] Keep attribution where a formula or method came from a repo or paper (`docs/REFERENCE_NOTES.md`, the idea
      banks): Vibe-Trading alpha formulas (MIT), day-trader-skill's Time Machine method (MIT), Kronos (MIT), the
      papers cited in the idea banks. Add a `NOTICE` or "Credits" section.
- [ ] Check that no file was copied from a repo without a licence (those were read-only by project rule).

## 5. Personal and internal material

- [ ] Remove personal paths (`C:\Users\...`) from `docs/CONNOR_TODO.md` and anywhere else: `git grep -nI "Users"`.
- [ ] Decide what to do with names: the docs name the owner throughout. Either keep a first name or replace it
      with "the owner".
- [ ] Leave out or trim internal working files: `CLAUDE.md`, `docs/PROGRESS.md`, `docs/DECISIONS_NEEDED.md`,
      `docs/CONNOR_TODO.md`, `docs/KNOWN_ISSUES.md`. A short `docs/DECISIONS.md` with the main decisions reads
      better in a portfolio.
- [ ] Remove firm-account history (which firms were used before, why accounts ended).
- [ ] Set the git author name and email for the public repo to what should be visible (GitHub's no-reply address
      hides the real email).

## 6. Licence

- [ ] Choose one and add `LICENSE`:
  - **MIT**: simplest; anyone may reuse with credit. Fits a portfolio piece.
  - **Apache-2.0**: like MIT plus a patent grant.
  - **No licence / "all rights reserved"**: people may read but not reuse. Fits if the code should be shown only.
- [ ] Add a disclaimer: research code, not financial advice, no strategy in it passed its own tests.

## 7. README for the public version

Rewrite `README.md` to lead with what a reader should notice:

- [ ] **One-paragraph honest summary**: 580 pre-registered tests over four rounds, none passed, and why that is the
      result worth showing (link `docs/FINAL_SUMMARY.md`).
- [ ] **The pipeline**: data, backtester, staged funnel, validation, prop-rules simulator, book simulator, with a
      diagram.
- [ ] **Look-ahead guards**: fills at the next bar's open; a causality test for every setup (trades must not change
      when later data is removed); the holdout dropped in code before any bar is loaded; outside data used only
      after its date.
- [ ] **Overfitting controls**: pre-registration committed before results; matched random baselines; the lifetime
      trial ledger; Deflated Sharpe; PBO; walk-forward; stress tests; "a near-miss is never a winner".
- [ ] **Prop-rules realism**: intraday breach of an end-of-day drawdown, consistency rule, zero-edge baseline.
- [ ] **Tests**: 239 tests, how to run them (`uv run pytest`), and a synthetic-data run that needs no purchased
      data (`uv run python -m research.round4_run --config config/round4_synthetic.yaml`).
- [ ] **What is not included** and why (data, live trading setup).

## 8. Before the first public commit

- [ ] `uv run pytest` passes in the clean folder with no `data/store/` present.
- [ ] The synthetic run works from a fresh clone.
- [ ] Re-run the secret scanner on the final tree.
- [ ] Read every file in the diff once. Then create the repo as **private**, look at it on GitHub, and only then
      switch it to public.
