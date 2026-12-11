# Stage C2 Report (reviewed) — Walk-Forward Backtesting & Four-Strategy Comparison

**Date:** 2026-12-11 · **Project:** IEDA4000H (Finance with AI Agents) · SZE Cheuk Hei
**Status:** Review corrections applied · **Awaiting approval before C3 (API & UI integration).**

C1 was approved. This revision applies the **C2 review corrections**:

1. **Signal/execution separation** — the target is chosen after the close of
   each quarter-end signal `t` using only data `≤ t`; execution happens on the
   **next trading day** at that day's closing price; costs are deducted at
   execution; post-cost holdings are marked at the execution price; holding
   periods start only after execution. No same-close look-ahead.
2. **Historical Sharpe ratio** — `√252 · mean(daily excess return) / std(daily
   excess return, ddof=1)`, with daily excess = daily return − `rf/252`
   (rf = 0 baseline), replacing the CAGR-based ratio.
3. **Baseline-consistent drawdown** — the net equity curve includes the
   **V0 baseline point** at the first signal, so the establishment cost is
   reflected in maximum drawdown as well as cumulative return / CAGR.
4. All outputs (`period_results.csv`, `daily_values.csv`, `summary.csv`,
   `sensitivity_cost.csv`, `sensitivity_gamma.csv`, `run_meta.json`) were
   regenerated and every figure in this report matches those files.

No frontend or API files were modified (deferred to C3 per instruction).

---

## 1. Files created and modified

### Created
| File | Purpose |
|---|---|
| `backend/app/services/backtest.py` | Walk-forward engine (signal→execution), four strategies, historical Sharpe, metrics, sensitivity runner |
| `backend/tests/test_backtest.py` | 19 automated tests (timing, look-ahead, holdings, cash flow, cost timing, alignment, Sharpe, drawdown) |
| `scripts/run_c2_analysis.py` | Reproducible analysis on real data → `reports/backtest_c2/` |
| `docs/backtest_spec.md` | Full C2 methodology, formulas, tolerances, limitations |
| `docs/stage_c2_report.md` | This report |
| `reports/backtest_c2/{period_results,daily_values,summary,sensitivity_cost,sensitivity_gamma}.csv`, `run_meta.json` | Reproducible results (regenerated) |

### Modified (in this revision)
| File | Change |
|---|---|
| `backend/app/services/backtest.py` | Signal/execution timing, historical Sharpe, V0-baseline drawdown, buy_hold establishment |
| `backend/tests/test_backtest.py` | Updated to the new conventions; +4 tests (schedule, execution timing, drawdown, Sharpe) |
| `scripts/run_c2_analysis.py` | `run_meta.json` documents timing/metrics conventions |
| `docs/backtest_spec.md` | Rewritten methodology (timing, Sharpe, drawdown, limitations) |
| `docs/stage_c1_report.md` | (previous revision) corrected 13.33 bps and τ role |
| `docs/financial_decisions.md` | §7 updated with the review corrections |
| `README.md` | Methodology summary, 71 tests |

### Unchanged (by design)
- `backend/app/main.py`, all `api/*.py`, all frontend pages — API/UI integration is C3.
- `config.py` (`STAGE="C1"`, `APP_VERSION=0.2.0`) — the served API still exposes
  only C1 functionality; C2 is engine-level until C3 wires `/api/backtest`.

---

## 2. Backtesting methodology (summary — full detail in `docs/backtest_spec.md`)

1. **Signals:** last trading day of each calendar quarter (2018-03-29 …
   2025-09-30, 31 signals).
2. **Design window:** the last 756 trading days up to **and including** the
   signal `t` (`prices.loc[:t].iloc[-756:]`); μ/Σ estimated with Ledoit-Wolf
   shrinkage. Signal data ends no later than `t` — no look-ahead.
3. **Execution:** next available trading day strictly after `t`, at that day's
   **closing price** (2018-04-02 … 2025-10-01, 31 executions). The target chosen
   at the signal is transacted at the execution price; no future prices are used
   for estimation.
4. **Post-cost holdings:** `units_new = w_target · (V_pre − Cost_x) / P_x`,
   marked at the execution price; the next holding period uses these holdings.
5. **Cost timing:** `Cost_x = V_pre · Σ cᵢ·|Δwᵢ|` is deducted exactly on the
   execution day (net series); the gross series runs identical trades with no
   deduction.
