# API Specification — Stage C3 (Engine API & Frontend Integration)

All endpoints return the uniform envelope:

```json
{ "status": "ok" | "demo" | "not_implemented" | "error",
  "message": "...", "data": {...}, "error": null | {"code": "...", "message": "..."} }
```

Interactive OpenAPI docs: <http://127.0.0.1:8000/docs>.

Real engine endpoints (`optimize`, `backtest`, `compare`) compute results from
the actual C1/C2 services on real historical adjusted closes
(`data/market/*.csv`, yfinance `auto_adjust=True`, 2015-01-02 → 2025-12-30).
**No results are hardcoded; sample/synthetic data is never used when a real
computation is requested.** Every engine response embeds a `disclosures` array
(signal/execution convention, cost assumption, adjusted-close price basis,
rf=0, sample-mean/corner-solution limitations).

Available tickers: `SPY, QQQ, IWM, EFA, GLD, AGG` (unknown tickers → `400
UNKNOWN_TICKERS`; duplicates → `400 DUPLICATE_TICKERS`).

---

## POST /api/optimize — cost-aware optimization (C1 engine)

Runs a single-period cost-aware optimization: `min_w (γ/2)·wᵀΣw − μᵀw +
τ·Σᵢcᵢ·|wᵢ−wᵢ_old|`, long-only, fully invested, with optional max-position /
turnover caps. μ/Σ are estimated from the design window ending at the as-of
date (Ledoit-Wolf shrinkage on request); realized cost `V·Σᵢcᵢ·|Δwᵢ|` is
independent of τ.

### Request

```json
{
  "tickers": ["SPY", "QQQ", "IWM", "EFA", "GLD", "AGG"],
  "start_date": null,
  "end_date": null,
  "lookback_days": 756,
  "gamma": 2.0,
  "tau": 1.0,
  "cost_bps": 10.0,
  "w_old": [0.1667, 0.1667, 0.1667, 0.1667, 0.1667, 0.1667],
  "cash_mode": "separate",
  "max_position": null,
  "turnover_max": null,
  "shrink": true,
  "portfolio_value": 1000000.0
}
```

- `cost_bps` may be a uniform number or a per-asset array.
- `w_old` (current weights) is optional; default is equal weight. It must sum
  to 1 (Pydantic `422` otherwise).
- `end_date` sets the as-of date (default: last price date); `lookback_days`
  restricts the estimation window (default: all history up to as-of).

### Response (abridged, full example in `reports/c3_api_examples/_example_optimize.json`)

```json
{
  "status": "ok",
  "data": {
    "as_of_date": "2025-12-30",
    "universe": ["SPY", "QQQ", "IWM", "EFA", "GLD", "AGG"],
    "portfolio_value": 1000000.0,
    "config": { "gamma": 2.0, "tau": 1.0, "cost_bps": 10.0, "cash_mode": "separate",
                "max_position": null, "turnover_max": null, "shrink": true },
    "estimation": { "n_obs": 2764, "n_assets": 6, "annualization": 252,
                    "lookback_days": null, "shrinkage": true,
                    "shrinkage_intensity": 0.99222807, "labels": ["SPY", "..."] },
    "solver": "CLARABEL",
    "objective": -0.14782162,
    "expected_return": 0.183462,
    "expected_volatility": 0.1852216,
    "weights": { "SPY": 0.0, "QQQ": 0.8302214844, "IWM": 0.0,
                 "EFA": 0.0, "GLD": 0.169778515, "AGG": 0.0 },
    "w_old": { "SPY": 0.1666666667, "...": "..." },
    "trade": {
      "one_way_turnover": 0.66666667,
      "realized_cost": 1333.33,
      "buys_notional": 666666.67,
      "sells_notional": 666666.67,
      "legs": [ { "asset": "SPY", "direction": "sell", "weight_change": -0.1666666667,
                  "notional": 166666.67, "cost_rate": 0.001, "cost_amount": 166.67 }, "..."]
    },
    "disclosures": [ {"key": "execution_convention", "title": "...", "text": "..."}, "..."]
  }
}
```

---

## POST /api/backtest — walk-forward backtest (C2 engine)

Signal = last trading day of each calendar quarter (target chosen after that
close using only data `≤ t`); execution = next trading day at its closing
price; costs deducted at execution; actual post-cost holdings rolled forward.
Net and gross reported separately; the V0 baseline is included so the
establishment cost appears in cumulative return, CAGR and max drawdown.

### Request

```json
{
  "tickers": ["SPY", "QQQ", "IWM", "EFA", "GLD", "AGG"],
  "strategy": "cost_aware",
  "start_date": null,
  "end_date": null,
  "initial_capital": 1000000.0,
  "cost_bps": 10.0,
  "gamma": 2.0,
  "tau": 1.0,
  "design_window_days": 756,
  "risk_free_rate": 0.0,
  "shrink": true,
  "max_position": null,
  "turnover_max": null
}
```

`strategy` ∈ `cost_aware | cost_free | equal_weight | buy_hold`.

### Response (structure; full example in `reports/c3_api_examples/_example_backtest.json`)

