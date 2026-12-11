# Five-Minute Demonstration Script

**Project:** AI-Based Cost-Aware ETF Portfolio Rebalancing System (IEDA4000H)
**Presenter:** SZE Cheuk Hei (21062037)
**Format:** live web-app walkthrough at `http://127.0.0.1:8000` (local)
**Total:** 5:00

Pre-demo preparation (not part of the 5 minutes):

1. Start the server: `run.bat` (or
   `.venv\Scripts\python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000`).
2. Open `http://127.0.0.1:8000` and confirm `GET /api/health` returns `ok`.
3. Have the Optimize, Backtest and Compare pages loaded on tabs.

---

## Segment 1 — 0:00–0:40 · Financial problem and project objective

- **Page:** Dashboard (`#/`) and top bar.
- **Actions:** point at the top-bar badges: `● RESEARCH DEMO — NOT LIVE
  TRADING`, `Engine: C3 wired`, `v0.3.0`.
- **Talk:** quarterly rebalancing of a long-only ETF portfolio is expensive —
  every rebalance pays transaction costs and every cost assumption changes
  the optimal portfolio. This project builds a cost-aware optimizer (RQ1) and
  measures how risk aversion (RQ2) and cost awareness change net
  performance against simple benchmarks (RQ3). It is an offline research
  experiment, not live trading.
- **Expected output:** dashboard banner and badges visible; one or two
  sentences stating the financial task.

## Segment 2 — 0:40–1:30 · System architecture and data inputs

- **Page:** API docs or `GET /api/meta` (open in a second tab).
- **Actions:** call `GET /api/meta`; show `engine_status` (optimize/backtest/
  compare = ready), `market_is_real = true`, `source = yfinance (auto_adjust)`,
  the research disclosures list, and the documentation links.
- **Talk:** FastAPI backend + no-build Vue 3 + ECharts frontend; the engine is
  market_data → estimator → optimizer (CVXPY) → trades → backtest. Real
  historical daily adjusted closes for SPY/QQQ/IWM/EFA/GLD/AGG,
  2015-01-02..2025-12-30 (2765 common days, zero missing), provenance in
  `data/market/provenance.json`. Synthetic sample data exists only for UI
  testing and is always labelled.
- **Expected output:** meta payload shows ready engines and real data;
  provenance file visible.

## Segment 3 — 1:30–2:30 · Cost-aware optimization and trade output

- **Page:** Optimization (`#/optimize`).
- **Actions:** leave the six tickers; set γ = 2, τ = 1, cost = 10 bps,
  capital = 1,000,000; click **Run optimization**.
- **Talk:** the objective minimises `(γ/2)·wᵀΣw − μᵀw + τ·Σcᵢ|Δwᵢ|` — the
  cost term is a *decision* penalty (τ), while the *realized* cost
  `V·Σcᵢ|Δwᵢ|` is computed separately and never scaled by τ. Show the target
  donut, current-vs-target bars, the trade table (buy/sell legs, notional,
  one-way turnover, realized cost), and expected return/volatility KPIs.
- **Expected output:** weights sum to 1; long-only; a non-empty trade table
  with `realized_cost = V · Σcᵢ|Δwᵢ|` (e.g. ≈ $133.33 per $100k traded at
  10 bps for 2/3 one-way turnover); solver CLARABEL shown; disclosures shown.

## Segment 4 — 2:30–3:30 · Four-strategy backtesting and comparison

- **Pages:** Multi-Period Backtesting (`#/backtest`) and Strategy Comparison
  (`#/compare`).
- **Actions (backtest):** strategy = cost_aware, capital = 1,000,000,
  cost = 10 bps, γ = 2, τ = 1, run. Show the net-vs-gross NAV chart, the KPI
  grid (net CAGR 0.207292, vol 0.218977, Sharpe 0.970924, max DD −0.356863,
  cumulative return 3.296067, final $4,296,067.33), and the 31-period table.
- **Actions (compare):** run the four strategies; toggle **net / gross**;
  show the growth-of-$1 chart, the net+gross metrics tables and the
  turnover/cost table (cost_aware turnover 5.448711 vs buy_hold 0.5).
- **Talk:** signal on the quarter-end close, execution on the next trading
  day, costs deducted at execution, actual post-cost holdings, V0 baseline —
  identical dates/universe/capital/price basis across all four strategies;
  net and gross reported separately.
- **Expected output:** four strategy lines with correct net/gross toggle;
  metrics match `reports/backtest_c2/summary.csv`.

## Segment 5 — 3:30–4:20 · Sensitivity analysis and important financial checks

- **Page:** Strategy Comparison (`#/compare`), tabs **Cost Sensitivity** and
  **Risk Aversion (γ)**.
- **Actions:** show the cost sweep 5/10/20/30/50 bps — net CAGR stays close
  to 0.20 while turnover drops from 5.53 to 4.31 as costs rise; show the γ
  sweep 1/2/5/7/10 — net CAGR falls from 0.222 to 0.133 and volatility from
  0.229 to 0.137 as risk aversion rises.
- **Financial checks (state briefly):** weights sum to one, long-only;
  realized cost equals the documented formula; every signal date precedes its
  execution date; no look-ahead (design window ends at the signal); net =
  gross − costs; all four strategies share the same dates. These are
  verified independently in `docs/final_verification_report.md`.
- **Expected output:** sensitivity charts and tables; verification report
  visible.

## Segment 6 — 4:20–5:00 · Reusable Skill, fresh-case execution, contribution

- **Pages:** repository files — `skills/etf-portfolio-rebalancing/SKILL.md`,
  `skills/etf-portfolio-rebalancing/scripts/run_case.py`,
  `reports/fresh_case_skill_run/`.
- **Actions:** show the SKILL.md structure (13 sections), the runner command,
  and the fresh-case outputs (compare of SPY/QQQ/GLD/AGG, γ=3, τ=2, per-ETF
  costs 5/8/12/6 bps, $2.5M, to 2024-12-31) — summary table and
  `run_meta.json`; show `evidence/fresh_case_run.txt` with real commands,
  outputs and spot-checks.
- **Talk:** the Skill reuses the real engine — no duplicated financial logic;
  it was loaded through the WorkSwarm Skill interface and executed on a fresh
  case in a clean context. The project was built with substantial use of the
  openJiuwen / JiuwenSwarm agent platform:
  **https://github.com/openJiuwen-ai/jiuwenswarm**
- **Expected output:** SKILL.md frontmatter (name/description), the fresh
  case summary (net CAGR, Sharpe, final value, cumulative costs), the GitHub
  link.
