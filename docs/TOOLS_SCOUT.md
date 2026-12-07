# Tools scout: GP, LLM strategy agents, pysystemtrade, hftbacktest

Checked 2026-12-06 from public pages only. Nothing was installed, cloned or run. The verdicts are
recommendations for Connor, not decisions. "Trial cost" means how many strategy variants the tool would
effectively test against the lifetime budget (1,000 total, 570 used, 430 left).

**Update at the end of Round 3 (same day):** the numbers in this file are from the start of Round 3. After Round
3 the lifetime count is 718 trials (282 left), three rounds have found no edge in 510 setup-market tests, and
$3.68 of Databento credits remain. No verdict changes; the trial arguments get stronger. The expected-best
table below was checked against the project's own function (`validation.stats.expected_max_sharpe`): 3.09 at
570 trials, 3.16 at 718, 3.26 at 1,000, 4.03 at 20,000, 4.87 at 1,000,000. Drafted by a research sub-agent from
public pages and reviewed by Claude; the "not verified" list at the end still stands.

## Summary

| Tool | Verdict | Money cost | Trial cost | Main risk |
|---|---|---|---|---|
| gplearn (genetic programming) | DO NOT USE | $0 (BSD, CPU only) | 20,000 per default run; 46x the remaining budget | Guaranteed overfit at our sample size; kills the Deflated Sharpe gate |
| finclaw / StratEvo | DO NOT USE | Free part $0; evolution engine appears to be a paid tier | Hundreds to thousands per run | Wrong markets, wrong holding period, thin repo, paid-bot rule |
| Microsoft RD-Agent | DO NOT USE | LLM API fees (project claims under $10 per result) | Tens to hundreds per run, hard to count honestly | Breaks the "no LLM calls in the research loop" rule |
| QuantEvolve | REFERENCE ONLY | Nothing to buy; no public code found | n/a (cannot be run) | Paper admits data-snooping risk; daily data only |
| pysystemtrade | REFERENCE ONLY | $0 (GPL-3.0) | 0 if only read | Built for multi-day holds; GPL code must not be copied |
| hftbacktest | USE LATER (trigger below) | $0 software; tick data is the cost, more than the credits left | 0 if used only to check fills of a frozen strategy | Needs L2/L3 data we do not have |

Short version: none of these fixes the actual problem. Two rounds found no edge in 372 setup-market tests.
Three of the six are search engines that test far more variants than the budget allows, so they would make
a pass less believable, not more likely. The useful pieces are ideas to read (pysystemtrade) and a fill
checker for later (hftbacktest).

### Why search size matters here (my own arithmetic, not from a source)

The Deflated Sharpe gate compares a strategy's Sharpe with the best Sharpe expected from N zero-edge
trials. Using the Bailey and Lopez de Prado approximation, that expected best is, in units of the spread
(standard deviation) of Sharpe across trials:

| Lifetime trials N | Expected best zero-edge Sharpe (in SDs) |
|---|---|
| 570 (today) | about 3.1 |
| 1,000 (budget) | about 3.3 |
| 20,000 (one default gplearn run) | about 4.0 |
| 1,000,000 | about 4.9 |

One default GP run raises the bar by roughly a quarter, and the winner it hands back is by construction the
luckiest of 20,000. Nothing in rounds 1 and 2 came close to the bar at N = 570.

## 1. gplearn and genetic programming

**What it is.** A Python genetic-programming library with a scikit-learn interface. It evolves formulas
(expression trees of add, sub, mul, div and optional functions) to fit a target. BSD-3-Clause. About 1.9k
stars, 170 commits. Latest release 0.4.3 on 2026-01-07; the one before was 0.4.2 in May 2022, so it is
maintained slowly. Requires Python 3.11+, so 3.12 is fine. Checked: github.com/trevorstephens/gplearn,
pypi.org/project/gplearn, gplearn.readthedocs.io reference page.

**What it could add.** Automatic discovery of bar-based signal formulas from the 1-minute OHLCV data, with
no human idea needed.

**Money cost.** $0. CPU time only; a default run on 5 years of 1-minute bars is hours, not dollars.

**Trial cost.** Defaults are population_size 1000 x generations 20 = 20,000 formula evaluations per run
(tournament_size 20, init_depth 2 to 6, parsimony 0.001). SymbolicTransformer then keeps a hall of fame
of 100 and returns 10 components. Every formula scored against our data is a variant tested. One default
run is 20 times the whole lifetime budget and 46 times the 430 left. Shrinking it to fit, for example
population 20 x 20 generations = 400, uses nearly everything left on a search too small for GP to work.
Counting "one run = one trial" would be false accounting and would make the Deflated Sharpe meaningless.

