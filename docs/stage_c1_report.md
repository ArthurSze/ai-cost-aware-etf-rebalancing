# Stage C1 — Financial Engine Core: Completion Report

Date: 2026-12-11 · Author: SZE Cheuk Hei

Approval gate: **C1 complete and ready for review.** C2 (walk-forward
backtesting & four-strategy comparison) awaits explicit approval.

---

## 1. Confirmed research configuration — status

| Item | Confirmed | Status |
|---|---|---|
| ETF universe | SPY, QQQ, IWM, EFA, GLD, AGG | Fetched: 6/6 tickers, 2765 rows each |
| Historical period | 2015-01-01 .. 2025-12-31 | **2015-01-02 .. 2025-12-30** (provider's last available date; 2025-12-31 not published/available). No silent substitution — limitation reported. |
| Price frequency | Daily adjusted prices | `auto_adjust=True` (splits + dividends), provenance in `data/market/provenance.json` |
| Portfolio | Long-only, fully invested, configurable cash | Both `cash_mode="separate"` (default) and `"include"` implemented |
| Rebalancing frequency | Quarterly | Engine single-period ready; walk-forward schedule implemented in C2 |
| Design window | 3 years | Estimator supports `lookback_days`; C1 verify uses last 3y as illustration |
| OOS window | 1 quarter | C2 |
| Cost sensitivity | 5/10/20/30/50 bps | Implemented + snapshot sweep run |
| Gamma sensitivity | 1/2/5/7/10 | Implemented + snapshot sweep run |

Data limitation (as instructed): "2015-12-31" is not available from the
provider; the period is complete except the final trading day. Smallest
justified adjustment: **use 2015-01-02 .. 2025-12-30 as the historical
sample.** No ticker substitution was made.

## 2. Files created or modified

**New**
- `backend/app/services/market_data.py` — real-data loader, alignment, validation, opt-in limited forward fill
- `backend/app/services/estimator.py` — annualized mean/covariance, optional Ledoit-Wolf shrinkage, lookback window
- `backend/app/services/optimizer.py` — CVXPY QP (epigraph) + SciPy SLSQP cross-check, constraints, cash modes
- `backend/app/services/trades.py` — turnover, realized cost, buy/sell notional, cash flow (no `tau`)
- `backend/tests/test_engine.py` — 32 engine tests
- `scripts/fetch_market_data.py` — transparent retrieval of real history
- `scripts/verify_engine.py` — reproducible C1 verification → `reports/engine_c1_check.json`
- `docs/engine_spec.md` — methodology, equations, units, tolerances, limitations
- `docs/stage_c1_report.md` — this report
- `data/market/{SPY,QQQ,IWM,EFA,GLD,AGG}.csv` + `data/market/provenance.json` — real data

**Modified**
- `backend/app/core/config.py` — `MARKET_DIR`, `STAGE="C1"`, `APP_VERSION=0.2.0`
- `backend/tests/test_api.py` — stage assertion updated to `"C1"` (1 line)
- `requirements.txt` — pinned `cvxpy==1.6.6`, `yfinance==0.2.66`, `scikit-learn==1.9.1`
- `docs/financial_decisions.md` — §6 C1 implementation record
- `README.md` — Stage C1, engine modules, real-data section, verification commands

Unchanged: Stage B frontend, all other API modules (engine endpoints still
`not_implemented` until C3), proposal PDF/PPTX.

## 3. Financial methodology and equations

Objective (per `docs/financial_decisions.md` #1):

```
min_w  (gamma/2) w^T Sigma w - mu^T w + tau * sum_i( c_i * |w_i - w_i_old| )
s.t.   w_i >= 0 ;  sum_i w_i = 1
       optional: w_i <= w_max ;  0.5 * sum_i |w_i - w_i_old| <= T_max
```

- Epigraph convexification: `t_i >= |w_i - w_i_old|` → QP.
- Estimation: `mu = 252 * mean(r_daily)`, `Sigma = 252 * cov(r_daily)` (ddof=1);
  optional Ledoit-Wolf shrinkage on the daily covariance.
- Realized cost (independent of `tau`, #2):
  `Cost = V * sum_i( c_i * |w_i - w_i_old| )`; one-way turnover
  `= 0.5 * sum_i |dw_i|`; cash flow `cash_after = cash_before + sells - buys - cost`.
  **`tau` is the optimizer penalty multiplier inside the objective only; it is
  never part of the realized-cost calculation.**
- Cash: `separate` (risky sleeve sums to 1) or `include` (cash as zero-risk,
  zero-cost asset; `max_position` applies to risky assets).

Full units and assumptions: `docs/engine_spec.md`.

## 4. Test results

```
.venv\Scripts\python -m pytest backend\tests -q
52 passed, 1 warning (harmless anyio deprecation)  in ~5 s
```

- 20 Stage-B API/UI-service tests (regression green after the single
  stage-assertion update).
- 32 C1 engine tests: estimator hand-calculation; Ledoit-Wolf PSD;
  lookback window; closed-form 2-asset (CVXPY & SLSQP); 2-asset with cost;
  zero-trade; zero-cost (`tau=0`); realized-cost independence of `tau`;
  turnover cap (binding); max-position cap; weights-sum/long-only on both
  solvers; 8 random CVXPY-vs-SLSQP cross-checks (clean + constrained);
  cash `include` (position-capped forces cash) and `separate`; hand 3-asset
  trade derivation; cash-flow with `cash_before`; real-data loader, slicing,
  validation errors, opt-in forward fill; real-data integration smoke test.

## 5. Hand-calculated verification examples

2-asset: `mu=[0.08,0.12]`, `Sigma=[[0.04,0.005],[0.005,0.09]]`, `gamma=2`.

- **No cost**: budget-constrained tangency `w* = (1/gamma) Sigma^{-1}(mu + lambda 1)`,
  `lambda = (gamma - 1'Sigma^{-1}mu)/(1'Sigma^{-1}1)`
  → `w* = [13/24, 11/24] = [0.5416667, 0.4583333]`;
  `mu'w = 0.0983333`, `w'Sigma w = 0.033125`, objective `-0.0652083`.
  CVXPY and SLSQP both reproduce this to `1.6e-8` (CVXPY `0.541666689`).
- **With cost** (`tau=1`, `c=100 bps`, `w_old=[1,0]`): single-variable solve
  `f(x) = -0.04 - 0.09x + 0.12x^2` → `x = 0.375`
  → `w* = [0.625, 0.375]`; one-way turnover `0.375`;
  realized cost `0.01 * 0.75 * V = 0.0075 V` (V=1 → `0.0075`).
- **Zero-trade**: at the optimum with `tau=1000`, turnover `~1.5e-12`,
  realized cost `~1.5e-14`.
- **Zero-cost**: `tau=0` equals the cost-free optimum; trades still exist and
  their realized cost matches the formula `0.01 * 11/12`.

## 6. Solver comparison results (CVXPY/CLARABEL vs SciPy SLSQP)

| Case | Max |Δw| | Objective Δ | Tolerance |
|---|---|---|---|---|
| Hand 2-asset (no cost) | 1.6e-8 | 2.7e-15 | 1e-6 / 1e-5 ✓ |
| Hand 2-asset (with cost) | < 1e-6 | < 1e-5 | ✓ |
| Random clean (5 seeds) | ≤ 1e-5 | ≤ 1e-4 | ✓ |
| Random + position & turnover caps (3 seeds) | ≤ 5e-4 | ≤ 5e-3 | ✓ |
| Real-data baseline (γ=2, 10bps) | 8.3e-8 | — | 5e-4 ✓ |

## 7. Real-data engine snapshot (single period, not a backtest)

- Estimation window 2023-01-03..2025-12-30 (750 obs), Ledoit-Wolf shrinkage
  intensity 0.969; annualized μ/vol plausible (AGG 4.7%/6.5% … QQQ 31.2%/19.9%);
  correlation matrix economically sensible (AGG ~0.1-0.26 vs equities;
  QQQ-SPY 0.92).
- Equal-weight → optimizer target: IWM 49.1% / GLD 50.9% (corner solution,
  see limitations); one-way turnover 0.667; realized cost ≈ **$133.33 per
  $100,000 of portfolio value ≈ 13.33 bps of portfolio value** (10 bps cost
  rate × 0.667 one-way turnover × 2 = 13.33 bps round-trip).
  **Clarification: τ (the optimizer penalty multiplier) is not an additional
  realized transaction cost** — it only scales the cost penalty inside the
  objective. The realized cost is always `V × Σᵢ cᵢ × |Δwᵢ|` using the actual
  cost-rate assumptions `cᵢ` only.
- Cost sweep 5→50 bps: realized cost $66.7→$666.7 per $100k (linear in c ✓).
- Gamma sweep 1→10: expected vol 14.22%→13.07% (risk aversion ↑ → risk ↓ ✓).
- Independent plain-numpy recalculation of turnover/cost: **exact match** with
  the engine module.
- Full JSON: `reports/engine_c1_check.json`.

## 8. Known limitations

1. **Mean-variance corner solutions** — historical estimates concentrate
   weight (baseline: 2 assets). Standard MV behavior; mitigations available:
   shrinkage (on), `max_position`, `turnover_max`. C2/C3 can expose these.
2. **Sample mean is a noisy return estimate** — C2 evaluation will report
   this explicitly and run the confirmed cost/gamma grids.
3. **Data source** — Yahoo Finance is free/unofficial; last available date
   2025-12-30; verify against a licensed feed for real use.
4. **Single-period scope** — walk-forward multi-period evaluation is C2;
   C1 verify snapshots are not performance claims.
5. **SLSQP** is a local solver on a convex problem — cross-check only.

## 9. Recommendation

**C1 is ready for review.** All mandatory financial verifications pass,
the engine is reproducible (`scripts/verify_engine.py` + pytest), real data
satisfies the confirmed configuration up to the provider's last date, and
no financial output is fabricated or labelled as performance. Proceed to
C2 (walk-forward backtest + equal-weight / buy-and-hold / cost-free
optimizer baselines) only upon explicit approval.
