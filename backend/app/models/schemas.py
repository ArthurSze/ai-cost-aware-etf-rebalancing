"""Pydantic request/response schemas."""
from __future__ import annotations

from datetime import date
from typing import List, Literal, Optional, Union

from pydantic import BaseModel, Field, field_validator

REBALANCE_FREQUENCIES = {"weekly", "monthly", "quarterly", "semi_annual", "annual"}
ENGINE_STRATEGIES = {"cost_aware", "cost_free", "equal_weight", "buy_hold"}


class PortfolioConfig(BaseModel):
    """User portfolio configuration submitted for validation.

    All fields mirror the Portfolio Configuration page.
    """

    tickers: List[str] = Field(..., description="ETF ticker symbols, e.g. ['SPY', 'QQQ']")
    weights: Optional[List[float]] = Field(
        None, description="Initial allocation weights (fractions summing to 1). Optional."
    )
    initial_capital: float = Field(gt=0, description="Initial investment amount in portfolio currency")
    available_cash: float = Field(ge=0, description="Cash available outside invested weights")
    start_date: Optional[date] = Field(None, description="Historical evaluation start date")
    end_date: Optional[date] = Field(None, description="Historical evaluation end date")
    rebalance_frequency: str = Field(default="quarterly", description="Rebalancing cadence")

    @field_validator("tickers")
    @classmethod
    def normalize_tickers(cls, v: List[str]) -> List[str]:
        cleaned: List[str] = []
        for t in v:
            token = str(t).strip().upper()
            if token:
                cleaned.append(token)
        return cleaned

    @field_validator("rebalance_frequency")
    @classmethod
    def check_frequency(cls, v: str) -> str:
        if v not in REBALANCE_FREQUENCIES:
            raise ValueError(f"rebalance_frequency must be one of {sorted(REBALANCE_FREQUENCIES)}")
        return v


class ValidationResult(BaseModel):
    valid: bool
    errors: List[str] = []
    warnings: List[str] = []
    normalized: Optional[dict] = None


class ExplainRequest(BaseModel):
    """Payload for the AI explainer module (engine pending)."""

    topic: Literal["allocations", "risk", "costs", "strategy", "overview"] = "overview"
    context: dict = Field(default_factory=dict, description="Optional evidence context from engine outputs")


class ReportRequest(BaseModel):
    """Report generation request."""

    sections: List[str] = Field(default_factory=lambda: ["overview", "allocations", "trades", "metrics"])
    format: Literal["html", "csv"] = "html"


# --------------------------------------------------------------------------- #
# C3 engine request schemas (real C1/C2 computations)
# --------------------------------------------------------------------------- #
def _normalize_tickers(v: List[str]) -> List[str]:
    cleaned: List[str] = []
    for t in v:
        token = str(t).strip().upper()
        if token:
            cleaned.append(token)
    return cleaned


class _EngineBase(BaseModel):
    tickers: List[str] = Field(..., min_length=2, description="ETF tickers to use (must exist in data/market)")
    start_date: Optional[date] = Field(None, description="Optional price-history start (inclusive)")
    end_date: Optional[date] = Field(None, description="Optional as-of/evaluation end (inclusive)")

    @field_validator("tickers")
    @classmethod
    def normalize_tickers(cls, v: List[str]) -> List[str]:
        return _normalize_tickers(v)


class OptimizeRequest(_EngineBase):
    """Single-period cost-aware optimization using the C1 engine on real data."""

    gamma: float = Field(2.0, gt=0, description="Risk aversion")
    tau: float = Field(1.0, ge=0, description="Cost penalty scaling in the objective (decision only)")
    cost_bps: Union[float, List[float]] = Field(10.0, description="Uniform or per-asset cost rate (bps)")
    w_old: Optional[List[float]] = Field(None, description="Current weights (sum to 1); defaults to equal-weight")
    max_position: Optional[float] = Field(None, gt=0, le=1)
    turnover_max: Optional[float] = Field(None, ge=0, le=1)
    cash_mode: Literal["separate", "include"] = "separate"
    shrink: bool = Field(True, description="Ledoit-Wolf shrinkage of the covariance")
    lookback_days: Optional[int] = Field(None, ge=60, description="Estimation window in trading days (default: all)")
    portfolio_value: float = Field(1_000_000.0, gt=0, description="Portfolio value used to scale trade notionals")

    @field_validator("w_old")
    @classmethod
    def check_w_old(cls, v: Optional[List[float]]) -> Optional[List[float]]:
        if v is None:
            return None
        if not v:
            raise ValueError("w_old must not be empty")
        if any(x < 0 for x in v):
            raise ValueError("w_old must be non-negative (long-only)")
        total = sum(v)
        if abs(total - 1.0) > 1e-6:
            raise ValueError(f"w_old must sum to 1.0 (got {total:.6f})")
        return v


class BacktestRequest(_EngineBase):
    """Walk-forward backtest of one strategy using the C2 engine on real data."""

    strategy: Literal["cost_aware", "cost_free", "equal_weight", "buy_hold"] = "cost_aware"
    initial_capital: float = Field(1_000_000.0, gt=0)
    cost_bps: Union[float, List[float]] = Field(10.0)
    gamma: float = Field(2.0, gt=0)
    tau: float = Field(1.0, ge=0)
    design_window_days: int = Field(756, ge=60, description="Design window in trading days (3*252 default)")
    risk_free_rate: float = Field(0.0, ge=0)
    shrink: bool = Field(True)
    max_position: Optional[float] = Field(None, gt=0, le=1)
    turnover_max: Optional[float] = Field(None, ge=0, le=1)


class CompareRequest(BacktestRequest):
    """Four-strategy comparison on identical dates/universe/capital/price basis."""

    include_sensitivity: bool = Field(True, description="Also run cost and gamma sensitivity sweeps")