**Overfitting risk.** Very high.
- GP is a machine for finding the best-fitting formula in a huge space. On noisy returns it finds noise.
- gplearn's fitness is a per-row metric (Pearson, Spearman, MAE, or a custom function of y and y_pred).
  It does not natively score a path-dependent backtest with stops, costs, flat-by-close and the prop
  rules. It would fit "correlation with next-bar return", which is not what earns a payout.
- Its out-of-bag option (max_samples) samples rows at random. For time series that leaks neighbouring
  bars between fit and check. Not suitable as validation.
- The Probability of Backtest Overfitting gate (<= 0.5) would also be computed over a population whose
  members are near-copies of each other, which makes that number unreliable.

**Conflicts with hard rules.** No LLM or paid API conflict. The conflict is with the fixed trial budget
("not to be raised") and with pre-registration: a GP run cannot list its variants before any result.

**Verdict: DO NOT USE.** It only becomes defensible with a new, untouched dataset reserved for it and a
trial budget in the tens of thousands with a correspondingly higher bar. That is Connor's call and it is a
different project from the current one.

### finclaw (now StratEvo)

**What it is.** github.com/NeuZhou/finclaw now shows as NeuZhou/stratevo, "AI-Powered Quantitative Trading
Engine: evolve strategies with genetic algorithms". It is not genetic programming. It is a genetic
algorithm over a weight vector across a fixed factor library plus risk parameters (hold_days,
trailing_stop, market_regime, kelly_fraction). The headline says 484+ factors; the table on the page adds
up to 314. Markets named: US stocks (100 S&P 500 names) and crypto (17 assets). No futures, no CME, no
intraday bars mentioned.

**Licence and activity.** A third-party listing (awesome.ecosyste.ms) says AGPL-3.0 and created March
2026; the repo page I fetched did not show a licence, so treat the licence as not verified. 34 stars, 8
forks, 4 commits on main, no releases. The page says the evolution engine and live connectors are part of
a paid "StratEvo Pro" tier, so the public repo may not contain the part that matters.

**Claims.** Backtests only: US stocks Sharpe 1.47, crypto Sharpe 2.27, about 175 trades each. Paper
trading shows 0 days. The author states an earlier version reported 25,000% returns from a look-ahead bug.

**Trial cost.** Population and generation defaults are not published. The author's posts describe runs of
53 to 180 generations. Any realistic population (say 50 to 500) times 100 generations is 5,000 to 50,000
variants. Same problem as gplearn.

**Conflicts.** hold_days implies multi-day holding, against flat-by-close. A paid engine tier runs into
the "no purchased or third-party bots" rule (TradeDay: own systems only). AGPL, if confirmed, means its
code must not be copied into PropKilla.

**Verdict: DO NOT USE.** Wrong asset classes, wrong holding period, 4-commit repo, core behind a paywall,
unverified results. Nothing in it that gplearn or our own harness does not already cover.

## 2. LLM strategy agents

### Microsoft RD-Agent

**What it is.** An LLM-driven research loop: the model proposes a hypothesis (a factor or a model), writes
the code, runs it, reads the result and proposes the next one. The quant scenarios (fin_factor, fin_model,
fin_quant) run on Microsoft Qlib. MIT licence, about 15.7k stars, 1,023 commits, PyPI rdagent 1.0.0
released 2026-09-23. Actively maintained. Checked: github.com/microsoft/RD-Agent, pypi.org/project/rdagent.

**What it could add.** A source of factor ideas and a worked example of a hypothesis log. Nothing that
plugs into our backtester: it expects Qlib data and Qlib's backtest.

**Money cost.**
- It cannot run without an LLM. It needs a chat model and an embedding model through LiteLLM (OpenAI,
  Azure, DeepSeek keys shown). Every loop step is several paid API calls.
- The README claims its quant results were reached "at a cost under $10". Not verified, and that is for
  their setup, not ours.
- "RD-Agent currently only supports Linux" and needs Docker. This PC is Windows, so it would need WSL2 or
  a Linux box.
- Qlib's stock datasets are daily equities. Which market the default quant scenario uses is not verified;
  it is not CME intraday futures. Our 1-minute bars would need a custom Qlib data build.

**Trial cost.** Each loop that produces a factor or model and backtests it is a trial. A run of 30 to 100
loops is 30 to 100 trials, 7% to 23% of what is left, on ideas we did not choose. The count is also soft:
the LLM debugs and rewrites code between scored runs, and each rewrite that changes behaviour is another
variant. The loop adapts to feedback from the same data, which is exactly the selection the Deflated
Sharpe is meant to price.

**Overfitting risk.** High. Adaptive search on backtest feedback, with a model that has read most public
factor literature and may also have seen the test period's history in training.

**Conflicts with hard rules.** Direct: "No LLM API calls inside the research loop" and "No paid API calls
other than Databento downloads". Pointing it at a local model avoids the fee but not the first rule, and
this PC is unlikely to run a model good enough (not verified).

