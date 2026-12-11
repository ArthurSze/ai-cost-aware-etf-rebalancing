# Financial Engine Specification (C1)

Applies to: `backend/app/services/{market_data,estimator,optimizer,trades}.py`
and their tests (`backend/tests/test_engine.py`). This document states the
methodology, equations, units, assumptions, tolerances and known limitations
of the C1 engine core. It is the contract that C2 (walk-forward backtesting)
and C3 (API/frontend wiring) must respect.

---

## 1. Inputs and data

- **Real historical data**: `data/market/{TICKER}.csv` — daily adjusted close,
  fetched by `scripts/fetch_market_data.py` from Yahoo Finance
  (`auto_adjust=True`, i.e. adjusted for splits and dividends).
  Provenance: `data/market/provenance.json`.
- **Confirmed universe**: SPY, QQQ, IWM, EFA, GLD, AGG.
- **Period**: 2015-01-01 .. 2025-12-31, **subject to availability** — the last
  trading date returned by the provider is 2025-12-30 (2025-12-31 not
  published/available). No ticker or date was silently substituted.
- **Alignment**: inner join on common trading dates (no unconditional forward
  fill, `docs/financial_decisions.md` #3). A limited forward fill is an
  explicit opt-in (`ffill_max_gap`); filled cells are counted and flagged.
- **Validation** (`validate_prices`): ≥ 2 assets, ≥ 60 observations, unique
  sorted DatetimeIndex, positive finite prices, no NaN.

## 2. Estimation (`estimator.py`)

Daily simple returns: `r_i,t = P_i,t / P_i,t-1 - 1`.

- Expected return (annualized):
  `mu_i = 252 * mean_t(r_i,t)` — arithmetic mean of simple returns.
- Covariance (annualized):
  `Sigma = 252 * cov(r_t)` — sample covariance, `ddof=1`.
- Optional **Ledoit-Wolf shrinkage** (`sklearn.covariance.LedoitWolf`) applied
  to the daily covariance before annualization; guarantees positive
  semi-definiteness and better conditioning. Shrinkage intensity is reported.
- Estimation window: the last `lookback_days` rows (default: all). By
  construction only data up to the estimation date is used — no look-ahead.

## 3. Optimization (`optimizer.py`)

### 3.1 Objective (per `docs/financial_decisions.md` #1)

```
min_w  (gamma/2) * w^T Sigma w  -  mu^T w  +  tau * sum_i( c_i * |w_i - w_i_old| )
```

with the absolute-value term convexified by epigraph variables
`t_i >= w_i - w_i_old`, `t_i >= w_i_old - w_i`, `t_i >= 0`.

### 3.2 Constraints

- Long-only: `w_i >= 0`.
- Fully invested: `sum_i w_i = 1`.
- Optional maximum position: `w_i <= w_max`.
- Optional one-way turnover cap: `0.5 * sum_i |w_i - w_i_old| <= T_max`
  (implemented as `sum_i t_i <= 2 * T_max`).

### 3.3 Cash treatment

- `cash_mode = "separate"` (default): weights are the risky sleeve, `sum w = 1`;
  cash is a separate bucket, not optimized.
- `cash_mode = "include"`: cash is appended as a risk-free, zero-cost asset with
  weight `w_cash = 1 - sum(risky w)`; the augmented system satisfies
  `sum(w_all) = 1`. `max_position` applies to risky assets only.

### 3.4 Solvers

- **CVXPY** with CLARABEL (fallback OSQP, then SCS) on the epigraph QP.
- **SciPy SLSQP** on the identical smooth problem (same epigraph variables) as
  an independent cross-check.
- **Documented tolerances**: hand-checkable cases `1e-6` (weights) / `1e-5`
  (objective); random clean problems `1e-5` / `1e-4`; random problems with
  optional constraints `5e-4` / `5e-3`. Baseline real-data case is checked at
  `5e-4` and achieved `8.3e-8`.

### 3.5 Units

| Quantity | Unit |
|---|---|
| `w`, `w_old` | fraction of sleeve (dimensionless, sum to 1) |
| `mu` | annualized expected simple return (decimal) |
| `Sigma` | annualized variance-covariance (decimal²) |
| `gamma` | risk aversion, dimensionless, `> 0` |
| `c_i` | cost rate, **fraction** of traded notional per unit weight change (bps ÷ 10 000) |
| `tau` | penalty scaling, dimensionless, `>= 0` |
| `V` | portfolio value (currency units) |
| turnover | fraction of portfolio value, one-way |
| realized cost | currency units = `V * sum_i c_i |dw_i|` |

## 4. Trades, turnover, realized cost (`trades.py`)

Independent of `tau` (`docs/financial_decisions.md` #2):

```
one-way turnover  = 0.5 * sum_i |w_i - w_i_old|
realized cost     = V * sum_i ( c_i * |w_i - w_i_old| )
buy  notional     = V * sum_{dw_i > 0} dw_i
sell notional     = V * sum_{dw_i < 0} |dw_i|
cash_after        = cash_before + sells - buys - realized_cost
```

In `separate` mode `sum dw = 0`, so buys = sells (trades are cash-neutral
before costs); net cash change = `-realized_cost`.

## 5. Mandatory C1 verification (all automated)

| Check | Where | Result |
|---|---|---|
| weights sum to 1 (both solvers) | `test_weights_sum_and_long_only_*` | pass |
| long-only constraints | same | pass |
| optional max-position constraint | `test_max_position_constraint` | pass |
| optional turnover constraint | `test_turnover_constraint_binding` | pass |
| CVXPY vs SLSQP, hand case | `test_cvxpy_vs_slsqp_hand_case_tight` | `1.6e-8` |
| CVXPY vs SLSQP, random clean | `test_cvxpy_vs_slsqp_random_clean` | `<= 1e-5` |
| CVXPY vs SLSQP, random + constraints | `test_cvxpy_vs_slsqp_random_with_constraints` | `<= 5e-4` |
| independent trade/cost recalculation | `verify_engine.py` (plain numpy) | exact match |
| zero-trade case | `test_zero_trade_when_at_optimum_and_costs_high` | pass |
| zero-cost (tau=0) case | `test_zero_cost_tau_zero_matches_cost_free` | pass |
| realized cost independent of tau | `test_realized_cost_independent_of_tau` | pass |
| hand-calculated 2-asset portfolio | `test_2asset_closed_form_*`, `test_2asset_with_cost_hand_solved` | pass |
| missing dates / invalid prices | `test_market_data_validation_errors`, `test_market_data_opt_in_forward_fill` | pass |
| adjusted-price consistency | `verify_engine.py` (positive, finite, \|r\| < 0.5) | pass |

## 6. Hand-calculable examples (kept as tests)

2-asset inputs: `mu = [0.08, 0.12]`, `Sigma = [[0.04, 0.005], [0.005, 0.09]]`, `gamma = 2`.

- **No cost** (`tau = 0`): budget-constrained tangency
  `w* = (1/gamma) Sigma^{-1}(mu + lambda 1)` with
  `lambda = (gamma - 1'Sigma^{-1}mu) / (1'Sigma^{-1}1)`
  gives `w* = [13/24, 11/24] ≈ [0.541667, 0.458333]`,
  `mu'w = 0.0983333`, `w'Sigma w = 0.033125`, objective `-0.0652083`.
- **With cost** (`tau = 1`, `c = 100 bps`, `w_old = [1, 0]`): solve in one
  variable `x = w_2`: `f(x) = -0.04 - 0.09 x + 0.12 x^2`, optimum `x = 0.375`
  → `w* = [0.625, 0.375]`; one-way turnover `0.375`; realized cost
  `0.01 * 0.75 * V = 0.0075 V`.

## 7. Known limitations

1. **Mean-variance corner solutions**: with historical estimates and no
   position/turnover caps, the optimizer can concentrate on 1–2 assets (the
   baseline snapshot produced IWM 49.1% / GLD 50.9%). This is standard
   mean-variance behavior, not a bug. Mitigations already available:
   Ledoit-Wolf shrinkage (optional), `max_position`, `turnover_max`.
2. **Historical mean as return estimate**: sample means are noisy; C2/C3
   should report this explicitly and can evaluate the same engine under the
   cost/gamma sensitivity grids of the confirmed configuration.
3. **Data source**: Yahoo Finance is free and unofficial; verify against a
   licensed feed before any real use. Last available date is 2025-12-30.
4. **Single-period engine only in C1**: the confirmed walk-forward design
   (3-year design window, quarterly out-of-sample rebalance) is implemented in
   C2 using `estimate_from_prices(lookback_days=...)` on rolling windows and
   actual post-cost holdings (decision #5).
5. **SLSQP** is a local method on a convex problem — it is used as an
   independent cross-check, never as the primary solver.
