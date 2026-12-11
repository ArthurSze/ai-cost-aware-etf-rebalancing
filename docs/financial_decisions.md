# Financial Decisions — Applied Before Engine Implementation (Stage B)

This document records five architecture decisions that were incorporated in
Stage B and must be respected by every future financial engine module
(optimizer, backtesting, comparison, AI explainer, report).

---

## 1. Separate the actual transaction cost rate from the optimization penalty parameter `tau`

**Decision**
- `c_i` is the **actual transaction cost rate** for ETF `i` (fraction of traded
  notional per unit of weight change, e.g. 10 bps = `0.001`). It is an input
  assumption with a clear economic meaning and is reported to the user.
- `tau` is a **dimensionless penalty scaling parameter** used only inside the
  optimization objective to control how strongly costs influence the
  rebalancing *decision*.

**Objective (unchanged, documented for the engine)**

```
min_w  (gamma/2) * w^T Sigma w  -  mu^T w  +  tau * sum_i( c_i * |w_i - w_i_old| )
s.t.   w_i >= 0 (long-only);  sum_i w_i = 1 (fully invested)
       optional: w_i <= w_max;  sum_i |w_i - w_i_old| <= turnover_max
```

**Rationale**
Mixing the two conflates "how expensive trading really is" with "how much we
dislike trading". A user should be able to set realistic costs (c_i) and
independently study sensitivity to tau (RQ1). The same c_i is used for
realized-cost reporting, keeping reported costs economically meaningful.

## 2. Calculate actual transaction costs independently of `tau`

**Decision**
- **Realized / estimated transaction cost** of a rebalance is computed as:

```
Cost_t = V_t * sum_i( c_i * |w_i,t - w_i,t-1| )        (plus optional fixed commission per trade)
```

where `V_t` is the portfolio value at the rebalance date and `w_i,t-1` are the
holdings entering the rebalance (pre-trade, actual post-cost weights from the
previous period).

- `tau` never enters the realized-cost calculation. It only scales the penalty
  term in the optimization problem.

**Consequences for reporting**
- The UI/engine must display three distinct numbers: (a) cost *rate* assumptions
  `c_i`; (b) the *decision penalty* used inside optimization (tau-scaled); and
  (c) the *estimated actual cost* of the proposed trades. They are not the same.

## 3. Avoid unconditional forward filling of missing historical prices

**Decision**
- Missing prices are **not** silently forward-filled.
- The data service reports missing counts per ticker at parse time.
- Alignment for multi-ETF analysis uses only **common trading dates** (inner
  join). A limited, *explicitly user-opted-in* forward fill (max gap length,
  e.g. ≤ 5 business days) is permitted only when the user enables it and every
  filled cell is flagged in the data provenance report.
- Tickers with missing-ratio above a threshold (default 20%) or with
  un-fillable gaps are excluded with a warning rather than imputed silently.

**Rationale**
Unconditional forward fill fabricates price observations and can bias return
and covariance estimates — unacceptable for an academically defensible tool.

## 4. Define cash treatment consistently with portfolio weight constraints

**Decision**
- Portfolio total value is split into **invested assets** and **cash**:
  `V_total = V_invested + Cash`.
- Optimization weights `w` apply to the **invested (risky) portion** and must
  satisfy `sum_i w_i = 1` (fully invested) **when the model rebalances the
  risky sleeve only**.
- The convention is explicit and configurable:
  - **Default (Stage B + C baseline):** risky weights sum to 1; cash is a
    separate bucket that earns the risk-free rate and is *not* optimized.
  - **Optional mode:** cash is treated as a risk-free asset with weight
    `w_cash = Cash / V_total` and risky weights sum to `1 - w_cash`.
