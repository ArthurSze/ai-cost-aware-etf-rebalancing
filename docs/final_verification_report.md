# Independent Financial Verification Report (C4)

Generated (UTC): 2026-12-11T09:01:40.767775+00:00

Scopes verified: baseline, fresh

## Methodology

This report is produced by `scripts/independent_verify.py`, which recomputes
every reference value from the raw CSV/JSON artifacts (daily portfolio values,
per-period weights, transaction costs) using pandas/numpy only. **No backend
engine module is imported or executed** - the point is independence.

This is **independent verification**, distinct from the engine's own regression
suite (`backend/tests/`), which is ordinary regression testing of the engine code.
The checks below are written from scratch against the raw artifacts and are not
derived from the engine's functions or its test assertions.

Reference formulas (matching the conventions documented in each `run_meta.json`
and `backend/app/services/backtest.py`, but computed here from raw data):

| Quantity | Formula |
|---|---|
| Cumulative return | `V_final / V0 - 1` (V0 = first baseline point) |
| CAGR (annualized return) | `(V_final / V0)^(252 / len(V)) - 1` |
| Annualized volatility | `std(daily simple returns, ddof=1) * sqrt(252)` |
| Sharpe (historical) | `mean(daily excess) * 252 / ann_vol` (rf = 0) |
| Max drawdown | `min(V / cummax(V) - 1)` over the full series |
| One-way turnover | `0.5 * sum_j |w_post_j - w_pre_j|` |
| Transaction cost | `V_pre_i * sum_j c_j * |w_post_j - w_pre_j|` |
| Post-cost value | `value_post_i = value_pre_i - cost_i` |
| Period net return | `value_pre_{i+1} / value_post_i - 1` (after execution) |
| Cost compounding | `net_final == gross_final - sum_i cost_i * growth_i` |

Cost rates used in the cost checks:
- **C2 baseline**: uniform rate implied by the period-0 establishment row
  (`cost_0 = V0 * c * sum|w_post_0|` -> `c = cost_0 / V0 = 10 bps` for V0 = 1,000,000).
- **Fresh case**: explicit per-ticker vector from `run_meta.json`
  `inputs.cost_bps = [5, 8, 12, 6]` bps for [SPY, QQQ, GLD, AGG].

### Tolerances

| Check class | Tolerance | Justification |
|---|---|---|
| Money (`value_post == value_pre - cost`) | 0.02 abs | CSV money rounded to 4 dp -> error <= ~1e-4 |
| Transaction cost | 0.01 abs | cost rounded to 4 dp; input rounding impact <= ~1e-6 |
| Weight sum == 1 | 1e-5 | weights printed to ~10 significant digits |
| Returns (period chain, cumulative) | 1e-4 | value rounding on ~1e6 scale -> return error ~1e-10 |
| Turnover | 1e-4 | per-period recomputation |
| Metrics (CAGR/vol/Sharpe/MDD) | 1e-4 | summary rounded to 6 dp; recomputed from full-precision series |
| Final value | 0.01 abs | summary rounded to 2 dp |
| Costs pct of capital | 1e-5 | costs rounded to 5 dp |
| n_periods / structure | exact | row counts and schema |
| Cost-compounding identity | 0.05 abs | sum over ~30 periods of cost (4 dp) * growth (~1-4) |

## Evaluation Table

