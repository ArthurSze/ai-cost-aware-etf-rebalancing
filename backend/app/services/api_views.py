"""C3 API view layer: price loading and JSON-safe serialization of engine
results (real C1/C2 computations). Routers stay thin; all financial logic is
in the C1/C2 services (estimator, optimizer, trades, backtest, market_data).
"""
from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from backend.app.core.config import (
    MARKET_TICKERS,
    RESEARCH_DISCLOSURES,
)
from backend.app.core.errors import APIError
from backend.app.services.backtest import BacktestResult
from backend.app.services.estimator import EstimationResult
from backend.app.services.market_data import AlignmentReport, load_market_prices
from backend.app.services.optimizer import OptimizeResult
from backend.app.services.trades import TradeResult


def disclosures_payload() -> list[dict[str, str]]:
    """The research disclosures required on every real computation."""
    return [dict(d) for d in RESEARCH_DISCLOSURES]


def load_prices_for_request(
    tickers: list[str],
    start: str | None = None,
    end: str | None = None,
) -> tuple[pd.DataFrame, AlignmentReport]:
    """Load and align real market data for an engine request.

    Raises APIError (400) with a clear message when tickers are unknown or
    data is insufficient — never silently substitutes tickers or dates.
    """
    if not tickers:
        raise APIError("tickers must not be empty.", code="EMPTY_TICKERS")
    unknown = [t for t in tickers if t not in MARKET_TICKERS]
    if unknown:
        raise APIError(
            f"Unknown ticker(s): {', '.join(unknown)}. Available real-data "
            f"tickers: {', '.join(MARKET_TICKERS)}.",
            code="UNKNOWN_TICKERS",
        )
    if len(set(tickers)) != len(tickers):
        raise APIError("tickers must not contain duplicates.", code="DUPLICATE_TICKERS")

    try:
        prices, report = load_market_prices(
            tickers=tickers,
            start=start,
            end=end,
            ffill_max_gap=0,
        )
    except Exception as exc:  # noqa: BLE001 - surface a clean API error
        raise APIError(str(exc), code="MARKET_DATA_ERROR") from exc
    if prices.shape[1] < 2 or prices.shape[0] < 60:
        raise APIError(
            "Insufficient aligned price history for the requested tickers/date "
            "range.",
            code="INSUFFICIENT_DATA",
        )
    return prices, report


def _trade_view(trade: TradeResult) -> dict[str, Any]:
    return {
        "one_way_turnover": round(float(trade.one_way_turnover), 8),
        "realized_cost": round(float(trade.realized_cost), 2),
        "buys_notional": round(float(trade.buys_notional), 2),
        "sells_notional": round(float(trade.sells_notional), 2),
        "gross_notional": round(float(trade.gross_notional), 2),
        "net_cash_change": round(float(trade.net_cash_change), 2),
        "cash_after": round(float(trade.cash_after), 2) if trade.cash_after is not None else None,
        "legs": [
            {
                "asset": leg.asset,
                "direction": leg.direction,
                "weight_change": round(float(leg.weight_change), 10),
                "notional": round(float(leg.notional), 2),
                "cost_rate": round(float(leg.cost_rate), 10),
                "cost_amount": round(float(leg.cost_amount), 2),
            }
            for leg in trade.legs
        ],
    }


def _estimation_view(est: EstimationResult) -> dict[str, Any]:
    return {
        "n_obs": est.n_obs,
        "n_assets": est.n_assets,
        "annualization": est.annualization,
        "lookback_days": est.lookback_days,
        "shrinkage": est.shrinkage,
        "shrinkage_intensity": (
            round(float(est.shrinkage_intensity), 8)
            if est.shrinkage_intensity is not None
            else None
        ),
        "labels": est.labels,
    }


def optimize_view(
    result: OptimizeResult,
    est: EstimationResult,
    as_of_date: str,
    portfolio_value: float,
    w_old_payload: dict[str, float] | None,
    disclosures: list[dict[str, str]],
) -> dict[str, Any]:
    return {
        "as_of_date": as_of_date,
        "universe": est.labels,
        "portfolio_value": round(float(portfolio_value), 2),
        "config": {
            "gamma": float(result.gamma),
            "tau": float(result.tau),
            "cost_bps": (
                [round(float(c), 6) for c in result.cost_bps]
                if not np.isscalar(result.cost_bps)
                else float(result.cost_bps)
            ),
            "cash_mode": result.cash_mode,
            "max_position": result.max_position,
            "turnover_max": result.turnover_max,
            "shrink": est.shrinkage,
        },
        "estimation": _estimation_view(est),
        "solver": result.solver_name,
        "status": result.status,
        "objective": round(float(result.objective), 8),
        "expected_return": round(float(result.expected_return), 8),
        "expected_variance": round(float(result.expected_variance), 8),
        "expected_volatility": round(float(result.expected_volatility), 8),
        "weights": {
            lab: round(float(w), 10)
            for lab, w in zip(est.labels, result.weights[: len(est.labels)])
        },
        "w_old": w_old_payload,
        "trade": _trade_view(result.trade),
        "disclosures": disclosures,
    }