```json
{
  "status": "ok",
  "data": {
    "strategy": "cost_aware",
    "universe": ["SPY", "QQQ", "IWM", "EFA", "GLD", "AGG"],
    "config": { "initial_capital": 1000000.0, "cost_bps": 10.0, "gamma": 2.0,
                "tau": 1.0, "design_window_days": 756, "risk_free_rate": 0.0, "...": "..." },
    "signals": ["2018-03-29", "...", "2025-09-30"],
    "executions": ["2018-04-02", "...", "2025-10-01"],
    "periods": [
      { "period_index": 0, "signal_date": "2018-03-29", "execution_date": "2018-04-02",
        "value_pre": 1000000.0, "value_post": 999000.0, "cost": 1000.0,
        "turnover": 0.83333333, "design_n_obs": 755, "solver": "CLARABEL",
        "period_net_return": null, "period_gross_return": null,
        "weights_pre": {"SPY": 0.0, "...": "..."}, "weights_post": {"SPY": 0.167, "...": "..."} }, "..."
    ],
    "daily": { "dates": ["2018-03-29", "..."], "net": [1000000.0, "..."], "gross": [1000000.0, "..."] },
    "metrics_net": { "cumulative_return": 3.296067, "annualized_return": 0.207292,
                     "annualized_volatility": 0.218977, "sharpe": 0.970924,
                     "max_drawdown": -0.356863, "final_value": 4296067.33, "days": 1950 },
    "metrics_gross": { "...": "same trades, no cost deduction" },
    "total_turnover": 5.448711,
    "cumulative_costs": 24420.03,
    "cumulative_costs_pct": 0.02442,
    "establishment_cost": 1000.0,
    "n_periods": 31,
    "disclosures": [...]
  }
}
```

> The values above are the **pinned C2 reference numbers** and are asserted in
> `backend/tests/test_c3_api.py` (`test_backtest_matches_pinned_c2_results`).

---

## POST /api/compare — four-strategy comparison (C2 engine)

Runs all four strategies on identical dates/universe/initial capital/price
basis. `include_sensitivity` (default `true`) also runs cost
(5/10/20/30/50 bps) and risk-aversion (γ=1/2/5/7/10) sweeps for
`cost_aware` and `cost_free`.

### Request

```json
{
  "tickers": ["SPY", "QQQ", "IWM", "EFA", "GLD", "AGG"],
  "initial_capital": 1000000.0,
  "cost_bps": 10.0,
  "gamma": 2.0,
  "tau": 1.0,
  "design_window_days": 756,
  "risk_free_rate": 0.0,
  "shrink": true,
  "include_sensitivity": true
}
```

### Response (structure; full example in `reports/c3_api_examples/_example_compare.json`)

```json
{
  "status": "ok",
  "data": {
    "signals": ["2018-03-29", "..."],
    "executions": ["2018-04-02", "..."],
    "strategies": {
      "cost_aware":   { "metrics_net": {...}, "metrics_gross": {...}, "total_turnover": 5.448711,
                        "cumulative_costs": 24420.03, "cumulative_costs_pct": 0.02442,
                        "establishment_cost": 1000.0, "n_periods": 31,
                        "daily": {"dates": [...], "net": [...], "gross": [...]} },
      "cost_free":    { "...": "τ=0 in decisions; costs still deducted" },
      "equal_weight": { "...": "quarterly 1/n rebalancing" },
      "buy_hold":     { "...": "initial 1/n, no trading; turnover = 0.5, costs = 1000.0" }
    },
    "sensitivity": {
      "cost_sweep":  [ { "cost_bps": 5.0, "cost_aware_net_cagr": 0.207042,
                         "cost_aware_net_vol": 0.218734, "cost_aware_net_sharpe": 0.97081,
                         "cost_aware_turnover": 5.532227, "cost_aware_costs_pct": 0.01233,
                         "cost_free_net_cagr": 0.205937, "...": "..." }, "..." ],
      "gamma_sweep": [ { "gamma": 1.0, "cost_aware_net_cagr": ..., "...": "..." }, "..." ]
    },
    "disclosures": [...]
  }
}
```

`buy_hold` pays only the establishment cost (`V0·Σcᵢwᵢ` = $1,000 at 10 bps) and
has one-way turnover exactly 0.5 — both asserted in tests.

---

## Other endpoints

- `GET /api/health` — service health (200 `ok`).
- `GET /api/meta` — app version (`0.3.0`), stage (`C3`), `engine_status`
  (`optimize/backtest/compare = ready`), market-data info and the full
  `disclosures` list.
- `POST /api/portfolio/validate` — input validation (unchanged).
- `GET /api/data/sample` — labelled **synthetic** sample dashboard data
  (unchanged, always marked `ILLUSTRATIVE SAMPLE DATA`).
- `POST /api/data/upload` — user CSV upload + parse (unchanged).
- `POST /api/explain` — `demo` (unchanged until C4).
- `GET /api/report`, `GET /api/report/csv` — demo report/CSV (unchanged).

## Error codes

| HTTP | Code | Meaning |
|---|---|---|
| 400 | `UNKNOWN_TICKERS` | ticker not in the real-data universe |
| 400 | `DUPLICATE_TICKERS` | repeated ticker in one request |
| 400 | `INSUFFICIENT_DATA` | too little aligned history |
| 400 | `ESTIMATION_ERROR` | estimation failed on the window |
| 400 | `OPTIMIZE_ERROR` / `BACKTEST_ERROR` / `COMPARE_ERROR` | engine-level failure |
| 422 | — | Pydantic validation (bad strategy, non-summing `w_old`, negative gamma…) |
| 500 | `INTERNAL_ERROR` | unhandled failure (details not leaked) |
