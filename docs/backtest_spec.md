# Backtesting Specification (Stage C2, reviewed) — Walk-Forward Engine & Four-Strategy Comparison

Scope: reproducible out-of-sample walk-forward backtesting on **real historical
daily adjusted closes** (`data/market/*.csv`) for the six-ETF universe
(SPY, QQQ, IWM, EFA, GLD, AGG), comparing four strategies under identical
dates, universe, initial capital and price basis.

All financial conventions follow `docs/financial_decisions.md` (#1–#5) and the
C1 engine (`docs/engine_spec.md`). This revision implements the C2 review
corrections: signal/execution separation (no same-close look-ahead), the
historical Sharpe ratio, and a drawdown convention consistent with initial
capital.

---

## 1. Walk-forward design

| Item | Setting |
|---|---|
| Signal dates | **Last trading day of each calendar quarter** — after the close of `t`, μ/Σ are estimated using **only** prices `≤ t` and the target portfolio is chosen. No trade happens at `t`. |
| Execution dates | **Next available trading day strictly after `t`** — trades execute at that day's **closing price** (`market-on-close` convention), costs are deducted at execution, and post-cost holdings are marked at the execution price. |
| Design (in-sample) window | **756 trading days** (`3 * 252`, ≈ 3 calendar years) ending **at and including** the signal date `t`; no look-ahead |
| Out-of-sample window | From each execution date to the next, evaluated on **actual post-trade holdings** (net of costs) |
| Roll-forward | Each execution starts from the actual holdings left by the previous period, never from a re-normalized pre-cost weight |
| Warm-up | 2015-01-02 → 2018-Q1 is used **only** as the initial design window; evaluation starts at the first feasible signal (2018-03-29) |
| Evaluation period | Signal 2018-03-29 → 2025-09-30 (31 signals / 31 executions); the final holding period runs from the last execution (2025-10-01) to the last available price date (2025-12-30) |

### 1.1 Execution-price assumption (documented explicitly)
- Execution price = the **closing price of the execution date**, i.e. the next
  available trading day after the signal. This price is not known at the signal
  time, so it is never used for estimation — it is only the price at which the
  pre-chosen target is transacted.
- The optimizer's cost penalty uses `w_old` = actual weights at the **signal**
  close (known at signal time); the realized cost is computed from the actual
  **execution-date** weights. The one-day difference is a documented property
  of signal-then-execute backtesting.

### 1.2 No look-ahead contract
- The design window for signal `t` is `prices.loc[:t].iloc[-756:]` — the last
  756 rows up to and including `t` (signal data ends no later than `t`).
- Execution is **strictly after** `t`; holding-period returns are measured only
  after execution.
- Verified by `test_backtest_design_windows_never_use_future`,
  `test_execution_strictly_after_signal_and_costs_at_execution`,
  `test_schedule_signal_execution_dates`, `test_design_window_uses_only_past_data`.

## 2. Initial portfolio establishment

- At the **first execution date** each strategy establishes **its own first
  target weights** from cash and pays the establishment transaction cost:

```
Cost_est = V_pre * sum_i( c_i * |w_i - 0| ) = V_pre * sum_i( c_i * w_i )
```

- For a uniform cost rate `c`, and because target weights sum to 1, this equals
  `c * V0` ($1,000 at 10 bps on $1,000,000). This is **documented and is part
  of net performance**; the gross series does not deduct it.
- The net equity curve includes the **V0 baseline point at the first signal
  date** (before any trade), so the establishment cost appears in cumulative
  return, CAGR **and** maximum drawdown.
- Optimizer strategies solve from `w_old = 0` at the first signal, so their
  establishment trade internalizes the cost in the decision.

## 3. Benchmark definitions (identical dates / universe / capital / price basis)

| # | Strategy | Rule |
|---|---|---|
| 1 | **cost_aware** | CVXPY solve of the C1 objective `min (γ/2) wᵀΣw − μᵀw + τ·Σ cᵢ|wᵢ−w_old,ᵢ|`, long-only, fully invested, Ledoit-Wolf shrinkage. Baseline γ=2, τ=1, c=10 bps. |
| 2 | **equal_weight** | Rebalance to exactly `1/6` per asset at each execution. |
| 3 | **buy_hold** | Initial `1/6` allocation at establishment, **no trading afterwards**. |
| 4 | **cost_free** | Identical estimation and constraints as cost_aware but **τ = 0** in the objective (decisions treat costs as zero). Realized costs are **still deducted** for net performance, isolating the cost drag. |

- Signal dates, execution dates, initial capital and price basis are identical
  for all four strategies (`test_benchmark_alignment_identical_dates_capital`).

## 4. Holdings, cash flow and cost deduction timing

- Between executions, holdings are fixed in **shares**; value drifts with
  prices. Between a signal and its execution the portfolio simply continues to
  drift in the previous holdings (or sits in cash before the first execution).
- At **signal date** `t` (after close): estimate μ/Σ from `prices ≤ t`, choose
  `w_target`. **No portfolio change.**
- At **execution date** `x` (next trading day):
  1. Pre-trade value `V_pre = Σ_j units_j · P_x,j`; actual weights
     `w_actual = units·P_x / V_pre`.
  2. `w_target` is already fixed (from the signal; for equal_weight/buy_hold it
     is the fixed rule).
  3. Realized cost `Cost_x = V_pre · Σ_i c_i · |w_target,i − w_actual,i|`
     (one-way turnover `= 0.5 · Σ|Δw|`).
  4. **Net** holdings `units_new = w_target · (V_pre − Cost_x) / P_x`
     (decision #5: post-cost holdings).
  5. **Gross** holdings use the same `w_target` but **without** cost deduction:
     `units_gross = w_target · V_pre / P_x` (value unchanged by rebalancing).
  6. Cash-flow identity (decision #4/#5): `V_after = V_pre − Cost_x`; no
     borrowing, long-only, fully invested.
- The net value series therefore **drops by exactly `Cost_x` on the execution
  day**; the gross series does not. Holding-period returns start only after
  execution. Verified by `test_flat_prices_cost_deduction_timing`,
  `test_execution_strictly_after_signal_and_costs_at_execution`,
  `test_post_cost_holdings_and_timing`, `test_buy_hold_no_trades_after_establishment`.

## 5. Reported metrics (net and gross, separately)

| Metric | Formula |
|---|---|
| Cumulative return | `V_end / V0 − 1` (includes establishment cost) |
| Annualized return (CAGR) | `(V_end / V0)^(252 / n_days) − 1` |
| Annualized volatility | `std(daily excess returns, ddof=1) × √252` |
| Sharpe (historical) | `√252 × mean(daily excess return) / std(daily excess return, ddof=1)`, where daily excess return = daily simple return − `rf/252`; `rf = 0` (documented assumption) |
| Maximum drawdown | `min(V / cummax(V) − 1)` over the **full equity curve including the V0 baseline point at the first signal**, so the establishment cost is reflected in drawdown as well as cumulative return / CAGR |
| Total turnover | sum of one-way turnovers over all periods, **including** establishment (`0.5`) |
| Cumulative transaction costs | sum of all realized costs in currency **and** as % of `V0` |

The daily return series used for volatility/Sharpe includes the
establishment-day cost return (the first execution day after the V0 baseline),
which is why a flat-price portfolio has small but non-zero volatility/Sharpe.

## 6. Sensitivity analyses

- **Cost sweep**: cost_aware and cost_free at `γ = 2, τ = 1` for
  `c ∈ {5, 10, 20, 30, 50}` bps.
- **Gamma sweep**: cost_aware and cost_free at `c = 10` bps, `τ = 1` for
  `γ ∈ {1, 2, 5, 7, 10}`.
- Outputs: `reports/backtest_c2/sensitivity_cost.csv`,
  `reports/backtest_c2/sensitivity_gamma.csv`.

## 7. Numerical conventions and tolerances

- Solver: CLARABEL (fallback OSQP → SCS), same as C1. SLSQP remains a
  cross-check in the C1 engine and is not run per-period.
- The solver keeps `Σw = 1` only within its constraint tolerance (~1e-9);
  the backtester therefore **projects target weights** onto the simplex
  (`w ← max(w,0)`, `w ← w / Σw`) — an adjustment ≤ ~1e-9 relative, within
  solver tolerance — so the portfolio is exactly fully invested and value
  accounting is exact.
- Period records store weights at 10 decimal places (sub-basis-point).
- Metrics are rounded to 6 decimal places in the CSV outputs.

## 8. Reproducibility

```bash
.venv\Scripts\python.exe scripts/run_c2_analysis.py
```

Writes to `reports/backtest_c2/`:
- `period_results.csv` — per-period records (signal & execution dates) for all
  four strategies
- `daily_values.csv` — daily net & gross value per strategy
- `summary.csv` — metrics (net & gross), turnover, costs
- `sensitivity_cost.csv`, `sensitivity_gamma.csv`
- `run_meta.json` — inputs, warm-up, timing/execution conventions

Deterministic: no randomness; same inputs → identical outputs.

## 9. Known limitations (documented, not hidden)

1. **Sample mean-variance corners**: with Ledoit-Wolf shrunk sample estimates,
   the optimizer frequently lands on corner solutions (e.g., all-in QQQ at
   establishment). This is a property of sample mean-variance and is reported
   transparently, not smoothed.
2. **Signal-to-execution one-day gap**: the target is chosen with information
   through the signal close, but trades at the next day's close; the optimizer
   cost penalty uses signal-date weights while realized costs use execution-
   date weights. The gap is at most one trading day and is the conservative
   (reviewer-required) convention.
3. **Risk-free rate = 0** for Sharpe; consistent with C1 config.
4. **Adjusted closes, not total returns**: dividend distributions are not
   included — identical price basis to C1, so comparisons are internally
   consistent but slightly understate absolute returns.
5. **Final period is partial** (last execution 2025-10-01 → last price date
   2025-12-30); the last quarter-end (2025-12-30) is the final price date, so
   it has no strictly-following execution day and is not a signal.
6. **Design window in trading days** (756 ≈ 3 calendar years); 2015–2017
   contribute only to the initial design window, not to evaluation.
7. **Expected returns are sample means** over the design window; no factor
   model, no shrinkage on means (only on covariance).
8. The backtest is an **offline historical experiment** — not investment
   advice, not live performance.
