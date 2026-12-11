"""Strategy comparison endpoint (C3) — real C2 engine computation.

POST /api/compare
  Runs all four strategies (cost-aware, cost-free, equal-weight, buy-and-hold)
  on identical dates/universe/initial capital/price basis, reporting net and
  gross separately, plus optional cost and risk-aversion sensitivity sweeps.
"""
from __future__ import annotations

from fastapi import APIRouter

from backend.app.core.errors import APIError
from backend.app.core.responses import ok
from backend.app.models.schemas import CompareRequest
from backend.app.services.api_views import (
    comparison_view,
    disclosures_payload,
    load_prices_for_request,
)
from backend.app.services.backtest import BacktestConfig, BacktestError, run_comparison, run_sensitivity

router = APIRouter(tags=["compare"])

_COST_SWEEP_BPS = [5.0, 10.0, 20.0, 30.0, 50.0]
_GAMMA_SWEEP = [1.0, 2.0, 5.0, 7.0, 10.0]


@router.post("/api/compare")
def compare(req: CompareRequest) -> dict:
    prices, _report = load_prices_for_request(req.tickers, req.start_date, req.end_date)

    cfg = BacktestConfig(
        prices=prices,
        strategy="cost_aware",  # run_comparison overrides per strategy
        initial_capital=req.initial_capital,
        cost_bps=req.cost_bps,
        gamma=req.gamma,
        tau=req.tau,
        max_position=req.max_position,
        turnover_max=req.turnover_max,
        design_window_days=req.design_window_days,
        risk_free_rate=req.risk_free_rate,
        shrink=req.shrink,
        end=req.end_date.isoformat() if req.end_date else None,
    )
    try:
        results = run_comparison(cfg)
        sensitivity = (
            run_sensitivity(cfg, costs_bps=_COST_SWEEP_BPS, gammas=_GAMMA_SWEEP)
            if req.include_sensitivity
            else None
        )
    except BacktestError as exc:
        raise APIError(str(exc), code="COMPARE_ERROR") from exc

    data = comparison_view(results, sensitivity, disclosures_payload())
    return ok(data, message="Four-strategy comparison completed (real C2 engine).")