6. **Initial establishment** at the first execution (2018-04-02): each strategy
   establishes its own first target from cash and pays
   `Cost_est = V0 · Σ cᵢ wᵢ` (uniform 10 bps on $1M → $1,000). The net equity
   curve includes the V0 baseline at the first signal, so establishment is part
   of cumulative return, CAGR **and** max drawdown.
7. **Warm-up:** 2015-01-02 → 2018-Q1 contributes only design history;
   evaluation runs 2018-03-29 (first signal) → 2025-12-30 (last price date),
   **31 periods**, with the final holding period partial (2025-10-01 →
   2025-12-30).

## 3. Benchmark definitions and implementation

| Strategy | Implementation |
|---|---|
| **Cost-aware optimizer** | CVXPY (CLARABEL, fallback OSQP/SCS) of `min (γ/2)wᵀΣw − μᵀw + τ·Σ cᵢ|wᵢ−w_old|`, long-only, fully invested; baseline γ=2, τ=1, c=10 bps; solver output projected to the long-only sum-to-one simplex (≤1e-9 adjustment, documented). |
| **Equal-weight** | Rebalance to exactly 1/6 at each execution. |
| **Buy-and-hold** | Initial 1/6 at establishment; no trading afterwards (verified: zero cost/turnover for all later periods). |
| **Cost-free optimizer** | Identical estimation/constraints, τ=0 (decisions ignore costs); actual costs still deducted for net performance. |

All four share identical signal dates, execution dates, universe, initial
capital ($1,000,000) and price basis — enforced by
`test_benchmark_alignment_identical_dates_capital`.

## 4. Performance comparison (signals 2018-03-29 → 2025-09-30, real data)

Baseline: γ=2, τ=1, c=10 bps, initial capital $1,000,000.

### Net (after transaction costs)
| Strategy | CAGR | Vol | Sharpe | Max DD | Cum. ret. | Final value |
|---|---|---|---|---|---|---|
| cost_aware | 20.73% | 21.90% | 0.971 | −35.69% | 329.61% | $4,296,067 |
| cost_free | 20.51% | 21.85% | 0.964 | −35.58% | 323.50% | $4,235,035 |
| equal_weight | 12.29% | 14.00% | 0.899 | −23.77% | 145.17% | $2,451,650 |
| buy_hold | 12.69% | 14.87% | 0.878 | −25.30% | 152.07% | $2,520,689 |

### Gross (before costs, same trades)
| Strategy | CAGR | Vol | Sharpe | Max DD | Cum. ret. | Final value |
|---|---|---|---|---|---|---|
| cost_aware | 20.90% | 21.90% | 0.977 | −35.62% | 334.32% | $4,343,163 |
| cost_free | 20.68% | 21.85% | 0.971 | −35.51% | 328.29% | $4,282,888 |
| equal_weight | 12.32% | 14.00% | 0.901 | −23.76% | 145.75% | $2,457,483 |
| buy_hold | 12.71% | 14.87% | 0.879 | −25.30% | 152.32% | $2,523,212 |

### Turnover and costs
| Strategy | Total one-way turnover | Cumulative costs ($) | Costs (% of V0) | Establishment cost |
|---|---|---|---|---|
| cost_aware | 5.449 | 24,420 | 2.44% | $1,000 |
| cost_free | 5.615 | 24,747 | 2.47% | $1,000 |
| equal_weight | 1.188 | 2,953 | 0.30% | $1,000 |
| buy_hold | 0.500 | 1,000 | 0.10% | $1,000 |

Interpretation (transparent, not smoothed): over this sample, the optimizers
outperform equal-weight/buy-and-hold, and cost-aware slightly beats cost-free
(net). The cost-aware optimizer cuts turnover when costs rise. **The all-in
QQQ position at establishment reflects the sample mean-variance corner
behavior already documented in C1** (see limitations).

## 5. Cost and gamma sensitivity (net)

### Cost sweep (γ=2, τ=1)
| Cost (bps) | cost_aware CAGR | cost_aware vol | cost_aware Sharpe | cost_aware turnover | cost_free CAGR | cost_free turnover |
|---|---|---|---|---|---|---|
| 5 | 20.70% | 21.87% | 0.971 | 5.532 | 20.59% | 5.615 |
| 10 | 20.73% | 21.90% | 0.971 | 5.449 | 20.51% | 5.615 |
| 20 | 20.69% | 21.93% | 0.968 | 5.208 | 20.33% | 5.615 |
| 30 | 20.61% | 21.91% | 0.966 | 4.992 | 20.16% | 5.615 |
| 50 | 20.39% | 21.86% | 0.959 | 4.313 | 19.81% | 5.615 |

