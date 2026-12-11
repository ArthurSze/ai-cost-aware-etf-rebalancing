"""Portfolio configuration validation endpoint."""
from __future__ import annotations

from fastapi import APIRouter

from backend.app.core.responses import ok
from backend.app.models.schemas import PortfolioConfig
from backend.app.services.validation import validate_portfolio

router = APIRouter(tags=["portfolio"])


@router.post("/api/portfolio/validate")
def portfolio_validate(config: PortfolioConfig) -> dict:
    result = validate_portfolio(config)
    return ok(
        {
            "valid": result.valid,
            "errors": result.errors,
            "warnings": result.warnings,
            "normalized": result.normalized,
        },
        message="Portfolio configuration is valid." if result.valid else "Portfolio configuration has errors.",
    )
