"""FastAPI application entry point.

Run with:
    python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000

The frontend (static SPA) is served from the same origin, so no CORS setup
is required. API routes are registered before the static mount.
"""
from __future__ import annotations

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from backend.app.api import backtest, compare, data, explain, health, meta, optimize, portfolio, report
from backend.app.core.config import APP_NAME, APP_VERSION, FRONTEND_DIR, STAGE
from backend.app.core.errors import register_exception_handlers

app = FastAPI(
    title=APP_NAME,
    version=APP_VERSION,
    description="AI-based, cost-aware ETF portfolio rebalancing system (IEDA4000H).",
)

register_exception_handlers(app)

# API routers (registered before the static mount).
app.include_router(health.router)
app.include_router(meta.router)
app.include_router(portfolio.router)
app.include_router(data.router)
app.include_router(optimize.router)
app.include_router(backtest.router)
app.include_router(compare.router)
app.include_router(explain.router)
app.include_router(report.router)

# Static frontend (serves index.html at "/").
FRONTEND_DIR.mkdir(parents=True, exist_ok=True)
app.mount("/", StaticFiles(directory=str(FRONTEND_DIR), html=True), name="frontend")

__all__ = ["app"]
