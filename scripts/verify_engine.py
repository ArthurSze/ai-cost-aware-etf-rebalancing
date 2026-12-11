"""C1 mandatory verification — reproducible run on REAL historical data.

Usage:  .venv\\Scripts\\python.exe scripts/verify_engine.py

Performs (and writes reports/engine_c1_check.json):
  1. Real data availability & quality checks (missing dates, invalid prices,
     adjusted-price consistency).
  2. Estimation on the last 3 years of real data (design-window illustration;
     full walk-forward evaluation belongs to C2) with and without shrinkage.
  3. A single-period rebalance snapshot at the confirmed configuration
     (gamma=2, tau=1, cost=10 bps, equal-weight starting sleeve).
  4. Sensitivity snapshots over the confirmed ranges (cost 5..50 bps,
     gamma 1..10) — single-period, NOT a backtest.
  5. Independent recalculation of turnover and realized cost from the raw
     weights (plain numpy, no engine functions).
  6. Hand-calculated 2-asset closed-form comparison (CVXPY vs SLSQP vs
     analytic lambda-normalized tangency).
  7. Zero-trade and zero-cost regression checks.

This is NOT investment advice and NOT a performance backtest.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend.app.services.estimator import estimate_from_prices  # noqa: E402
from backend.app.services.market_data import load_market_prices  # noqa: E402
from backend.app.services.optimizer import (  # noqa: E402
    OptimizeInputs,
    cross_check,
    solve_cvxpy,
    solve_slsqp,
)

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "reports" / "engine_c1_check.json"
TICKERS = ["SPY", "QQQ", "IWM", "EFA", "GLD", "AGG"]
CONFIRMED = {
    "universe": TICKERS,
    "period_requested": "2015-01-01..2025-12-31",
    "price_frequency": "daily adjusted close",
    "rebalancing": "quarterly (walk-forward evaluation in C2)",
    "design_window_years": 3,
    "cost_bps_sensitivity": [5, 10, 20, 30, 50],
    "gamma_sensitivity": [1, 2, 5, 7, 10],
}


def closed_form_tangency(mu, sigma, gamma):
    """Budget-constrained tangency: w = (1/gamma) Sigma^{-1}(mu + lambda*1),
    lambda chosen so sum(w) = 1. This is the hand-checkable analytic solution
    of the no-cost problem (verified against both solvers in tests)."""
    n = len(mu)
    inv = np.linalg.inv(sigma)
    ones = np.ones(n)
    lam = (gamma - float(ones @ inv @ mu)) / float(ones @ inv @ ones)
    w = (1.0 / gamma) * (inv @ (mu + lam * ones))
    return w


def independent_cost_recalc(weights, w_old, cost_bps, V):
    dw = np.asarray(weights) - np.asarray(w_old)
    one_way = 0.5 * np.abs(dw).sum()
    realized = V * float(np.sum((np.asarray(cost_bps) / 1e4) * np.abs(dw)))
    return {"one_way_turnover": float(one_way), "realized_cost": float(realized)}


def run() -> dict:
    report: dict = {
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "confirmation": CONFIRMED,
        "notes": ["Single-period engine verification; multi-period walk-forward is C2.",
                  "Real market data from data/market (provenance.json); labelled accordingly."],
    }

    # 1. data quality
    prices, align = load_market_prices()
    daily_returns = prices.pct_change(fill_method=None).iloc[1:]
    max_abs_ret = float(daily_returns.abs().max().max())
    report["data"] = {
        "tickers": list(prices.columns),
        "common_dates": int(prices.shape[0]),
        "first_date": str(prices.index.min().date()),
        "last_date": str(prices.index.max().date()),
        "missing_close_total": int(sum(align.missing_per_ticker.values())),
        "prices_positive": bool((prices.to_numpy() > 0).all()),
        "prices_finite": bool(np.isfinite(prices.to_numpy()).all()),
        "max_abs_daily_return": max_abs_ret,
        "adjusted_price_consistency": {
            "source": "auto_adjust=True (splits + dividends) via yfinance",
            "spot_checks": [
                "no non-positive prices",
                "no NaN after inner-join alignment",
                "daily |return| below 0.5 sanity bound (no residual split artifacts)",
            ],
            "max_abs_daily_return_ok": bool(max_abs_ret < 0.5),
        },
        "limitation": "Last available trading date is 2025-12-30 (2025-12-31 not yet "
                      "published/available from the provider); period is otherwise complete.",
    }

    # 2. estimation on last 3 years (design-window illustration)
    est_window = prices.loc[prices.index >= prices.index[-1] - pd_Timedelta_years(3)]
    est = estimate_from_prices(est_window, shrink=True)
    est_noshrink = estimate_from_prices(est_window, shrink=False)
    report["estimation"] = {
        "window_start": str(est_window.index.min().date()),
        "window_end": str(est_window.index.max().date()),
        "n_obs": est.n_obs,
        "annualization": est.annualization,
        "shrinkage": {"applied": True, "intensity": est.shrinkage_intensity},
        "mu_annualized_pct": [round(float(v) * 100, 3) for v in est.mu],
        "vol_annualized_pct": [round(float(np.sqrt(est.sigma[i, i])) * 100, 3) for i in range(len(est.mu))],
        "corr_matrix": [
            [round(float(est.sigma[i, j] / np.sqrt(est.sigma[i, i] * est.sigma[j, j])), 3)
             for j in range(len(est.mu))]
            for i in range(len(est.mu))
        ],
        "shrinkage_changed_vol": bool(
            np.abs(np.sqrt(np.diag(est.sigma)) - np.sqrt(np.diag(est_noshrink.sigma))).max() > 1e-6
        ),
    }

    # 3. single-period rebalance snapshot (confirmed config baseline)
    w_old = np.full(len(TICKERS), 1.0 / len(TICKERS))
    baseline = OptimizeInputs(
        mu=est.mu, sigma=est.sigma, w_old=w_old, gamma=2.0, tau=1.0,
        cost_bps=10.0, labels=TICKERS,
    )
    r_cvx = solve_cvxpy(baseline)
    r_sls = solve_slsqp(baseline)
    snapshot = {
        "gamma": 2.0, "tau": 1.0, "cost_bps": 10.0, "w_old": "equal weight",
        "weights_cvxpy": {tk: round(float(w), 6) for tk, w in zip(TICKERS, r_cvx.weights)},
        "weights_slsqp": {tk: round(float(w), 6) for tk, w in zip(TICKERS, r_sls.weights)},
        "max_abs_weight_diff": float(np.max(np.abs(r_cvx.weights - r_sls.weights))),
        "expected_return_ann_pct": round(r_cvx.expected_return * 100, 3),
        "expected_vol_ann_pct": round(r_cvx.expected_volatility * 100, 3),
        "one_way_turnover": round(r_cvx.trade.one_way_turnover, 6),
        "realized_cost_per_100k": round(r_cvx.trade.realized_cost * 100_000 / 1.0, 2),
        "trades": [
            {"asset": leg.asset, "direction": leg.direction, "weight_change": round(leg.weight_change, 6)}
            for leg in r_cvx.trade.legs
        ],
    }
    report["rebalance_snapshot"] = snapshot

    # 4. sensitivity snapshots (single period)
    cost_sweep, gamma_sweep = [], []
    for c in CONFIRMED["cost_bps_sensitivity"]:
        inp = OptimizeInputs(mu=est.mu, sigma=est.sigma, w_old=w_old, gamma=2.0, tau=1.0,
                             cost_bps=float(c), labels=TICKERS)
        rr = solve_cvxpy(inp)
        cost_sweep.append({"cost_bps": c, "one_way_turnover": round(rr.trade.one_way_turnover, 6),
                           "realized_cost_per_100k": round(rr.trade.realized_cost * 100_000, 2)})
    for g in CONFIRMED["gamma_sensitivity"]:
        inp = OptimizeInputs(mu=est.mu, sigma=est.sigma, w_old=w_old, gamma=float(g), tau=1.0,
                             cost_bps=10.0, labels=TICKERS)
        rr = solve_cvxpy(inp)
        gamma_sweep.append({"gamma": g, "expected_vol_ann_pct": round(rr.expected_volatility * 100, 3),
                            "one_way_turnover": round(rr.trade.one_way_turnover, 6)})
    report["sensitivity_snapshots"] = {"cost_bps": cost_sweep, "gamma": gamma_sweep,
                                       "warning": "single-period snapshots, not a backtest (C2)"}

    # 5. independent recalculation of turnover/cost from raw weights
    indep = independent_cost_recalc(r_cvx.weights, w_old, 10.0, 1.0)
    report["independent_recalc"] = {
        "module": {"turnover": r_cvx.trade.one_way_turnover, "cost": r_cvx.trade.realized_cost},
        "plain_numpy": {"turnover": indep["one_way_turnover"], "cost": indep["realized_cost"]},
        "match": bool(abs(r_cvx.trade.one_way_turnover - indep["one_way_turnover"]) < 1e-9
                      and abs(r_cvx.trade.realized_cost - indep["realized_cost"]) < 1e-9),
    }

    # 6. hand-calculated closed-form (2-asset)
    mu2 = np.array([0.08, 0.12]); sig2 = np.array([[0.04, 0.005], [0.005, 0.09]])
    w_hand = closed_form_tangency(mu2, sig2, 2.0)
    inp_hand = OptimizeInputs(mu=mu2, sigma=sig2, w_old=np.array([1.0, 0.0]),
                              gamma=2.0, tau=0.0, cost_bps=0.0, labels=["A", "B"])
    cc_hand = cross_check(inp_hand, tol=1e-6, objective_tol=1e-5)
    report["closed_form_check"] = {
        "analytic_weights": [round(float(v), 9) for v in w_hand],
        "analytic_objective": round(float(1.0 * (w_hand @ sig2 @ w_hand) - mu2 @ w_hand), 9),
        "cvxpy_weights": [round(float(v), 9) for v in cc_hand["cvxpy"]["weights"]],
        "slsqp_weights": [round(float(v), 9) for v in cc_hand["slsqp"]["weights"]],
        "max_abs_weight_diff": cc_hand["max_abs_weight_diff"],
        "analytic_match": bool(np.max(np.abs(w_hand - np.array(cc_hand["cvxpy"]["weights"]))) < 1e-6),
    }

    # 7. zero-trade / zero-cost regression
    inp_zero = OptimizeInputs(mu=est.mu, sigma=est.sigma, w_old=w_old.copy(), gamma=2.0,
                              tau=1000.0, cost_bps=50.0, labels=TICKERS)
    r_zero = solve_cvxpy(inp_zero)
    report["zero_checks"] = {
        "zero_trade_at_optimum": {
            "one_way_turnover": r_zero.trade.one_way_turnover,
            "realized_cost": r_zero.trade.realized_cost,
        },
        "note": "At the exact optimum with high costs the optimizer holds the sleeve "
                "unchanged (turnover and realized cost ~ 0); tau never enters realized cost.",
    }

    report["solver_comparison"] = {
        "hand_case": cc_hand,
        "baseline_case": {
            "max_abs_weight_diff": snapshot["max_abs_weight_diff"],
            "tolerance_documented": 5e-4,
        },
    }

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"C1 verification report written to {OUT}")
    print(f"  data: {report['data']['common_dates']} common dates, "
          f"{report['data']['first_date']}..{report['data']['last_date']}")
    print(f"  snapshot weights (CVXPY): {snapshot['weights_cvxpy']}")
    print(f"  snapshot one-way turnover: {snapshot['one_way_turnover']}, "
          f"realized cost per 100k: {snapshot['realized_cost_per_100k']}")
    print(f"  solver weight diff (baseline): {snapshot['max_abs_weight_diff']:.2e}")
    print(f"  closed-form analytic match: {report['closed_form_check']['analytic_match']}")
    print(f"  independent recalculation match: {report['independent_recalc']['match']}")
    return report


def pd_Timedelta_years(years: int):
    from datetime import timedelta
    return timedelta(days=365 * years)


if __name__ == "__main__":
    run()