Cost-free decisions do not react to cost (turnover constant at 5.615);
cost-aware monotonically reduces turnover as costs rise — the expected
cost-mitigation response.

### Gamma sweep (c=10 bps, τ=1)
| γ | cost_aware CAGR | cost_aware vol | cost_aware Sharpe | cost_free CAGR | cost_free vol | cost_free Sharpe |
|---|---|---|---|---|---|---|
| 1 | 22.22% | 22.93% | 0.991 | 22.30% | 22.94% | 0.993 |
| 2 | 20.73% | 21.90% | 0.971 | 20.51% | 21.85% | 0.964 |
| 5 | 16.59% | 17.98% | 0.944 | 16.55% | 17.97% | 0.943 |
| 7 | 14.96% | 16.07% | 0.948 | 14.95% | 16.06% | 0.949 |
| 10 | 13.33% | 13.71% | 0.982 | 13.27% | 13.72% | 0.978 |

Higher risk aversion reduces both return and volatility; Sharpe rises at γ=10.

Full period-level records: `reports/backtest_c2/period_results.csv`.

## 6. Test results

`backend/tests/test_backtest.py` — **19/19 pass**; full suite **71/71 pass**
(20 API + 32 engine + 19 backtest).

| Group | Tests |
|---|---|
| Timing / schedule | quarterly signal dates are true quarter-ends; window/end filtering; **signal→execution scheduling (execution = next trading day, signals without an execution day are dropped)** |
| **Look-ahead** | design window uses only dates ≤ t; full-backtest design windows end exactly at each signal; **execution strictly after signal; costs deducted at execution (net value at execution date == value_post)** |
| Holdings / cash flow | post-cost weights sum to 1 and long-only; `value_post == value_pre − cost` |
| **Cost-deduction timing** | flat-price test: net drops by exactly the cost **on the first execution date** (baseline V0 at the signal), gross stays flat; zero-cost ⇒ net == gross |
| Strategy invariants | buy-and-hold has zero trades after establishment; equal-weight rebalances to 1/6 |
| Alignment | all four strategies share signal dates, **execution dates**, capital and price basis |
| **Metrics (hand-calculated)** | flat prices ⇒ cumulative return −0.1% (establishment cost), CAGR formula, **historical Sharpe verified on a known daily series (incl. rf convention), max drawdown = −0.1% (establishment cost included via V0 baseline)** |
| Economic sanity | cost-aware trades and pays less than cost-free on a sign-alternating trend |

## 7. Reproducibility

```bash
.venv\Scripts\python.exe -m pytest backend/tests -q            # 71 tests
.venv\Scripts\python.exe scripts/run_c2_analysis.py            # regenerate reports
```

Deterministic (no randomness). Outputs: `reports/backtest_c2/*` —
`period_results.csv` (per-period signal & execution dates), `daily_values.csv`,
`summary.csv`, `sensitivity_cost.csv`, `sensitivity_gamma.csv`,
`run_meta.json` (inputs, warm-up, timing/execution and metrics conventions).

## 8. Known limitations (also in `docs/backtest_spec.md` §9)

1. Sample mean-variance **corner solutions** (all-in QQQ at establishment);
   reported transparently, not smoothed.
2. **Signal-to-execution one-day gap**: target chosen from information through
   the signal close; trades at the next day's close; the optimizer cost penalty
   uses signal-date weights while realized costs use execution-date weights
   (conservative, reviewer-required convention).
3. Risk-free rate = 0 in Sharpe.
4. **Adjusted closes, not total returns** — distributions excluded (same price
   basis as C1, internally consistent).
5. Final holding period is partial (last execution 2025-10-01 → 2025-12-30);
   the last quarter-end (2025-12-30) is the final price date and has no
   strictly-following execution day, so it is not a signal.
6. Design window in trading days (756 ≈ 3 years); 2015–2017 is warm-up only.
7. Expected returns are sample means; no factor model, no mean shrinkage.
8. Offline historical experiment — not investment advice, not live performance.

## 9. Readiness recommendation

C2 (reviewed revision) is **ready for review**. The engine is tested
(71/71), deterministic, and all sensitivity and period-level outputs are
regenerated to match this report. **Stop here and wait for explicit approval
before starting C3** (API integration of `/api/backtest` and the comparison
endpoint, then UI wiring). No frontend files were touched.
