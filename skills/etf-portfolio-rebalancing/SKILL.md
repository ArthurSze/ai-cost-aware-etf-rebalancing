---
name: etf-portfolio-rebalancing
description: Cost-aware ETF portfolio rebalancing research workflow. Runs a single-period cost-aware mean-variance optimization and/or a quarterly walk-forward backtest with a four-strategy comparison (cost-aware optimizer, cost-free optimizer, equal-weight, buy-and-hold) on real historical daily adjusted closes. Use when the user wants an ETF portfolio optimized or backtested with explicit transaction costs and a risk-aversion parameter, or when they want this reproducible research workflow executed on a new case. Runs fully offline on the bundled historical dataset; it is an offline research experiment, not live trading software.
---

# etf-portfolio-rebalancing

Reusable Skill for the **AI-Based Cost-Aware ETF Portfolio Rebalancing System**
(IEDA4000H final-year research project). The Skill drives the real, tested
C1/C2 research engine: a CVXPY cost-aware optimizer and a quarterly
walk-forward backtester with benchmark comparison, on real historical ETF
data. All financial calculations are performed by the project engine; this
Skill only wires configuration, executes, and reports — it never fabricates
results and never substitutes data.

---

## 1. Purpose and supported use cases

Supported use cases:

1. **Single-period cost-aware optimization** — given a set of ETFs, a current
   portfolio, a risk-aversion parameter γ, a transaction-cost rate c, and an
   optimizer penalty multiplier τ, compute the target portfolio that
   minimises `(γ/2)·wᵀΣw − μᵀw + τ·Σᵢcᵢ·|wᵢ − wᵢ_old|`, long-only and fully
   invested, with the realized transaction cost `V·Σᵢcᵢ·|Δwᵢ|` reported.
