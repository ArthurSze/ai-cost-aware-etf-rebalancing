"""Walk-forward backtesting endpoint (C3) — real C2 engine computation.

POST /api/backtest
  Runs the reviewed C2 walk-forward engine on REAL historical adjusted closes:
  signal on the last trading day of each calendar quarter, execution on the
  next trading day at its closing price, costs deducted at execution, actual
  post-cost holdings rolled forward, net and gross reported separately.
"""
from __future__ import annotations

from fastapi import APIRouter

from backend.app.core.errors import APIError
from backend.app.core.responses import ok
from backend.app.models.schemas import BacktestRequest
from backend.app.services.api_views import (
    backtest_view,
    disclosures_payload,
    load_prices_for_request,
)
from backend.app.services.backtest import BacktestConfig, BacktestError, run_backtest

router = APIRouter(tags=["backtest"])


@router.post("/api/backtest")
def backtest(req: BacktestRequest) -> dict:
    prices, _report = load_prices_for_request(req.tickers, req.start_date, req.end_date)

    cfg = BacktestConfig(
        prices=prices,
        strategy=req.strategy,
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
        result = run_backtest(cfg)
    except BacktestError as exc:
        raise APIError(str(exc), code="BACKTEST_ERROR") from exc

    data = backtest_view(result, disclosures_payload())
    return ok(data, message="Walk-forward backtest completed (real C2 engine).")