**Verdict: DO NOT USE.** It is the thing the rule was written to exclude. Its own disclaimer says it is
"not ready-to-use for any financial investment".

### QuantEvolve

**What it is.** A paper, arXiv 2510.18569 (21 Oct 2025), by Yun, Lee and Jeon of Qraft Technologies.
LLM agents generate hypotheses and strategy code; an evolutionary loop with islands and a "feature map"
(quality-diversity, MAP-Elites style) keeps a varied population by strategy type, risk and turnover.
Checked: arxiv.org/abs/2510.18569 and the HTML version (first 100,000 of about 130,000 characters).

**Is the code public?** I found no official repository. The paper says it releases a dataset of generated
strategies; I found no location for it. An unofficial reimplementation may exist; not verified.

**What the paper actually tested.** Daily OHLCV on 6 US stocks and on ES and NQ futures. Futures test
period Aug 2022 to Jan 2024. Runs of 100 to 150 generations, 5 to 10 LLM inferences per cycle, using two
Qwen3 models. Reported test Sharpe 1.52 on stocks, 1.03 on futures, against buy-and-hold Sharpe 0.66 (ES)
and 0.97 (NQ). So the futures result barely beats holding NQ, with daily bars and overnight holds.

**Trial cost.** Cannot be run. If rebuilt, it has the RD-Agent problem at a larger scale: 100+ generations
times several islands is hundreds to thousands of scored strategies.

**Overfitting risk.** The authors list it themselves: incomplete robustness testing, possible
data-snooping bias, a small asset universe, short date ranges, simple baselines.

**Conflicts.** Same LLM-in-the-loop conflict. Daily bars with overnight positions conflict with
flat-by-close.

**Verdict: REFERENCE ONLY.** One idea is worth taking for free: the feature map. Sorting candidate ideas
by type, turnover and risk and forcing coverage of different cells is a cheap way to make sure a future
pre-registered idea bank contains genuinely different strategy types. That is a planning aid done by hand
before any result; it costs no trials.

## 3. pysystemtrade (Rob Carver)

**What it is.** The open-source version of Rob Carver's systematic futures system: a backtester plus a
full production stack for Interactive Brokers (via ib_async). GPL-3.0, about 3.7k stars, 4,884 commits on
develop. Carver created it; Andy Geach became primary maintainer in 2024 and the repo moved to the
pst-group organisation in January 2026. Maintained. Checked: github.com/pst-group/pysystemtrade and its
docs/introduction.md.

**The holding-period mismatch.** Its docs work on daily prices (data.daily_prices, resampling to business
days) and its example rules are moving-average crossovers with spans such as 8/32 and 32/128 days, plus
carry. From Carver's books (my recollection, not verified on the pages fetched): typical holding periods
are weeks to months, across dozens of instruments, with continuous position sizing by volatility target.
PropKilla holds for minutes to hours on 5 instruments and is flat every day before the close. So:
- Trend rules at those speeds cannot be traded intraday-flat. Carry cannot be earned without holding
  overnight.
- The production stack talks to Interactive Brokers only. TradeDay gives no API access and our execution
  is NinjaScript, so none of the live code is usable.
- A slow diversified trend system makes steady small gains with deep drawdowns relative to a $2,000
  trailing floor. It is the wrong shape for a 39-day, $3,000 target evaluation even if holding overnight
  were allowed.

**What it could add (ideas, read only).**
- Volatility-scaled position sizing: size by recent volatility so each trade risks a similar dollar
  amount. Our $200/$300/$400 per-trade risk already does a version of this.
- Forecast scaling and capping, and combining several weak signals instead of selecting the single best
  one. Combining pre-registered signals with fixed weights costs 1 trial; picking the best costs many.
- The cost "speed limit": do not spend more than about a third of expected Sharpe on costs (from Carver's
  books, not verified here). Worth applying as a pre-screen, since both rounds lost mostly to costs.
- Reference design for production plumbing: reconciling expected versus broker positions, roll handling,
  process monitoring. Relevant to our reconciler as a pattern.

**Money cost.** $0. Running it properly needs its own daily data store and IB access; we would not.

**Trial cost.** 0 if only read. Porting a Carver rule to intraday bars would be a new strategy family and
each variant counts as usual.

**Overfitting risk.** Low in itself; the framework is deliberately built around few, pre-chosen rules. The
risk is assuming daily-trend results carry over to 1-minute bars. They do not carry over by default.

**Conflicts with hard rules.** GPL-3.0: read it, do not copy code into PropKilla. Not a purchased bot. It
would be a "two-language bridge" if anyone tried to run it live next to NinjaTrader; do not.

**Verdict: REFERENCE ONLY.** Read for sizing, signal-combination and cost discipline. Do not install.

