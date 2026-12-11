# Stage C3 Completion Report — API & Frontend Integration

Date: 2026-12-11 · Project: IEDA4000H Cost-Aware ETF Portfolio Rebalancing
System · App version `0.3.0`, stage `C3`.

## 1. What was done

The completed C1 optimization engine and C2 walk-forward backtesting/comparison
engine are now integrated into the FastAPI backend and the Vue 3 frontend.
The Optimize, Compare and Backtest pages call the real services through the
API; the previous `not_implemented` responses are gone for these three
endpoints. Design and navigation were preserved (only content wiring and the
global stage/version badges changed).

## 2. Changed / created files

**Backend**
- `backend/app/core/config.py` — `STAGE="C3"`, `APP_VERSION="0.3.0"`,
  `engine_status` → `ready`, added `MARKET_TICKERS`, engine defaults and the
  `RESEARCH_DISCLOSURES` contract.
- `backend/app/models/schemas.py` — added `OptimizeRequest`, `BacktestRequest`,
  `CompareRequest` (Pydantic validation: tickers, γ, τ, costs, `w_old`,
  caps, cash mode, design window, rf, shrinkage, sensitivity flag).
- `backend/app/services/api_views.py` — **new**: price loading for requests
  (with clear errors) and JSON-safe serializers for optimize / backtest /
  compare responses (disclosures embedded).
- `backend/app/api/optimize.py`, `backend/app/api/backtest.py`,
  `backend/app/api/compare.py` — rewired to run the real C1/C2 engines.
- `backend/app/api/meta.py` — reports C3 stage, engine status, market-data
  info and the full disclosures list.
- `backend/tests/test_api.py` — updated meta assertions and replaced the three
  `not_implemented` endpoint tests with real-computation smoke tests.
- `backend/tests/test_c3_api.py` — **new**: 17 integration tests (details §6).

**Frontend**
- `frontend/pages/optimize.js` — real `POST /api/optimize` wiring: γ/τ/cost/
  capital/lookback/as-of inputs, editable `w_old` (auto-normalized), target
  donut + current-vs-target bar charts, trade table, expected-outcome KPIs,
  disclosures.
- `frontend/pages/backtest.js` — real `POST /api/backtest` wiring: strategy
  selector, capital/cost/γ/τ/design-window/date inputs, net-vs-gross NAV
  chart, KPI grid (CAGR/vol/Sharpe/maxDD/cumulative return/costs), full
  period-by-period table, disclosures.
- `frontend/pages/compare.js` — real `POST /api/compare` wiring: tabbed
  Comparison / Cost Sensitivity / Risk-Aversion (γ) views, net/gross toggle,
  growth-of-$1 chart, net and gross metrics tables, turnover/cost table,
  sensitivity line charts and tables, disclosures.
- `frontend/assets/js/app.js` — topbar badges: “RESEARCH DEMO — NOT LIVE
  TRADING”, “Engine: C3 wired”, “v0.3.0”.
- `frontend/pages/dashboard.js` — two “Not implemented (Stage B)” labels
  updated to reflect the wired engines (dashboard remains labelled synthetic
  sample data).

**Documentation**
- `README.md` — current stage, API section, new C3 section, tests count.
- `docs/api_spec.md` — **new**: full endpoint docs, example requests and
  real response bodies, error-code table.
- `docs/financial_decisions.md` — added §8 (C3 record).
- `docs/stage_c3_report.md` — this file.
- `reports/c3_api_examples/` — **new**: captured real responses
  (`_example_optimize.json`, `_example_backtest.json`, `_example_compare.json`).

## 3. API endpoints

| Endpoint | Purpose | Status |
|---|---|---|
| `POST /api/optimize` | single-period cost-aware optimization (C1) | `ok` |
| `POST /api/backtest` | walk-forward backtest, one strategy (C2) | `ok` |
| `POST /api/compare` | four-strategy comparison + sensitivity (C2) | `ok` |
| `GET /api/meta` | metadata, engine status, disclosures | `ok` |
| others | health, portfolio, data, explain (demo), report (demo) | unchanged |

Example requests and real captured responses: `docs/api_spec.md` and
`reports/c3_api_examples/`.

## 4. Confirmation: real computations only

- `/api/optimize` → `optimizer.solve_cvxpy` on μ/Σ from `estimator` on real
  market data; trades and realized cost from `trades.compute_trades`.
- `/api/backtest` → `backtest.run_backtest` (same engine as the reviewed C2
  analysis); API output matches `reports/backtest_c2/summary.csv` to the
  rounding shown (net CAGR 0.207292, Sharpe 0.970924, max DD −0.356863,
  cumulative costs 24,420.03, 31 periods) — pinned in tests.
- `/api/compare` → `backtest.run_comparison` + `run_sensitivity`.
- Nothing is hardcoded; the labelled synthetic sample stays on the Dashboard
  and `/api/data/sample` only.

## 5. Frontend integration notes

- Pages preserve the dark-navy design system, cards, KPI grids, tables and
  ECharts helpers; Vue and ECharts remain vendored (no runtime CDN).
- Every engine result renders the disclosures list (signal/execution
  convention, cost assumption, adjusted-close price basis, rf=0,
  limitations).
- Validation and error messages are explicit (unknown ticker, duplicate
  ticker, insufficient history, bad strategy/weights).
- Live verification: server running at http://127.0.0.1:8000 (all static
  pages 200; endpoints exercised via curl in this session).

## 6. Tests

```
.venv\Scripts\python -m pytest backend/tests -q
→ 88 passed (20 API + 32 engine + 19 backtest + 17 C3 integration)
```

C3 integration tests (`backend/tests/test_c3_api.py`): weights-sum / long-only
/ solver, custom `w_old` + per-asset costs, `cash_mode=include`,
`UNKNOWN_TICKERS` / `DUPLICATE_TICKERS`, `w_old` sum validation, pinned match
to C2 numbers, execution-strictly-after-signal (2018-03-29 → 2018-04-02),
buy-and-hold establishment-only costs/turnover, insufficient-window error,
invalid strategy, disclosures presence, four-strategy alignment,
sensitivity sweeps, determinism (two identical runs), frontend wiring.

## 7. Known limitations / unfinished

- `POST /api/explain` remains a clearly-labelled `demo` (AI analyst wiring is
  out of C3 scope); `report` remains a demo HTML/CSV export.
- Engine computations are single-period optimize + quarterly walk-forward
  only (confirmed research configuration); non-quarterly frequencies are not
  part of the engine and are not offered.
- Screenshots of the integrated pages could not be captured in this
  headless environment; live verification was done via HTTP requests, and the
  captured JSON responses are included under `reports/c3_api_examples/`.
- The frontend pages send the default 6-ETF universe; custom tickers are
  supported by the API but the UI exposes the confirmed universe.

## 8. Research disclosures (returned with every engine response)

1. Signal/execution timing — quarter-end signal, next-trading-day execution.
2. Transaction-cost assumption — `V·Σcᵢ|Δwᵢ|`; τ is decision-only.
3. Price basis — daily adjusted closes (yfinance auto_adjust), no total
   returns.
4. Risk-free rate — rf = 0 in the historical Sharpe ratio.
5. Limitations — sample means, corner solutions; offline research, not
   investment advice / live trading.

C3 is complete. Waiting for explicit review and approval before any C4 work.
