# Cost-Aware ETF Portfolio Rebalancing System

AI-based, cost-aware ETF portfolio rebalancing system — **IEDA4000H (Optimization in Financial Engineering)** final-year project by **SZE Cheuk Hei**, HKUST.

**Current stage: C4 — final packaging, reusable Skill & course submission.**

> **Important:** this is an **offline historical research experiment**, not
> live trading software. It performs no live trading, places no orders, and
> never presents backtest results as actual investment performance.

The web application runs locally. It provides a professional, dark-navy
financial dashboard with eight pages, a FastAPI backend, real
frontend-backend communication, and clearly-labelled sample data for UI
testing. The **financial engine core** (return/covariance estimation, CVXPY
cost-aware optimizer with an independent SciPy SLSQP cross-check, trade
derivation and realized-cost accounting, real historical data loader) and the
**walk-forward backtester / four-strategy comparison** are fully implemented
and verified on real data. The **Optimize, Compare and Backtest pages call the
real engine services through the API** — results are computed on demand, never
hardcoded and never fabricated.

## 1. Project Overview and Financial Task

**Financial task:** rebalance a long-only ETF portfolio at a quarterly
frequency, explicitly accounting for transaction costs and risk preference.
At every rebalance the system estimates expected returns and covariances from
real historical prices, solves a **cost-aware mean-variance optimization**
problem, executes the target on the next trading day, and measures net
(after-cost) performance against three benchmarks over a walk-forward
out-of-sample window.

**Research questions:**

- **RQ1 (transaction costs):** how does making the optimizer *aware* of
  transaction costs change rebalancing decisions and net performance compared
  with a cost-free optimizer? The cost-aware optimizer trades off expected
  return, variance, and the cost of moving from the current portfolio via the
  penalty term `tau*sum(c_i*|w_i-w_i_old|)`, and realized costs are charged
  exactly at execution.
- **RQ2 (risk preference):** how does the risk-aversion parameter gamma tilt
  the optimal portfolio (higher gamma -> lower volatility, fewer aggressive
  bets) and how does net performance respond across gamma = 1/2/5/7/10?
- **RQ3 (benchmark value):** does the cost-aware optimizer beat equal-weight,
  buy-and-hold and cost-free optimization on identical dates, universe,
  capital and price basis, net of costs?

## 2. System Architecture

```
frontend (no-build Vue 3 SPA + ECharts, vendored, no CDN)
   |  fetch -> JSON envelope {status, message, data, error}
   v
FastAPI backend (backend/app)
   |-- api/         routers: health, meta, portfolio, data, optimize,
   |                backtest, compare, explain, report
   |-- models/      Pydantic schemas (validation)
   |-- services/    validation, data_service, demo_data,
   |                market_data, estimator, optimizer, trades (C1),
   |                backtest (C2), api_views (C3 serializers)
   `-- core/        config, errors, response envelope, report template
   v