| Case | Reference calculation | Actual result | Pass/Fail | Notes |
|---|---|---|---|---|
| baseline - run_meta tickers match period_results weight columns | tickers == ['SPY', 'QQQ', 'IWM', 'EFA', 'GLD', 'AGG'] | ["AGG", "EFA", "GLD", "IWM", "QQQ", "SPY"] | PASS | from run_meta.json inputs and w_post_* column names |
| baseline - initial capital matches first period value_pre | value_pre[period 0] == 1000000.0 | 1000000.0 | PASS | period_results.csv row 0 |
| baseline - strategy sets consistent across artifacts | summary == period_results == daily_values strategy sets | {"summary": ["buy_hold", "cost_aware", "cost_free", "equal_weight"], "periods": ["buy_hold", "cost_aware", "cost_free", "equal_weight"], ... | PASS | summary.csv / period_results.csv / daily_values.csv |
| baseline - weights sum to one (w_post) - buy_hold | sum_j w_post_j == 1 for every period (tol 1e-5) | 0.0 | PASS | max /sum(w_post)-1/ over 31 periods from period_results.csv |
| baseline - weights sum to one (w_pre, after establishment) - buy_hold | sum_j w_pre_j == 1 for period_index > 0 (tol 1e-5) | 0.0 | PASS | establishment period (idx 0) starts from cash (w_pre = 0) |
| baseline - one-way turnover recomputed - buy_hold | turnover_i == 0.5 * sum_j /w_post - w_pre/ (tol 1e-4) | 0.0 | PASS | per-period, aggregated as max absolute deviation |
| baseline - transaction costs recomputed - buy_hold | cost_i == V_pre_i * sum_j c_j /w_post - w_pre/ (tol 0.01) | 0.0 | PASS | uniform rate derived from establishment row; max /computed - reported/ over 31 periods |
| baseline - value_post == value_pre - cost - buy_hold | value_post_i == value_pre_i - cost_i (tol 0.02) | 0.0 | PASS | per-period, aggregated as max absolute deviation |
| baseline - holding-period net return chain - buy_hold | value_pre_{i+1}/value_post_i - 1 == period_net_return_i (tol 1e-4) | 0.0 | PASS | checked 30 transitions (last period has no successor) |
| baseline - net metrics recomputed from daily_values - buy_hold | cum/cagr/vol/sharpe/mdd/final recomputed == summary.csv (tol 1e-4 / 0.01) | {"max_dev_metric": 0.0, "final_dev": 0.0013} | PASS | recomputed from 1950 daily rows (full precision) |
| baseline - gross metrics recomputed from daily_values - buy_hold | cum/cagr/vol/sharpe/mdd/final recomputed == summary.csv (tol 1e-4 / 0.01) | {"max_dev_metric": 0.0, "final_dev": 0.0008} | PASS | recomputed from 1950 daily rows (full precision) |
| baseline - cumulative costs == sum of period costs - buy_hold | sum(cost_i) == cumulative_costs (tol 0.02) | 1000.0 | PASS | period_results.csv costs summed |
| baseline - total turnover == sum of period turnover - buy_hold | sum(turnover_i) == total_turnover (tol 1e-4) | 0.5 | PASS | period_results.csv turnovers summed |
| baseline - cumulative costs pct of initial capital - buy_hold | sum(cost_i)/V0 == cumulative_costs_pct (tol 1e-5) | 0.001 | PASS | initial capital 1,000,000 |
| baseline - n_periods consistent - buy_hold | count(period rows) == n_periods | 31 | PASS | period_results.csv row count vs summary.csv n_periods |
| baseline - weights sum to one (w_post) - cost_aware | sum_j w_post_j == 1 for every period (tol 1e-5) | 0.0 | PASS | max /sum(w_post)-1/ over 31 periods from period_results.csv |
| baseline - weights sum to one (w_pre, after establishment) - cost_aware | sum_j w_pre_j == 1 for period_index > 0 (tol 1e-5) | 0.0 | PASS | establishment period (idx 0) starts from cash (w_pre = 0) |
| baseline - one-way turnover recomputed - cost_aware | turnover_i == 0.5 * sum_j /w_post - w_pre/ (tol 1e-4) | 0.0 | PASS | per-period, aggregated as max absolute deviation |
| baseline - transaction costs recomputed - cost_aware | cost_i == V_pre_i * sum_j c_j /w_post - w_pre/ (tol 0.01) | 4.5e-05 | PASS | uniform rate derived from establishment row; max /computed - reported/ over 31 periods |
| baseline - value_post == value_pre - cost - cost_aware | value_post_i == value_pre_i - cost_i (tol 0.02) | 0.0001 | PASS | per-period, aggregated as max absolute deviation |
| baseline - holding-period net return chain - cost_aware | value_pre_{i+1}/value_post_i - 1 == period_net_return_i (tol 1e-4) | 1e-08 | PASS | checked 30 transitions (last period has no successor) |
| baseline - net metrics recomputed from daily_values - cost_aware | cum/cagr/vol/sharpe/mdd/final recomputed == summary.csv (tol 1e-4 / 0.01) | {"max_dev_metric": 0.0, "final_dev": 0.0003} | PASS | recomputed from 1950 daily rows (full precision) |
| baseline - gross metrics recomputed from daily_values - cost_aware | cum/cagr/vol/sharpe/mdd/final recomputed == summary.csv (tol 1e-4 / 0.01) | {"max_dev_metric": 0.0, "final_dev": 0.0049} | PASS | recomputed from 1950 daily rows (full precision) |
| baseline - cumulative costs == sum of period costs - cost_aware | sum(cost_i) == cumulative_costs (tol 0.02) | 24420.03 | PASS | period_results.csv costs summed |
| baseline - total turnover == sum of period turnover - cost_aware | sum(turnover_i) == total_turnover (tol 1e-4) | 5.448711 | PASS | period_results.csv turnovers summed |
| baseline - cumulative costs pct of initial capital - cost_aware | sum(cost_i)/V0 == cumulative_costs_pct (tol 1e-5) | 0.02442 | PASS | initial capital 1,000,000 |
| baseline - n_periods consistent - cost_aware | count(period rows) == n_periods | 31 | PASS | period_results.csv row count vs summary.csv n_periods |
| baseline - weights sum to one (w_post) - cost_free | sum_j w_post_j == 1 for every period (tol 1e-5) | 0.0 | PASS | max /sum(w_post)-1/ over 31 periods from period_results.csv |
| baseline - weights sum to one (w_pre, after establishment) - cost_free | sum_j w_pre_j == 1 for period_index > 0 (tol 1e-5) | 0.0 | PASS | establishment period (idx 0) starts from cash (w_pre = 0) |
| baseline - one-way turnover recomputed - cost_free | turnover_i == 0.5 * sum_j /w_post - w_pre/ (tol 1e-4) | 0.0 | PASS | per-period, aggregated as max absolute deviation |
| baseline - transaction costs recomputed - cost_free | cost_i == V_pre_i * sum_j c_j /w_post - w_pre/ (tol 0.01) | 4.9e-05 | PASS | uniform rate derived from establishment row; max /computed - reported/ over 31 periods |
| baseline - value_post == value_pre - cost - cost_free | value_post_i == value_pre_i - cost_i (tol 0.02) | 0.0001 | PASS | per-period, aggregated as max absolute deviation |
| baseline - holding-period net return chain - cost_free | value_pre_{i+1}/value_post_i - 1 == period_net_return_i (tol 1e-4) | 0.0 | PASS | checked 30 transitions (last period has no successor) |
| baseline - net metrics recomputed from daily_values - cost_free | cum/cagr/vol/sharpe/mdd/final recomputed == summary.csv (tol 1e-4 / 0.01) | {"max_dev_metric": 0.0, "final_dev": 0.0034} | PASS | recomputed from 1950 daily rows (full precision) |
| baseline - gross metrics recomputed from daily_values - cost_free | cum/cagr/vol/sharpe/mdd/final recomputed == summary.csv (tol 1e-4 / 0.01) | {"max_dev_metric": 0.0, "final_dev": 0.0035} | PASS | recomputed from 1950 daily rows (full precision) |
| baseline - cumulative costs == sum of period costs - cost_free | sum(cost_i) == cumulative_costs (tol 0.02) | 24747.47 | PASS | period_results.csv costs summed |
| baseline - total turnover == sum of period turnover - cost_free | sum(turnover_i) == total_turnover (tol 1e-4) | 5.615277 | PASS | period_results.csv turnovers summed |
| baseline - cumulative costs pct of initial capital - cost_free | sum(cost_i)/V0 == cumulative_costs_pct (tol 1e-5) | 0.024747 | PASS | initial capital 1,000,000 |
| baseline - n_periods consistent - cost_free | count(period rows) == n_periods | 31 | PASS | period_results.csv row count vs summary.csv n_periods |
| baseline - weights sum to one (w_post) - equal_weight | sum_j w_post_j == 1 for every period (tol 1e-5) | 0.0 | PASS | max /sum(w_post)-1/ over 31 periods from period_results.csv |
| baseline - weights sum to one (w_pre, after establishment) - equal_weight | sum_j w_pre_j == 1 for period_index > 0 (tol 1e-5) | 0.0 | PASS | establishment period (idx 0) starts from cash (w_pre = 0) |
| baseline - one-way turnover recomputed - equal_weight | turnover_i == 0.5 * sum_j /w_post - w_pre/ (tol 1e-4) | 0.0 | PASS | per-period, aggregated as max absolute deviation |
| baseline - transaction costs recomputed - equal_weight | cost_i == V_pre_i * sum_j c_j /w_post - w_pre/ (tol 0.01) | 5e-05 | PASS | uniform rate derived from establishment row; max /computed - reported/ over 31 periods |
| baseline - value_post == value_pre - cost - equal_weight | value_post_i == value_pre_i - cost_i (tol 0.02) | 0.0001 | PASS | per-period, aggregated as max absolute deviation |
| baseline - holding-period net return chain - equal_weight | value_pre_{i+1}/value_post_i - 1 == period_net_return_i (tol 1e-4) | 0.0 | PASS | checked 30 transitions (last period has no successor) |
| baseline - net metrics recomputed from daily_values - equal_weight | cum/cagr/vol/sharpe/mdd/final recomputed == summary.csv (tol 1e-4 / 0.01) | {"max_dev_metric": 0.0, "final_dev": 0.0018} | PASS | recomputed from 1950 daily rows (full precision) |
| baseline - gross metrics recomputed from daily_values - equal_weight | cum/cagr/vol/sharpe/mdd/final recomputed == summary.csv (tol 1e-4 / 0.01) | {"max_dev_metric": 0.0, "final_dev": 0.0044} | PASS | recomputed from 1950 daily rows (full precision) |
| baseline - cumulative costs == sum of period costs - equal_weight | sum(cost_i) == cumulative_costs (tol 0.02) | 2953.48 | PASS | period_results.csv costs summed |
| baseline - total turnover == sum of period turnover - equal_weight | sum(turnover_i) == total_turnover (tol 1e-4) | 1.188027 | PASS | period_results.csv turnovers summed |
| baseline - cumulative costs pct of initial capital - equal_weight | sum(cost_i)/V0 == cumulative_costs_pct (tol 1e-5) | 0.002953 | PASS | initial capital 1,000,000 |
| baseline - n_periods consistent - equal_weight | count(period rows) == n_periods | 31 | PASS | period_results.csv row count vs summary.csv n_periods |
| baseline - period_results has expected columns | required columns present: strategy, period_index, rebalance_date, execution_date, value_pre, value_post, cost, turnover, period_net_return, period_gross_return, solver | {"missing": []} | PASS | period_results.csv schema |
| baseline - daily_values sane (dates span, positive values) | net/gross > 0 for every row; date span reported | {"first": "2018-03-29", "last": "2025-12-30", "all_positive": true} | PASS | daily_values.csv net/gross columns strictly positive |
| baseline - sensitivity_cost.csv @ 10 bps matches baseline run | cost_bps=10 row == summary.csv cost_aware/cost_free net metrics | {"cost_bps_present": true, "match": true} | PASS | the C2 baseline was run at 10 bps uniform cost (gamma sweep @ 2) |
| baseline - sensitivity_gamma.csv @ gamma 2 matches baseline run | gamma=2 row == summary.csv cost_aware net metrics | {"gamma_present": true, "match": true} | PASS | the C2 baseline used gamma=2 |
| baseline - long-only weights (w >= 0) | all w_pre / w_post >= -1e-8 (no short positions) | {"min_w_pre": 0.0, "min_w_post": 0.0} | PASS | period_results.csv weight columns; tolerance absorbs solver 1e-9 noise |
| baseline - signal dates strictly precede execution dates | execution_date > rebalance_date for every row | {"n_rows": 124, "min_gap_days": 1} | PASS | trades happen on the next trading day after the quarter-end signal (no same-day execution) |
| baseline - execution is the next available trading day after signal | execution_date in common calendar; no common trading date strictly between signal and execution | {"exec_in_calendar": 124, "rows_with_intervening_date": 0} | PASS | verified against data/market common trading calendar |
| baseline - design window uses only data before the signal (no look-ahead) | design_n_obs constant, <= count(common dates < signal), within [design_window_days-2, design_window_days] | {"design_window_days": 756, "design_n_obs_min": 755, "design_n_obs_max": 755, "n_rows_with_obs": 62, "min_avail_before_signal": 815} | PASS | design_n_obs defined on 62 rows (optimizer strategies); estimates at signal t use prices <= t only |
| baseline - net <= gross within each strategy | net(t) <= gross(t) for every row of every strategy (tol 1e-6) | {"net_le_gross": true} | PASS | transaction costs only ever reduce net value vs the gross curve |
| baseline - benchmark dates aligned across strategies | all strategies share the identical daily date set | {"n_strategies": 4, "n_distinct_date_sets": 1} | PASS | daily_values.csv date columns per strategy |
| baseline - exact cost-compounding identity - buy_hold | net_final == gross_final - sum(cost_i * growth_i) (tol 0.05) | {"exact_expected": 2520688.9, "net_final": 2520688.9, "dev": 0.0, "naive_gap_net_minus(gross-costs)": -1523.21} | PASS | growth_i measured on the gross daily curve from execution close to end; naive identity gap is expected (cost compounding), not a defect |
| baseline - exact cost-compounding identity - cost_aware | net_final == gross_final - sum(cost_i * growth_i) (tol 0.05) | {"exact_expected": 4296067.33, "net_final": 4296067.33, "dev": 0.0, "naive_gap_net_minus(gross-costs)": -22675.23} | PASS | growth_i measured on the gross daily curve from execution close to end; naive identity gap is expected (cost compounding), not a defect |
| baseline - exact cost-compounding identity - cost_free | net_final == gross_final - sum(cost_i * growth_i) (tol 0.05) | {"exact_expected": 4235034.62, "net_final": 4235034.62, "dev": 0.0003, "naive_gap_net_minus(gross-costs)": -23106.39} | PASS | growth_i measured on the gross daily curve from execution close to end; naive identity gap is expected (cost compounding), not a defect |
| baseline - exact cost-compounding identity - equal_weight | net_final == gross_final - sum(cost_i * growth_i) (tol 0.05) | {"exact_expected": 2451649.5, "net_final": 2451649.5, "dev": 0.0001, "naive_gap_net_minus(gross-costs)": -2880.03} | PASS | growth_i measured on the gross daily curve from execution close to end; naive identity gap is expected (cost compounding), not a defect |
| fresh - run_meta tickers match period_results weight columns | tickers == ['SPY', 'QQQ', 'GLD', 'AGG'] | ["AGG", "GLD", "QQQ", "SPY"] | PASS | from run_meta.json inputs and w_post_* column names |
| fresh - initial capital matches first period value_pre | value_pre[period 0] == 2500000.0 | 2500000.0 | PASS | period_results.csv row 0 |
| fresh - strategy sets consistent across artifacts | summary == period_results == daily_values strategy sets | {"summary": ["buy_hold", "cost_aware", "cost_free", "equal_weight"], "periods": ["buy_hold", "cost_aware", "cost_free", "equal_weight"], ... | PASS | summary.csv / period_results.csv / daily_values.csv |
| fresh - weights sum to one (w_post) - buy_hold | sum_j w_post_j == 1 for every period (tol 1e-5) | 0.0 | PASS | max /sum(w_post)-1/ over 27 periods from period_results.csv |
| fresh - weights sum to one (w_pre, after establishment) - buy_hold | sum_j w_pre_j == 1 for period_index > 0 (tol 1e-5) | 0.0 | PASS | establishment period (idx 0) starts from cash (w_pre = 0) |
| fresh - one-way turnover recomputed - buy_hold | turnover_i == 0.5 * sum_j /w_post - w_pre/ (tol 1e-4) | 0.0 | PASS | per-period, aggregated as max absolute deviation |
| fresh - transaction costs recomputed - buy_hold | cost_i == V_pre_i * sum_j c_j /w_post - w_pre/ (tol 0.01) | 0.0 | PASS | per-ticker vector {'SPY': 0.0005, 'QQQ': 0.0008, 'GLD': 0.0012, 'AGG': 0.0006}; max /computed - reported/ over 27 periods |
| fresh - value_post == value_pre - cost - buy_hold | value_post_i == value_pre_i - cost_i (tol 0.02) | 0.0 | PASS | per-period, aggregated as max absolute deviation |
| fresh - holding-period net return chain - buy_hold | value_pre_{i+1}/value_post_i - 1 == period_net_return_i (tol 1e-4) | 0.0 | PASS | checked 26 transitions (last period has no successor) |
| fresh - net metrics recomputed from daily_values - buy_hold | cum/cagr/vol/sharpe/mdd/final recomputed == summary.csv (tol 1e-4 / 0.01) | {"max_dev_metric": 0.0, "final_dev": 0.0034} | PASS | recomputed from 1701 daily rows (full precision) |
| fresh - gross metrics recomputed from daily_values - buy_hold | cum/cagr/vol/sharpe/mdd/final recomputed == summary.csv (tol 1e-4 / 0.01) | {"max_dev_metric": 0.0, "final_dev": 0.0046} | PASS | recomputed from 1701 daily rows (full precision) |
| fresh - cumulative costs == sum of period costs - buy_hold | sum(cost_i) == cumulative_costs (tol 0.02) | 1937.5 | PASS | period_results.csv costs summed |
| fresh - total turnover == sum of period turnover - buy_hold | sum(turnover_i) == total_turnover (tol 1e-4) | 0.5 | PASS | period_results.csv turnovers summed |
| fresh - cumulative costs pct of initial capital - buy_hold | sum(cost_i)/V0 == cumulative_costs_pct (tol 1e-5) | 0.000775 | PASS | initial capital 2,500,000 |
| fresh - n_periods consistent - buy_hold | count(period rows) == n_periods | 27 | PASS | period_results.csv row count vs summary.csv n_periods |
| fresh - weights sum to one (w_post) - cost_aware | sum_j w_post_j == 1 for every period (tol 1e-5) | 0.0 | PASS | max /sum(w_post)-1/ over 27 periods from period_results.csv |
| fresh - weights sum to one (w_pre, after establishment) - cost_aware | sum_j w_pre_j == 1 for period_index > 0 (tol 1e-5) | 0.0 | PASS | establishment period (idx 0) starts from cash (w_pre = 0) |
| fresh - one-way turnover recomputed - cost_aware | turnover_i == 0.5 * sum_j /w_post - w_pre/ (tol 1e-4) | 0.0 | PASS | per-period, aggregated as max absolute deviation |
| fresh - transaction costs recomputed - cost_aware | cost_i == V_pre_i * sum_j c_j /w_post - w_pre/ (tol 0.01) | 4.7e-05 | PASS | per-ticker vector {'SPY': 0.0005, 'QQQ': 0.0008, 'GLD': 0.0012, 'AGG': 0.0006}; max /computed - reported/ over 27 periods |
| fresh - value_post == value_pre - cost - cost_aware | value_post_i == value_pre_i - cost_i (tol 0.02) | 0.0001 | PASS | per-period, aggregated as max absolute deviation |
| fresh - holding-period net return chain - cost_aware | value_pre_{i+1}/value_post_i - 1 == period_net_return_i (tol 1e-4) | 0.0 | PASS | checked 26 transitions (last period has no successor) |
| fresh - net metrics recomputed from daily_values - cost_aware | cum/cagr/vol/sharpe/mdd/final recomputed == summary.csv (tol 1e-4 / 0.01) | {"max_dev_metric": 0.0, "final_dev": 0.0025} | PASS | recomputed from 1701 daily rows (full precision) |
| fresh - gross metrics recomputed from daily_values - cost_aware | cum/cagr/vol/sharpe/mdd/final recomputed == summary.csv (tol 1e-4 / 0.01) | {"max_dev_metric": 0.0, "final_dev": 0.0004} | PASS | recomputed from 1701 daily rows (full precision) |
| fresh - cumulative costs == sum of period costs - cost_aware | sum(cost_i) == cumulative_costs (tol 0.02) | 37802.16 | PASS | period_results.csv costs summed |
| fresh - total turnover == sum of period turnover - cost_aware | sum(turnover_i) == total_turnover (tol 1e-4) | 5.047429 | PASS | period_results.csv turnovers summed |
| fresh - cumulative costs pct of initial capital - cost_aware | sum(cost_i)/V0 == cumulative_costs_pct (tol 1e-5) | 0.015121 | PASS | initial capital 2,500,000 |
| fresh - n_periods consistent - cost_aware | count(period rows) == n_periods | 27 | PASS | period_results.csv row count vs summary.csv n_periods |
| fresh - weights sum to one (w_post) - cost_free | sum_j w_post_j == 1 for every period (tol 1e-5) | 0.0 | PASS | max /sum(w_post)-1/ over 27 periods from period_results.csv |
| fresh - weights sum to one (w_pre, after establishment) - cost_free | sum_j w_pre_j == 1 for period_index > 0 (tol 1e-5) | 0.0 | PASS | establishment period (idx 0) starts from cash (w_pre = 0) |
| fresh - one-way turnover recomputed - cost_free | turnover_i == 0.5 * sum_j /w_post - w_pre/ (tol 1e-4) | 0.0 | PASS | per-period, aggregated as max absolute deviation |
| fresh - transaction costs recomputed - cost_free | cost_i == V_pre_i * sum_j c_j /w_post - w_pre/ (tol 0.01) | 4.4e-05 | PASS | per-ticker vector {'SPY': 0.0005, 'QQQ': 0.0008, 'GLD': 0.0012, 'AGG': 0.0006}; max /computed - reported/ over 27 periods |
| fresh - value_post == value_pre - cost - cost_free | value_post_i == value_pre_i - cost_i (tol 0.02) | 0.0001 | PASS | per-period, aggregated as max absolute deviation |
| fresh - holding-period net return chain - cost_free | value_pre_{i+1}/value_post_i - 1 == period_net_return_i (tol 1e-4) | 0.0 | PASS | checked 26 transitions (last period has no successor) |
| fresh - net metrics recomputed from daily_values - cost_free | cum/cagr/vol/sharpe/mdd/final recomputed == summary.csv (tol 1e-4 / 0.01) | {"max_dev_metric": 0.0, "final_dev": 0.0017} | PASS | recomputed from 1701 daily rows (full precision) |
| fresh - gross metrics recomputed from daily_values - cost_free | cum/cagr/vol/sharpe/mdd/final recomputed == summary.csv (tol 1e-4 / 0.01) | {"max_dev_metric": 0.0, "final_dev": 0.003} | PASS | recomputed from 1701 daily rows (full precision) |
| fresh - cumulative costs == sum of period costs - cost_free | sum(cost_i) == cumulative_costs (tol 0.02) | 39211.53 | PASS | period_results.csv costs summed |
| fresh - total turnover == sum of period turnover - cost_free | sum(turnover_i) == total_turnover (tol 1e-4) | 5.282623 | PASS | period_results.csv turnovers summed |
| fresh - cumulative costs pct of initial capital - cost_free | sum(cost_i)/V0 == cumulative_costs_pct (tol 1e-5) | 0.015685 | PASS | initial capital 2,500,000 |
| fresh - n_periods consistent - cost_free | count(period rows) == n_periods | 27 | PASS | period_results.csv row count vs summary.csv n_periods |
| fresh - weights sum to one (w_post) - equal_weight | sum_j w_post_j == 1 for every period (tol 1e-5) | 0.0 | PASS | max /sum(w_post)-1/ over 27 periods from period_results.csv |
| fresh - weights sum to one (w_pre, after establishment) - equal_weight | sum_j w_pre_j == 1 for period_index > 0 (tol 1e-5) | 0.0 | PASS | establishment period (idx 0) starts from cash (w_pre = 0) |
| fresh - one-way turnover recomputed - equal_weight | turnover_i == 0.5 * sum_j /w_post - w_pre/ (tol 1e-4) | 0.0 | PASS | per-period, aggregated as max absolute deviation |
| fresh - transaction costs recomputed - equal_weight | cost_i == V_pre_i * sum_j c_j /w_post - w_pre/ (tol 0.01) | 4.5e-05 | PASS | per-ticker vector {'SPY': 0.0005, 'QQQ': 0.0008, 'GLD': 0.0012, 'AGG': 0.0006}; max /computed - reported/ over 27 periods |
| fresh - value_post == value_pre - cost - equal_weight | value_post_i == value_pre_i - cost_i (tol 0.02) | 0.0001 | PASS | per-period, aggregated as max absolute deviation |
| fresh - holding-period net return chain - equal_weight | value_pre_{i+1}/value_post_i - 1 == period_net_return_i (tol 1e-4) | 0.0 | PASS | checked 26 transitions (last period has no successor) |
| fresh - net metrics recomputed from daily_values - equal_weight | cum/cagr/vol/sharpe/mdd/final recomputed == summary.csv (tol 1e-4 / 0.01) | {"max_dev_metric": 0.0, "final_dev": 0.0011} | PASS | recomputed from 1701 daily rows (full precision) |
| fresh - gross metrics recomputed from daily_values - equal_weight | cum/cagr/vol/sharpe/mdd/final recomputed == summary.csv (tol 1e-4 / 0.01) | {"max_dev_metric": 0.0, "final_dev": 0.0031} | PASS | recomputed from 1701 daily rows (full precision) |
| fresh - cumulative costs == sum of period costs - equal_weight | sum(cost_i) == cumulative_costs (tol 0.02) | 5505.54 | PASS | period_results.csv costs summed |
| fresh - total turnover == sum of period turnover - equal_weight | sum(turnover_i) == total_turnover (tol 1e-4) | 1.127689 | PASS | period_results.csv turnovers summed |
| fresh - cumulative costs pct of initial capital - equal_weight | sum(cost_i)/V0 == cumulative_costs_pct (tol 1e-5) | 0.002202 | PASS | initial capital 2,500,000 |
| fresh - n_periods consistent - equal_weight | count(period rows) == n_periods | 27 | PASS | period_results.csv row count vs summary.csv n_periods |
| fresh - period_results has expected columns | required columns present: strategy, period_index, rebalance_date, execution_date, value_pre, value_post, cost, turnover, period_net_return, period_gross_return, solver | {"missing": []} | PASS | period_results.csv schema |
| fresh - daily_values sane (dates span, positive values) | net/gross > 0 for every row; date span reported | {"first": "2018-03-29", "last": "2024-12-31", "all_positive": true} | PASS | daily_values.csv net/gross columns strictly positive |
| fresh - run_meta end_date matches last daily value date | end_date == 2024-12-31 | 2024-12-31 | PASS | run_meta.json inputs.end_date vs daily_values.csv last date |
| fresh - run_meta mode == compare | mode == compare | compare | PASS | fresh case ran the strategy comparison |
| fresh - sensitivity.json structure valid | cost_sweep [5,10,20,30,50]; gamma_sweep [1,2,5,7,10]; finite; costs_pct increasing | {"cost_bps": [5.0, 10.0, 20.0, 30.0, 50.0], "gamma": [1.0, 2.0, 5.0, 7.0, 10.0], "finite": true, "costs_pct_increasing": true} | PASS | sensitivity.json sweeps |
| fresh - compare_result.json structure valid | keys == disclosures/executions/sensitivity/signals/strategies; strategies match summary | {"keys": ["disclosures", "executions", "sensitivity", "signals", "strategies"], "strategies": ["buy_hold", "cost_aware", "cost_free", "eq... | PASS | compare_result.json (strategy comparison payload) |
| fresh - long-only weights (w >= 0) | all w_pre / w_post >= -1e-8 (no short positions) | {"min_w_pre": 0.0, "min_w_post": 0.0} | PASS | period_results.csv weight columns; tolerance absorbs solver 1e-9 noise |
| fresh - signal dates strictly precede execution dates | execution_date > rebalance_date for every row | {"n_rows": 108, "min_gap_days": 1} | PASS | trades happen on the next trading day after the quarter-end signal (no same-day execution) |
| fresh - execution is the next available trading day after signal | execution_date in common calendar; no common trading date strictly between signal and execution | {"exec_in_calendar": 108, "rows_with_intervening_date": 0} | PASS | verified against data/market common trading calendar |
| fresh - design window uses only data before the signal (no look-ahead) | design_n_obs constant, <= count(common dates < signal), within [design_window_days-2, design_window_days] | {"design_window_days": 756, "design_n_obs_min": 755, "design_n_obs_max": 755, "n_rows_with_obs": 54, "min_avail_before_signal": 815} | PASS | design_n_obs defined on 54 rows (optimizer strategies); estimates at signal t use prices <= t only |
| fresh - net <= gross within each strategy | net(t) <= gross(t) for every row of every strategy (tol 1e-6) | {"net_le_gross": true} | PASS | transaction costs only ever reduce net value vs the gross curve |
| fresh - benchmark dates aligned across strategies | all strategies share the identical daily date set | {"n_strategies": 4, "n_distinct_date_sets": 1} | PASS | daily_values.csv date columns per strategy |
| fresh - exact cost-compounding identity - buy_hold | net_final == gross_final - sum(cost_i * growth_i) (tol 0.05) | {"exact_expected": 5601490.4, "net_final": 5601490.4, "dev": 0.0, "naive_gap_net_minus(gross-costs)": -2407.02} | PASS | growth_i measured on the gross daily curve from execution close to end; naive identity gap is expected (cost compounding), not a defect |
| fresh - exact cost-compounding identity - cost_aware | net_final == gross_final - sum(cost_i * growth_i) (tol 0.05) | {"exact_expected": 6250184.31, "net_final": 6250184.31, "dev": 0.0001, "naive_gap_net_minus(gross-costs)": -18336.85} | PASS | growth_i measured on the gross daily curve from execution close to end; naive identity gap is expected (cost compounding), not a defect |
| fresh - exact cost-compounding identity - cost_free | net_final == gross_final - sum(cost_i * growth_i) (tol 0.05) | {"exact_expected": 6167907.27, "net_final": 6167907.27, "dev": 0.0003, "naive_gap_net_minus(gross-costs)": -19068.92} | PASS | growth_i measured on the gross daily curve from execution close to end; naive identity gap is expected (cost compounding), not a defect |
| fresh - exact cost-compounding identity - equal_weight | net_final == gross_final - sum(cost_i * growth_i) (tol 0.05) | {"exact_expected": 5407306.43, "net_final": 5407306.43, "dev": 0.0005, "naive_gap_net_minus(gross-costs)": -4172.65} | PASS | growth_i measured on the gross daily curve from execution close to end; naive identity gap is expected (cost compounding), not a defect |
| cross-scope - fresh case is a distinct configuration | ticker subset of baseline universe; capital, end date, gamma differ | {"baseline_tickers": ["AGG", "EFA", "GLD", "IWM", "QQQ", "SPY"], "fresh_tickers": ["AGG", "GLD", "QQQ", "SPY"], "baseline_capital": 10000... | PASS | fresh case: SPY/QQQ/GLD/AGG, 2.5M capital, end 2024-12-31, gamma=3, tau=2, per-ticker costs [5,8,12,6] bps |

## Summary

- Total checks: **133**
- Passed: **133**
- Failed: **0**

**Verdict: ALL CHECKS PASS.** The C2 baseline and fresh-case outputs are
internally consistent and reproduce the documented reference formulas
within the stated tolerances. No fabricated or materially inconsistent
financial results were found.

## Note on the cost-compounding identity

The naive identity `net_final == gross_final - cumulative_costs` does not hold
exactly: costs are deducted at each execution date and the residual cash keeps
earning the portfolio return until the end. The exact identity is
`net_final == gross_final - sum(cost_i * growth_i)`, where `growth_i` is the growth
of $1 from the close of the period-i execution date to the end, measured along the
cost-free gross daily curve. This property is present in the C2 baseline too; it is
checked explicitly and the naive gap is reported for information only.