## 4. hftbacktest (nkaz001)

**What it is.** A high-frequency backtester in Rust with a Python (Numba) interface. It replays full
order-book and trade tick data and models feed latency, order latency and queue position so that limit
order fills are realistic. MIT licence, about 5.2k stars, 1,038 commits, PyPI 2.4.4 released 2025-12-10,
Python 3.11+. Live trading is Rust only, for Binance Futures and Bybit. Checked:
github.com/nkaz001/hftbacktest, pypi.org/project/hftbacktest, hftbacktest.readthedocs.io.

**Data it needs.** Level-2 (market by price) or Level-3 (market by order) tick data plus trades. It ships
a converter for Databento MBO files (hftbacktest.data.utils.databento, MBO only), and its Level-3 tutorial
uses CME data from Databento, so CME micros are supported on the data side. It cannot do anything with our
1-minute OHLCV bars.

**Money cost.** Software $0. Data is the cost. Our 5 years of 1-minute bars for 5 markets cost $52.21.
MBO for the same span would be orders of magnitude larger; exact Databento price not verified (the free
cost estimate would give it), but it is certainly beyond the $9.07 of credits left. A few days of one
contract might fit; that needs a cost estimate first and Connor's approval if over $5.

**What is still relevant at 1-minute decisions.**
- Not relevant: queue-position alpha, latency races, market making. Those are tick-speed strategies, which
  the firm forbids anyway.
- Feed and order latency: NinjaTrader to the firm's servers is tens to low hundreds of milliseconds (not
  verified for TradeDay). Against a 60-second bar that matters only at the moment of a breakout or a news
  spike, where it shows up as slippage. Our 1 tick per side assumption is the stand-in for it.
- Queue position: irrelevant for market and stop-market orders. It matters for any limit order: a limit
  entry or profit target that the price only touches may not fill, because our order sits behind the
  queue. Bar backtests usually assume it fills. For a mean-reversion strategy with limit entries this can
  turn a winner into a loser.
- Stop slippage in fast markets: with tick data one can measure how far through the stop a market order
  really fills on MCL or M2K at 50 micros, instead of assuming 1 tick.
- One more caveat: TradeDay evaluations run on a simulated matching engine whose fill rules are not
  public, so even a perfect CME queue model is an approximation of what the evaluation will do.

**Trial cost.** 0 if it is used only to re-check the fill assumptions of a strategy whose rules are
already frozen. Any parameter changed after seeing tick-level results is a new trial.

**Overfitting risk.** Low when used as a check. It can only take profit away from a bar backtest, which is
the honest direction.

**Conflicts with hard rules.** None for research use. Its live side (Rust, crypto venues) is unusable for
us and irrelevant.

**Verdict: USE LATER.** Trigger: a strategy passes the research gates on bars AND (a) it uses limit orders
for entries or targets, or (b) its pass rate fails when slippage is raised from 1 to 2 ticks per side.
Then buy the smallest tick sample that answers the question (one market, a few weeks), after a cost
estimate. Before a candidate exists it has nothing to check. Note that our 1-tick slippage stress test
already answers most of (b) for free.

## What would actually help (not on the list asked about)

Both rounds failed on edge, not on tooling. The cheapest improvements suggested by this scout are habits,
not installs: a cost-versus-expected-edge pre-screen before an idea is allowed to spend trials (Carver),
fixed-weight combinations of pre-registered signals as single trials, and a coverage map of idea types
when writing the next idea bank (QuantEvolve). All three are options for Connor, not decisions.

## What I did not verify

- finclaw/StratEvo licence: AGPL-3.0 comes from a third-party listing; the repo page showed none. Creation
  date (March 2026), default population and generations, and whether the free repo includes the evolution
  engine are not verified. I did not check PyPI ("stratevo" 6.0.2 appeared in search results only).
- QuantEvolve: no official code or dataset location found, but I did not read the last ~30,000 characters
  of the paper, where a link could sit. Island count and total strategies evaluated are not stated.
- RD-Agent: the "under $10" cost claim; the market and data frequency of the default Qlib scenario; number
  of loops in a typical run (my 30 to 100 is an assumption); last commit date.
- pysystemtrade: holding periods, the cost speed limit and storage backend (MongoDB/Parquet) are from
  memory of Carver's books and docs, not from the pages fetched. Last commit date and Python requirement
  not seen.
- gplearn: last commit date not seen. Runtime on our data is an estimate.
- hftbacktest: Databento MBO pricing for CME micros; converter limitations; last commit date. NinjaTrader
  and TradeDay latency figures are general estimates.
- The expected-best-Sharpe table is my own calculation from the standard approximation, not the output of
  the project's Deflated Sharpe code.
- Star counts and commit counts are as shown on 2026-12-06 and are rounded by GitHub.