data/market/        REAL historical daily adjusted closes (2015-01-02 .. 2025-12-30)
data/sample/        SYNTHETIC labelled sample data (UI testing only)
```

- **Backend:** FastAPI + Uvicorn, Python 3.12.12, pinned dependencies.
- **Frontend:** no-build Vue 3.5.13 global build, ECharts 5.6.0 vendored
  locally in `frontend/assets/vendor/` — no runtime CDN.
- **Engine:** `market_data` -> `estimator` -> `optimizer` (CVXPY QP) ->
  `trades` (realized costs) for single-period optimization; `backtest`
  (walk-forward, C2) for multi-period evaluation and comparison.
- **Design:** dark-navy dashboard (#0A0F1E base, teal accent), tabular
  numerals, right-aligned numeric columns, Bloomberg-density layout.

## 3. Data Source, Universe, Dates and Price Basis

- **Source:** real historical daily **adjusted closing prices** downloaded
  once via `yfinance` with `auto_adjust=True` (splits and dividends applied),
  stored as CSVs in `data/market/` with `data/market/provenance.json`
  documenting the retrieval. A separate, labelled maintenance step
  (`scripts/fetch_market_data.py`) re-fetches data; the Skill never downloads
  data itself.
- **Universe:** SPY, QQQ, IWM, EFA, GLD, AGG (6 ETFs). Any run may use a
  subset of **at least two** tickers; unknown tickers are rejected, never
  silently substituted.
- **Dates:** 2015-01-02 .. 2025-12-30 (2765 common trading days, zero missing
  closes). The last available trading date is 2025-12-30 because 2025-12-31 is
  not published by the provider — the final evaluation period is therefore
  partial; documented as a limitation.
- **Price basis:** daily **adjusted closes** — **not** distribution-inclusive
  total returns.
- **Sample data:** `data/sample/*.csv` are synthetic price series (seed 4000,
  geometric random walk) generated for UI testing only. They are always
  labelled `ILLUSTRATIVE SAMPLE DATA — NOT ACTUAL INVESTMENT PERFORMANCE` and
  are never presented as real market data or real performance.

## 4. Optimization Methodology (C1)

- **Estimation:** annualized expected returns (sample means) and covariance
  from daily simple returns, optional Ledoit-Wolf shrinkage (on by default),
  lookback window configurable; estimation uses **only prices <= the signal
  date** (no look-ahead).
- **Problem:** minimise `(gamma/2)*w'S w - mu'w + tau*sum_i c_i*|w_i - w_i_old|`
  subject to long-only (`w >= 0`) and fully invested (`sum w = 1`), plus
  optional max-position and one-way-turnover caps; cash mode `separate` /
  `include`.
- **Solver:** CVXPY QP (CLARABEL) with an independent SciPy SLSQP
  cross-check; documented tolerance 5e-4 (observed differences <= ~1e-8).
- Single-period engine verification: `scripts/verify_engine.py` ->
  `reports/engine_c1_check.json` (analytic closed-form 2-asset case,
  zero-trade/zero-cost cases, constraint checks, independent turnover/cost
  recalc).

## 5. Transaction-Cost Model

Two distinct quantities — this separation is a central design decision:

- **Actual cost rate** `c_i` (basis points, uniform or per-ETF). Realized
  cost of a rebalance: `cost = V * sum_i c_i * |dw_i|`, where `dw_i =
  w_i_target - w_i_actual` and V is the portfolio value at execution.
  **Never scaled by tau.**
- **Optimizer penalty multiplier** `tau`: scales how strongly the *projected*
  costs influence the optimizer's decision inside the objective. tau is a
  decision parameter only — it is not an additional realized cost.

The establishment cost `V0 * sum_i c_i * w_i` (first execution) is paid and
reflected in net returns, CAGR and max drawdown.

## 6. Walk-Forward Methodology and Execution Timing (C2)

- **Signal/execution separation (no same-close look-ahead):** signal on the
  last trading day of each calendar quarter; the target is chosen after that
  close using only prices <= t (design window = 756 trading days ~ 3 years
  ending at the signal); execution on the **next trading day strictly after
  the signal** at that day's closing price.
- **Costs deducted at execution; actual post-cost holdings rolled forward;**
  holding-period returns start only after execution.
- **V0 baseline:** the net equity curve includes the initial-capital point at
  the first signal, so establishment cost is reflected in cumulative return,
  CAGR **and** max drawdown.
- **31 quarterly out-of-sample periods:** signals 2018-03-29 .. 2025-09-30,
  executions to 2025-10-01, final holding period to 2025-12-30; 2015-2017 is
  warm-up design history only.
- **Metrics:** cumulative/annualized return (CAGR), annualized volatility,
  **historical Sharpe** (`sqrt(252) * mean(daily excess) / std(daily excess,
  ddof=1)`, daily excess = daily return - rf/252, **rf = 0**), max drawdown
  (V0-baseline convention), turnover, cumulative transaction costs.

## 7. Four-Strategy Comparison

Four strategies on **identical** signal/execution dates, universe, initial
capital and price basis; net and gross reported separately:

| Strategy | Decision rule |
|---|---|
| cost_aware | optimizer with tau in the objective |
| cost_free | optimizer with tau = 0 in decisions (costs still deducted for net) |
| equal_weight | rebalance to equal weights quarterly |
| buy_hold | buy the equal-weight portfolio at the first execution, hold |

Baseline results (gamma=2, tau=1, c=10 bps, $1,000,000, six tickers, 31
periods) in `reports/backtest_c2/summary.csv`:

| Strategy | Net CAGR | Net Sharpe | Net max DD | Net final | Turnover | Cum. costs |
|---|---|---|---|---|---|---|
| cost_aware | 0.207292 | 0.970924 | -0.356863 | $4,296,067.33 | 5.448711 | $24,420.03 |
| cost_free | 0.205061 | 0.964066 | -0.355804 | $4,235,034.62 | 5.615277 | $24,747.47 |
| equal_weight | 0.122871 | 0.898591 | -0.237689 | $2,451,649.50 | 1.188027 | $2,953.48 |
| buy_hold | 0.126908 | 0.878409 | -0.252958 | $2,520,688.90 | 0.5 | $1,000.00 |

Sensitivity sweeps: cost 5/10/20/30/50 bps (`sensitivity_cost.csv`) and
gamma 1/2/5/7/10 (`sensitivity_gamma.csv`). Full specification:
`docs/backtest_spec.md`; decisions: `docs/financial_decisions.md`;
C2 report: `docs/stage_c2_report.md`.
## 8. Installation and Execution

- Python **3.12.12** (the `PythonOnly` conda environment — do **not** use
  Python 3.14).

```bat
setup.bat        :: creates .venv (system-site-packages) and installs requirements
run.bat          :: starts FastAPI + Uvicorn at http://127.0.0.1:8000
```

Or manually:

```bash
python -m venv --system-site-packages .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```

Then open **http://127.0.0.1:8000** (API docs: http://127.0.0.1:8000/docs).
All dependencies are pinned in `requirements.txt`; the runtime needs no
network access (market data is bundled).

### Pages

| Route | Page | Purpose |
|---|---|---|
| `#/` | Dashboard | KPIs, allocation, performance, drift, activity (labelled sample data) |
| `#/portfolio` | Portfolio Configuration | ETFs, weights, capital/cash, CSV upload, validation |
| `#/settings` | Risk & Cost Settings | gamma, cost rates, per-ETF costs, constraints |
| `#/optimize` | Optimization | real C1 optimizer via `POST /api/optimize` |
| `#/compare` | Strategy Comparison | four-strategy comparison + sensitivity via `POST /api/compare` |
| `#/backtest` | Multi-Period Backtesting | walk-forward engine via `POST /api/backtest` |
| `#/analyst` | AI Financial Analyst | grounded explanation (demo templates; not part of the research engine) |
| `#/reports` | Reports & Export | demo HTML report + CSV export |

### API

All endpoints return a uniform envelope `{status, message, data, error}`.
Full documentation with examples: `docs/api_spec.md`.

- `GET /api/health`, `GET /api/meta` — health / engine & data metadata
- `POST /api/portfolio/validate`, `POST /api/data/upload`,
  `GET /api/data/sample` — input validation, upload, labelled sample summary
- `POST /api/optimize` — real C1 cost-aware optimization
- `POST /api/backtest` — real C2 walk-forward backtest
- `POST /api/compare` — real C2 four-strategy comparison + optional sweeps
- `POST /api/explain` — `demo` template · `GET /api/report` — demo HTML report
- `GET /api/report/csv` — sample CSV export

Every real engine response embeds the **research disclosures**
(signal/next-trading-day execution convention, cost assumption, adjusted-close
price basis, rf = 0, sample-mean and corner-solution limitations).

## 9. Tests and Independent Verification

```bash
.venv\Scripts\python -m pytest backend/tests -q
```

**88 tests:** 20 API/UI-service tests (Stage B) + 32 engine tests (Stage C1,
including hand-calculable two-/three-asset cases, CVXPY-vs-SLSQP
cross-checks, zero-trade/zero-cost cases, constraint checks, cash modes and
market-data validation) + 19 backtest tests (Stage C2: quarterly
signal->execution scheduling with execution strictly after signal,
look-ahead prevention, cost-deduction timing, post-cost holdings, benchmark
alignment, hand-checked historical Sharpe and baseline-consistent drawdown,
cost-aware-vs-cost-free turnover) + 17 C3 integration tests (real endpoints
on real data, pinned to the reviewed C2 numbers).

Independent verification (Stage C4): `scripts/independent_verify.py`
recomputes weights-sum, long-only, cost formula, turnover, signal<execution,
no look-ahead, net-vs-gross consistency, date alignment and headline metrics
directly from the CSV outputs with its own formulas — see
`docs/final_verification_report.md`.

## 10. Reusable Skill (Stage C4)

A reusable **regular Skill** is shipped in this repository:
`skills/etf-portfolio-rebalancing/` (`SKILL.md` documents purpose, scope,
inputs, procedure, conventions, verification and failure handling).

- It drives the **real C1/C2 engine** via
  `skills/etf-portfolio-rebalancing/scripts/run_case.py` (modes `optimize`,
  `backtest`, `compare`; configurable tickers, dates, capital, gamma, tau,
  cost bps uniform or per-ETF, initial weights, design window).
- **Quarterly rebalancing is engine-fixed** — other frequencies are not
  supported and are not claimed.
- Fresh-case execution evidence: `reports/fresh_case_skill_run/` and
  `evidence/fresh_case_run.txt` (real commands, outputs, spot-checks).
- The Skill is also installed into the WorkSwarm global skills directory and
  was loaded through the WorkSwarm Skill interface during C4 verification.

Example:

```bat
.venv\Scripts\python skills\etf-portfolio-rebalancing\scripts\run_case.py ^
  --mode compare --tickers SPY QQQ GLD AGG --capital 2500000 ^
  --gamma 3 --tau 2 --cost-bps 5 8 12 6 --end-date 2024-12-31 ^
  --sensitivity --out-dir reports\fresh_case_skill_run
```

## 11. Known Limitations

1. **Adjusted closes, not total returns** — dividends are reflected via
   adjustment, but the price series is not distribution-inclusive.
2. **Risk-free rate assumed to be 0** in the Sharpe ratio.
3. **Sample-mean expected returns** can produce corner solutions
   (concentrated portfolios); Ledoit-Wolf shrinkage mitigates covariance
   estimation error but not estimation risk in the mean.
4. **Final evaluation period is partial** (last available trading date
   2025-12-30; 2025-12-31 not published by the provider).
5. **Quarterly rebalancing only**; no intra-quarter timing or trading.
6. **Offline research experiment** — no live trading, brokerage, slippage,
   or market-impact modelling beyond the flat cost assumption.
7. The analyst/explain and report-export pages remain demonstration
   templates — they are not part of the research engine.

## 12. Attribution and License

- **Author:** SZE Cheuk Hei
- **Market data:** historical daily adjusted closes retrieved via
  `yfinance` (Yahoo Finance); retrieval metadata in
  `data/market/provenance.json`. Historical data is used for research only.
- **Libraries:** FastAPI, Uvicorn, pandas, numpy, SciPy, CVXPY (CLARABEL),
  scikit-learn (Ledoit-Wolf), yfinance, Jinja2, Pydantic, pytest (Python);
  Vue 3.5.13 and ECharts 5.6.0 (frontend, vendored). Each library keeps its
  own license; this project does not claim ownership of any third-party code.
- **AI assistance:** substantial parts of this project were developed,
  reviewed and verified with substantial AI assistance (WorkSwarm /
  JiuwenSwarm agent teams). All financial methodology, results, tests and
  documentation were reviewed by the author before inclusion.
- **License:** MIT — see `LICENSE`.

## 13. Project Structure

```
project/
|-- backend/            FastAPI app (api/, models/, services/, core/) + tests
|-- frontend/           no-build Vue 3 SPA (pages/, assets/, vendored libs)
|-- data/               market/ (REAL data + provenance), sample/ (SYNTHETIC),
|                       uploads/
|-- docs/               financial_decisions, engine_spec, backtest_spec,
|                       api_spec, stage_c1/c2/c3/c4 reports, demo_script,
|                       demo_checklist, final_verification_report
|-- reports/            engine_c1_check.json, backtest_c2/ (baseline),
|                       fresh_case_skill_run/ (fresh case),
|                       independent_verify/,
|-- scripts/            fetch_market_data, generate_sample_data, verify_engine,
|                       run_c2_analysis, run_case (skill runner),
|                       independent_verify, build_final_report, package_source
|-- skills/             etf-portfolio-rebalancing/ (reusable Skill)
|-- evidence/           real execution records (skill load, fresh case, tests)
|-- dist/               4000H_final_source.zip (source package)
|-- README.md, requirements.txt, LICENSE, setup.bat, run.bat
```

## 14. Public openJiuwen / JiuwenSwarm Repository

This project was orchestrated, executed and verified with substantial use of
the openJiuwen / JiuwenSwarm agent platform:

**https://github.com/openJiuwen-ai/jiuwenswarm**

The reusable Skill in this repository was authored to be loaded and executed
through the WorkSwarm Skills interface of that platform (verified during
Stage C4).

=======
# ai-cost-aware-etf-rebalancing
>>>>>>> 071e064adadc8c71c44bbf1915dd46bd603855dd