2. **Quarterly walk-forward backtesting** — rebalance quarterly with a
   signal/execution convention (signal at the quarter-end close, execution on
   the next trading day at that day's close), deduct realized costs at
   execution, roll actual post-cost holdings forward, and report net and gross
   performance separately.
3. **Four-strategy comparison** — compare cost-aware, cost-free, equal-weight
   and buy-and-hold strategies on identical dates, universe, capital and price
   basis, with optional cost (5/10/20/30/50 bps) and γ (1/2/5/7/10) sensitivity
   sweeps.
4. **Reproducible research execution on a fresh case** — any configuration
   the engine supports (see §2 and §4) can be executed into a new output
   directory with full run metadata.

Not supported: live trading, brokerage or order placement; multi-frequency
rebalancing (the engine is **quarterly only**); out-of-universe tickers;
automatic data downloads inside the Skill (market data is bundled with the
repository); machine-learning model training.

## 2. Scope and limitations

- The engine is an **offline historical research experiment**, not a live
  trading system. Never present its outputs as actual investment performance.
- Universe is fixed to `SPY, QQQ, IWM, EFA, GLD, AGG`; a run may use any
  subset of **at least two** of these tickers. Other tickers are rejected, not
  silently substituted.
- Price basis: **daily adjusted closes** (`auto_adjust=True`, splits and
  dividends applied) — not distribution-inclusive total returns.
- Rebalancing frequency is **quarterly** (last trading day of each calendar
  quarter as signal). Weekly/monthly/semi-annual/annual are not supported by
  the engine — do not claim they are.
- The risk-free rate is assumed to be **0** for Sharpe calculations.
- Expected returns use **sample means**, which can produce corner solutions
  (concentrated portfolios); Ledoit-Wolf shrinkage is applied by default to
  the covariance.
- Data availability: 2015-01-02 .. 2025-12-30 (the final evaluation period is
  partial because 2025-12-31 is not available from the provider).
- τ is an optimizer penalty multiplier only; realized costs never depend on τ.

## 3. Required inputs

| Input | Valid range / rule |
|---|---|
| ETF tickers | subset of `SPY QQQ IWM EFA GLD AGG`, at least 2 |
| Initial capital | positive number (e.g. 1,000,000) |
| Risk-aversion γ | > 0 (e.g. 2) |
| Transaction cost rate c | ≥ 0, in basis points (e.g. 10); uniform or per-ETF |
| Optimizer penalty τ | ≥ 0 (e.g. 1) |
| Output directory | a new, empty directory path under the repository |
| Historical data | bundled in the repository `data/market/` (do not download) |

## 4. Optional parameters

| Parameter | Default | Notes |
|---|---|---|
| Start date | first price date (2015-01-02) | any trading date within the data range |
| End date | last price date (2025-12-30) | any trading date within the data range |
| Initial weights w_old | equal weight | must sum to 1; length = ticker count |
| Design window | 756 trading days (≈3y) | ≥ 60 required by the engine |
| Strategy (backtest) | `cost_aware` | `cost_aware`, `cost_free`, `equal_weight`, `buy_hold` |
| Mode | `backtest` | `optimize`, `backtest`, `compare` |
| Sensitivity sweeps | off | on for `compare`: cost 5/10/20/30/50 bps, γ 1/2/5/7/10 |
| Max position / turnover caps | off (None) | optional constraints, ≤ 1 |
| Risk-free rate | 0.0 | for Sharpe |
| Shrinkage | on (Ledoit-Wolf) | covariance shrinkage |

## 5. Expected outputs

All outputs are written to the requested output directory:

- `backtest_result.json` / `compare_result.json` / `optimize_result.json` —
  the full engine result, including signals, executions, per-period records,
  daily net/gross values, metrics and the research disclosures.
- `period_results.csv` — per-period signal/execution dates, values, costs,
  turnover, returns, pre/post weights (backtest mode).
- `daily_values.csv` — date, net value, gross value (backtest mode).
- `summary.csv` / `strategies_summary.csv` — headline metrics (CAGR,
  annualized volatility, historical Sharpe, max drawdown, cumulative return,
  final value, total turnover, cumulative costs).
- `run_meta.json` — inputs, generation timestamp, engine versions, output
  file list (reproducibility record).

Historical Sharpe is `√252 · mean(daily excess) / std(daily excess, ddof=1)`,
daily excess = daily simple return − rf/252. Max drawdown uses the
V0-baseline convention (the initial capital point is included, so the
establishment cost is reflected in drawdown).

## 6. Required dependencies and tools

- Python **3.12.12** (the project environment; do not use Python 3.14).
- The project repository checkout, including the engine
  (`backend/app/services/`) and the bundled real market data
  (`data/market/`), with the pinned requirements installed
  (`requirements.txt`: fastapi, uvicorn, pandas, numpy, scipy, cvxpy,
  yfinance, scikit-learn, pydantic, jinja2, pytest).
- A virtual environment created from the base interpreter
  (`python -m venv --system-site-packages .venv`, then
  `.venv\Scripts\python -m pip install -r requirements.txt`).
- No network access is needed to run a case (the Skill never downloads data
  itself; fetching new market data is a separate, documented maintenance step).

## 7. Step-by-step execution procedure

1. **Confirm inputs with the user** (or read them from the request): tickers,
   capital, γ, τ, cost bps, optional w_old, dates, mode, output directory.
   Validate them against §3/§4 — reject anything the engine does not support.
2. **Run the runner script** from the repository root with the project
   interpreter:

   ```
   .venv\Scripts\python skills\etf-portfolio-rebalancing\scripts\run_case.py \
       --mode backtest --tickers SPY QQQ GLD AGG --capital 500000 \
       --gamma 5 --tau 2 --cost-bps 20 --end-date 2024-12-31 \
       --out-dir reports/fresh_case_skill_run
   ```

   (When the Skill is installed outside the repository checkout, pass
   `--repo-root <path-to-repository>`; the runner auto-detects the repository
   root when it runs from `<repo>/skills/etf-portfolio-rebalancing/scripts/`.)
3. **Read the outputs** in the output directory: the JSON result, the CSVs,
   and `run_meta.json`.
4. **Spot-check** the outputs (§10).
5. **Report** the results with the research disclosures (§8): state the
   signal/next-trading-day execution convention, the cost assumption, the
   adjusted-close price basis, rf = 0, and the sample-mean/corner-solution
   limitations.

## 8. Financial calculation conventions

- Objective: `min_w  (γ/2)·wᵀΣw − μᵀw + τ·Σᵢcᵢ·|wᵢ − wᵢ_old|`,
  subject to `w ≥ 0` (long-only) and `Σw = 1` (fully invested).
- Realized transaction cost at a rebalance: `cost = V · Σᵢ cᵢ · |Δwᵢ|`
  where `Δwᵢ = wᵢ_target − wᵢ_actual` and V is the portfolio value at
  execution. **This is independent of τ**; τ only scales the cost penalty
  inside the optimizer's decision.
- Signal/execution: at signal date t (quarter-end, after close), μ/Σ are
  estimated using only prices ≤ t and the target is chosen. Execution happens
  on the **next trading day strictly after t** at that day's closing price;
  costs are deducted at execution; post-cost holdings are rolled forward.
  No same-close look-ahead is possible.
- The first execution pays the establishment cost `V0 · Σᵢ cᵢ · wᵢ` (=
  `c·V0` for a uniform rate); the net equity curve includes the V0 baseline at
  the first signal, so establishment cost is reflected in cumulative return,
  CAGR and max drawdown.
- Gross and net performance are reported separately; net = gross after all
  realized costs.
- Historical Sharpe (see §5); max drawdown = `min(V / cummax(V) − 1)` over
  the full curve including the baseline point.
- Price basis: daily adjusted closes (not total returns); rf = 0.

## 9. Data validation checks

The runner validates every request before executing; the engine re-validates
the price matrix:

1. Tickers must be a subset of the confirmed universe (else
   `UNKNOWN_TICKERS`), non-empty (`EMPTY_TICKERS`), and not duplicated
   (`DUPLICATE_TICKERS`).
2. Requested dates must lie within the bundled data range; insufficient
   history for the design window is rejected (`INSUFFICIENT_DATA` /
   `BacktestError`).
3. `w_old` must have one weight per ticker and sum to 1 (within 1e-6).
4. γ > 0, τ ≥ 0, cost bps ≥ 0, capital > 0, design window ≥ 60.
5. Prices are aligned on common dates with no missing closes (no silent
   forward fill at load time), all positive, all finite.
6. No silent substitution of tickers or dates — any mismatch fails loudly.

## 10. Independent verification checks

After a run, verify (independently, not by re-calling the engine):

1. Target weights sum to 1 and are all ≥ 0 (long-only).
2. Realized cost ≈ `V · Σᵢ cᵢ · |Δwᵢ|` recomputed from the reported weight
   changes (tolerance ~0.01 currency units at $1M scale).
3. One-way turnover = ½·Σᵢ|Δwᵢ| matches the reported value.
4. Every signal date < its execution date, and execution is the next trading
   day after the signal.
5. Net final value = gross final value − cumulative costs (within rounding).
6. Headline metrics (CAGR, Sharpe, max drawdown) can be reproduced from
   `daily_values.csv` with the documented formulas.
7. All four strategies in a comparison share the same signal/execution dates.

The repository also ships `scripts/independent_verify.py` (Workstream D of
Stage C4) which automates these checks for the baseline and fresh-case runs.

## 11. Failure handling and error reporting

- The runner exits non-zero and prints a clear error message; it never
  fabricates a partial success.
- Known error codes: `EMPTY_TICKERS`, `UNKNOWN_TICKERS`, `DUPLICATE_TICKERS`,
  `MARKET_DATA_ERROR`, `INSUFFICIENT_DATA`, `W_OLD_LENGTH`, `ESTIMATION_ERROR`,
  `OPTIMIZE_ERROR`, `BACKTEST_ERROR`, `COMPARE_ERROR`.
- If the environment blocks any step (missing interpreter, missing data,
  missing dependency), stop and report the exact blocker and the remaining
  reproducible steps — do not claim execution that did not occur.
- Never rewrite the engine to make a case run; report unsupported
  configurations instead.

## 12. How to reproduce the workflow

Baseline reproduction (the reviewed C2 run):

```
.venv\Scripts\python scripts\run_c2_analysis.py        # -> reports/backtest_c2/
.venv\Scripts\python scripts\verify_engine.py          # -> reports/engine_c1_check.json
.venv\Scripts\python -m pytest backend/tests -q        # full regression suite
```

Fresh-case reproduction: follow §7 with a new `--out-dir`; the same command
must produce the same numbers on the same machine/data (deterministic engine;
CVXPY CLARABEL is deterministic for these QPs).

## 13. Examples of valid user requests

1. "Run the ETF rebalancing skill for SPY, QQQ, GLD and AGG with γ=5,
   20 bps transaction costs, $500,000 capital, starting from equal weights,
   backtest quarterly until 2024-12-31, and write outputs to
   reports/fresh_case_skill_run." →
   `run_case.py --mode backtest --tickers SPY QQQ GLD AGG --capital 500000 --gamma 5 --cost-bps 20 --end-date 2024-12-31 --out-dir reports/fresh_case_skill_run`
2. "Optimize my current portfolio (SPY 40%, QQQ 30%, IWM 20%, GLD 10%) with
   γ=2, τ=1, 10 bps costs, as of the last available date." →
   `run_case.py --mode optimize --tickers SPY QQQ IWM GLD --gamma 2 --tau 1 --cost-bps 10 --w-old 0.4 0.3 0.2 0.1 --out-dir reports/fresh_optimize`
3. "Compare the four strategies on SPY/QQQ/IWM/EFA with sensitivity analysis,
   $1,000,000, γ=2, 10 bps, ending 2024-12-31." →
   `run_case.py --mode compare --tickers SPY QQQ IWM EFA --end-date 2024-12-31 --sensitivity --out-dir reports/fresh_compare`

All examples above are configurations the engine actually supports
(quarterly-only rebalancing; subset of the confirmed universe; γ>0, τ≥0,
cost ≥ 0).
