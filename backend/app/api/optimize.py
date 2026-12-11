"""Optimization endpoint (C3) — real C1 engine computation.

POST /api/optimize
  Runs the cost-aware optimizer (CVXPY QP, C1) on REAL historical adjusted
  closes from data/market/. All results are computed by the actual engine;
  nothing is hardcoded and no sample data is used when a real computation is
  requested. Research disclosures are included in the response.
"""
from __future__ import annotations

import numpy as np

from fastapi import APIRouter

from backend.app.core.errors import APIError
from backend.app.core.responses import ok
from backend.app.models.schemas import OptimizeRequest
from backend.app.services.api_views import (
    disclosures_payload,
    load_prices_for_request,
    optimize_view,
)
from backend.app.services.estimator import estimate_from_prices
from backend.app.services.optimizer import OptimizeError, OptimizeInputs, solve_cvxpy

router = APIRouter(tags=["optimization"])


@router.post("/api/optimize")
def optimize(req: OptimizeRequest) -> dict:
    prices, _report = load_prices_for_request(req.tickers, req.start_date, req.end_date)

    # Estimation window ends at the as-of date (default: last price date).
    as_of = prices.index[-1]
    history = prices.loc[:as_of]
    try:
        est = estimate_from_prices(history, lookback_days=req.lookback_days, shrink=req.shrink)
    except Exception as exc:  # noqa: BLE001 - clean API error
        raise APIError(str(exc), code="ESTIMATION_ERROR") from exc

    n = len(req.tickers)
    if req.w_old is not None:
        if len(req.w_old) != n:
            raise APIError(
                f"w_old must have one weight per ticker ({n}), got {len(req.w_old)}.",
                code="W_OLD_LENGTH",
            )
        w_old = np.asarray(req.w_old, dtype=float)
    else:
        w_old = np.full(n, 1.0 / n)

    inp = OptimizeInputs(
        mu=est.mu,
        sigma=est.sigma,
        w_old=w_old,
        gamma=req.gamma,
        tau=req.tau,
        cost_bps=req.cost_bps,
        max_position=req.max_position,
        turnover_max=req.turnover_max,
        cash_mode=req.cash_mode,
        portfolio_value=req.portfolio_value,
        labels=req.tickers,
    )
    try:
        result = solve_cvxpy(inp)
    except OptimizeError as exc:
        raise APIError(str(exc), code="OPTIMIZE_ERROR") from exc

    w_old_payload = {t: round(float(w), 10) for t, w in zip(req.tickers, w_old)}
    data = optimize_view(
        result,
        est,
        as_of_date=as_of.strftime("%Y-%m-%d"),
        portfolio_value=req.portfolio_value,
        w_old_payload=w_old_payload,
        disclosures=disclosures_payload(),
    )
    return ok(data, message="Cost-aware optimization completed (real C1 engine).")
