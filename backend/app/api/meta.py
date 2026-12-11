"""Metadata endpoint: application, stage, engine status, assumptions and
research disclosures."""
from __future__ import annotations

from fastapi import APIRouter

from backend.app.core.config import (
    APP_NAME,
    APP_SHORT_NAME,
    APP_VERSION,
    DEFAULT_COST_BPS,
    DEFAULT_RISK_FREE_RATE,
    ENGINE_STATUS,
    MARKET_TICKERS,
    RESEARCH_DISCLOSURES,
    SAMPLE_DATA_LABEL,
    SAMPLE_TICKERS,
    STAGE,
)
from backend.app.core.responses import ok
from backend.app.services.api_views import disclosures_payload

router = APIRouter(tags=["system"])


@router.get("/api/meta")
def meta() -> dict:
    return ok(
        {
            "app": {
                "name": APP_NAME,
                "short_name": APP_SHORT_NAME,
                "version": APP_VERSION,
                "stage": STAGE,
                "description": (
                    "AI-based, cost-aware ETF portfolio rebalancing system "
                    "(IEDA4000H final-year project)."
                ),
            },
            "engine_status": ENGINE_STATUS,
            "data": {
                "sample_label": SAMPLE_DATA_LABEL,
                "sample_tickers": SAMPLE_TICKERS,
                "sample_is_synthetic": True,
                "market_tickers": MARKET_TICKERS,
                "market_is_real": True,
                "market_source": "data/market/*.csv (yfinance adjusted closes, see provenance.json)",
            },
            "assumptions": {
                "default_cost_bps": DEFAULT_COST_BPS,
                "default_risk_free_rate": DEFAULT_RISK_FREE_RATE,
                "note": (
                    "Sample-data defaults for the labelled dashboard. Real "
                    "engine endpoints take their settings per request."
                ),
            },
            "disclosures": disclosures_payload(),
            "documentation": {
                "financial_decisions": "/docs/financial_decisions.md",
                "api_spec": "/docs/api_spec.md",
            },
        },
        message="Application metadata.",
    )