- Buy/sell notional is computed against the relevant sleeve value, and
  rebalancing cash-flow consistency is verified independently:
  `Cash_after = Cash_before - (buys - sells) - costs` (see #5).

**Rationale**
A single unambiguous cash convention prevents "weights sum to 1" checks from
silently failing when cash is introduced, and keeps turnover/cost calculations
reproducible.

## 5. Ensure future backtesting uses actual post-cost holdings — no look-ahead bias

**Decision**
- Walk-forward backtesting follows exactly:
  1. **Design window** — estimate `mu`, `Sigma` (and any other parameters)
     using **only information available up to the rebalance date** `t`.
  2. **Freeze** — lock the optimization settings and candidate weights before
     evaluating the next period.
  3. **Out-of-sample window** — evaluate returns over `(t, t+K]` on the
     **actual post-trade holdings**:
     `Holdings_t = w_target * (V_t - Cost_t)`, with `Cost_t` from decision #2.
  4. **Roll forward** — repeat; each rebalance starts from the actual holdings
     left by the previous period (net of costs), never from a re-normalized
     pre-cost weight.
- A dedicated verification step checks: trades derived from reported weights,
  cash-flow consistency, date alignment, and absence of future information
  (parameters at time `t` use only `<= t` data by construction).

**Rationale**
Using pre-cost holdings or future estimates silently inflates performance and
fails RQ3's multi-period evaluation. The engine must be testable against a
hand-checkable small example (see validation plan in Stage A deliverables).

---

## 6. Stage C1 implementation record (2026-12)

The five decisions above were implemented as specified in
`docs/engine_spec.md`:

- `backend/app/services/estimator.py` — annualized mean/covariance, optional
  Ledoit-Wolf shrinkage, configurable lookback window (decision #5 contract:
  only data up to the estimation date is used).
- `backend/app/services/optimizer.py` — CVXPY QP (epigraph `t_i` for
  `|w_i - w_i_old|`) with CLARABEL/OSQP/SCS and an independent SciPy SLSQP
  cross-check; long-only + fully invested, optional max-position and
  one-way-turnover caps; cash mode `separate` (default) or `include`.
- `backend/app/services/trades.py` — turnover, realized cost, buy/sell
  notional and cash flow; the module has **no `tau` parameter** (decision #2).
- `backend/app/services/market_data.py` — real-data loader with inner-join
  alignment and opt-in limited forward fill (decision #3).
- `backend/tests/test_engine.py` — 32 tests incl. hand-calculable cases,
  solver cross-checks, zero-trade/zero-cost, constraints, cash modes, data
  validation.
- `scripts/verify_engine.py` — reproducible verification on real data
  (2015-01-02..2025-12-30, 2765 common dates), writes
  `reports/engine_c1_check.json`.

Key numerical verification: the budget-constrained 2-asset tangency
`[13/24, 11/24]` is reproduced by both solvers within `1.6e-8`; realized
cost is `V * sum_i c_i |dw_i|` in all cases and is independent of `tau`.

---

## 7. Stage C2 record — walk-forward backtesting implementation (2026-12-11, reviewed 2026-12-11)

C1 was approved; C2 implemented the walk-forward engine and the four-strategy
comparison **without modifying the API or frontend** (API/UI integration is
deferred to C3). After the initial C2 review, the engine was corrected to:

1. **Signal/execution separation (no same-close look-ahead).** The target is
   chosen after the close of each quarter-end signal `t` using only prices
   `≤ t`; trades execute on the **next trading day** at that day's closing
   price; costs are deducted at execution; post-cost holdings are marked at
   the execution price; holding-period returns start after execution. The same
   convention applies to all four strategies.
2. **Historical Sharpe ratio.** `√252 · mean(daily excess) / std(daily excess,
   ddof=1)`, daily excess = daily return − rf/252 (rf = 0 baseline) — not the
   CAGR-to-volatility ratio.
3. **Baseline-consistent drawdown.** The net equity curve includes the V0
   baseline point at the first signal, so the establishment cost is reflected
   in cumulative return, CAGR and maximum drawdown.

**Implementation notes (all decisions #1–#5 respected):**
- `backend/app/services/backtest.py` — walk-forward engine:
  - Signal on the last trading day of each calendar quarter; design window
    = 756 trading days ending **at** `t` (decision #5: no look-ahead).
  - Execution on the next trading day after `t` at that day's closing price;
    realized cost `Cost_x = V_pre · Σ cᵢ|Δwᵢ|` deducted exactly at execution.
  - Out-of-sample returns are computed on **actual post-cost holdings**
    `w_target * (V − Cost_x)` and rolled forward (decision #5).
  - Initial establishment at the first execution (2018-04-02): each strategy
    pays `Cost_est = V0 * sum_i c_i w_i` (= `c * V0` for a uniform rate) —
    documented and part of net performance (returns, CAGR and drawdown).
  - **Gross** series runs the identical trades with no cost deduction,
    isolating the cost drag; **net** series deducts `Cost_x` on the execution
    day.
  - Four strategies on identical signal/execution dates,
    universe/capital/price basis: cost_aware (τ in objective), cost_free
    (τ = 0, costs still deducted for net), equal_weight (quarterly 1/n),
    buy_hold (initial 1/n, no trades).
  - Solver output is projected onto the long-only sum-to-one simplex
    (≤ ~1e-9 adjustment within solver tolerance) so value accounting is exact.
- `backend/tests/test_backtest.py` — 19 tests: quarterly schedule, signal→
  execution scheduling, design window never uses future data, execution
  strictly after signal, cost deduction at execution, post-cost holdings,
  flat-price timing, buy-and-hold zero trades, equal-weight rebalancing,
  benchmark alignment (signal + execution dates), zero-cost net==gross,
  establishment cost, historical Sharpe, baseline-consistent drawdown,
  hand-checked metrics, cost-aware vs cost-free turnover, config validation.
- `scripts/run_c2_analysis.py` — reproducible analysis; writes
  `reports/backtest_c2/` (`period_results.csv`, `daily_values.csv`,
  `summary.csv`, `sensitivity_cost.csv`, `sensitivity_gamma.csv`,
  `run_meta.json`).

**Documented numerical convention:** the target-weight projection is a
numerical cleanup within the solver's constraint tolerance (weights sum to 1
to ~1e-9); it does not change the economics of any decision.

---

## 8. C3 record — API and frontend integration

C3 wires the C1/C2 engines into the FastAPI API and the Vue frontend. The
following records how the engine decisions are exposed to the website and
what guarantees the integration maintains.

**Engine status / stage:** `config.py` now reports `STAGE = "C3"`,
`APP_VERSION = "0.3.0"`, and `engine_status = {optimize: ready, backtest:
ready, compare: ready, explain: not_implemented, report: demo}`.

**Endpoints (real computations only):**
- `POST /api/optimize` — C1 cost-aware optimizer on real market data.
  Request fields map 1:1 to `OptimizeInputs` (γ, τ, `cost_bps` uniform or
  per-asset, `w_old`, `cash_mode`, caps, shrinkage, lookback). Realized cost
  comes from `trades.compute_trades` — τ never enters the cost (decision #1/#2).
- `POST /api/backtest` — C2 walk-forward engine for one strategy; returns
  periods (signal/execution dates, pre/post value, cost, turnover, returns),
  daily net/gross NAV, net/gross metrics, cumulative costs and the
  establishment cost.
- `POST /api/compare` — all four strategies on identical dates/universe/
  capital/price basis, plus optional cost and γ sensitivity sweeps
  (`run_sensitivity`).

**Disclosure contract (requirement #8):** every engine response embeds the
`RESEARCH_DISCLOSURES` array from `config.py` — signal/execution timing
convention, transaction-cost assumption (`V·Σcᵢ|Δwᵢ|`, τ decision-only),
adjusted-close price basis (no total returns), rf = 0 historical-Sharpe
convention, and sample-mean / corner-solution limitations. The frontend
renders these with every result.

**No fabrication guarantee (requirement #9):** engine pages call the real
services only. The labelled synthetic sample remains exclusively on the
Dashboard / sample endpoints and is never mixed into engine results. If a
computation cannot be performed (unknown ticker, insufficient history, bad
inputs), the API returns a structured 400/422 error with an explicit code —
no silent substitution of tickers or dates.

**Frontend:** `pages/optimize.js`, `pages/backtest.js`, `pages/compare.js`
submit real requests and render engine output (ECharts NAV/weights/sensitivity
charts, metrics tables, trade tables, disclosure list). Design and navigation
are unchanged; only the three pages' content and the global topbar badges
(engine stage/version) were updated. Dashboard still shows the labelled
synthetic sample.

**Tests (C3):** `backend/tests/test_c3_api.py` (17 tests) — real endpoints
on real data: weights-sum/long-only/solver checks, per-asset costs and
`cash_mode=include`, `w_old` validation, unknown/duplicate ticker errors,
pinned match to the reviewed C2 summary numbers (CAGR 0.207292, Sharpe
0.970924, max DD −0.356863, costs 24,420.03), execution-strictly-after-signal
(2018-03-29 → 2018-04-02), buy-hold establishment-only turnover/cost,
insufficient-window error, disclosures presence, four-strategy alignment,
sensitivity sweeps, determinism, and frontend wiring (pages reference the
real `/api/*` routes). Full suite: 88 tests.