def _metrics_view(metrics: dict[str, Any]) -> dict[str, Any]:
    return {k: (round(float(v), 6) if v is not None else None) for k, v in metrics.items()}


def _period_view(p) -> dict[str, Any]:
    return {
        "period_index": p.period_index,
        "signal_date": p.rebalance_date.strftime("%Y-%m-%d"),
        "execution_date": p.execution_date.strftime("%Y-%m-%d"),
        "value_pre": round(float(p.value_pre), 2),
        "value_post": round(float(p.value_post), 2),
        "cost": round(float(p.cost), 2),
        "turnover": round(float(p.turnover), 8),
        "design_n_obs": p.design_n_obs,
        "period_net_return": round(float(p.period_net_return), 8) if p.period_net_return is not None else None,
        "period_gross_return": round(float(p.period_gross_return), 8) if p.period_gross_return is not None else None,
        "solver": p.solver or None,
        "weights_pre": {k: round(float(v), 10) for k, v in p.weights_pre.items()},
        "weights_post": {k: round(float(v), 10) for k, v in p.weights_post.items()},
    }


def _daily_view(net: pd.Series, gross: pd.Series) -> dict[str, Any]:
    idx = net.index
    return {
        "dates": [d.strftime("%Y-%m-%d") for d in idx],
        "net": [round(float(v), 2) for v in net.tolist()],
        "gross": [round(float(v), 2) for v in gross.tolist()],
    }


def backtest_view(result: BacktestResult, disclosures: list[dict[str, str]]) -> dict[str, Any]:
    cfg = result.config
    return {
        "strategy": result.strategy,
        "universe": list(cfg.prices.columns),
        "config": {
            "initial_capital": round(float(cfg.initial_capital), 2),
            "cost_bps": (
                [round(float(c), 6) for c in cfg.cost_bps]
                if not np.isscalar(cfg.cost_bps)
                else float(cfg.cost_bps)
            ),
            "gamma": float(cfg.gamma),
            "tau": float(cfg.tau),
            "design_window_days": int(cfg.design_window_days),
            "risk_free_rate": float(cfg.risk_free_rate),
            "shrink": bool(cfg.shrink),
            "max_position": cfg.max_position,
            "turnover_max": cfg.turnover_max,
            "start_date": None,
            "end_date": cfg.end,
        },
        "signals": [d.strftime("%Y-%m-%d") for d in result.rebalance_dates],
        "executions": [d.strftime("%Y-%m-%d") for d in result.execution_dates],
        "periods": [_period_view(p) for p in result.periods],
        "daily": _daily_view(result.net_value, result.gross_value),
        "metrics_net": _metrics_view(result.metrics_net),
        "metrics_gross": _metrics_view(result.metrics_gross),
        "total_turnover": round(float(result.total_turnover), 6),
        "cumulative_costs": round(float(result.cumulative_costs), 2),
        "cumulative_costs_pct": round(float(result.cumulative_costs_pct), 6),
        "establishment_cost": round(float(result.establishment_cost), 2),
        "n_periods": len(result.periods),
        "disclosures": disclosures,
    }


def comparison_view(
    results: dict[str, BacktestResult],
    sensitivity: dict | None,
    disclosures: list[dict[str, str]],
) -> dict[str, Any]:
    strategies: dict[str, Any] = {}
    for name, r in results.items():
        strategies[name] = {
            "metrics_net": _metrics_view(r.metrics_net),
            "metrics_gross": _metrics_view(r.metrics_gross),
            "total_turnover": round(float(r.total_turnover), 6),
            "cumulative_costs": round(float(r.cumulative_costs), 2),
            "cumulative_costs_pct": round(float(r.cumulative_costs_pct), 6),
            "establishment_cost": round(float(r.establishment_cost), 2),
            "n_periods": len(r.periods),
            "daily": _daily_view(r.net_value, r.gross_value),
        }
    return {
        "strategies": strategies,
        "signals": [d.strftime("%Y-%m-%d") for d in next(iter(results.values())).rebalance_dates],
        "executions": [d.strftime("%Y-%m-%d") for d in next(iter(results.values())).execution_dates],
        "sensitivity": sensitivity,
        "disclosures": disclosures,
    }
