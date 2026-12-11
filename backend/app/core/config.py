"""Application configuration.

All paths are derived from the project root so the application runs correctly
regardless of the current working directory.
"""
from __future__ import annotations

from pathlib import Path

# Project root: backend/app/core/config.py -> parents[3] == project root
PROJECT_ROOT = Path(__file__).resolve().parents[3]
BACKEND_DIR = PROJECT_ROOT / "backend"
FRONTEND_DIR = PROJECT_ROOT / "frontend"
DATA_DIR = PROJECT_ROOT / "data"
SAMPLE_DIR = DATA_DIR / "sample"
MARKET_DIR = DATA_DIR / "market"  # real historical market data (see provenance.json)
UPLOAD_DIR = DATA_DIR / "uploads"
REPORTS_DIR = PROJECT_ROOT / "reports"
DOCS_DIR = PROJECT_ROOT / "docs"
TEMPLATES_DIR = Path(__file__).resolve().parent / "templates"

APP_NAME = "Cost-Aware ETF Portfolio Rebalancing System"
APP_SHORT_NAME = "ETF Rebalance"
APP_VERSION = "0.3.0"
STAGE = "C3"  # API & frontend integration of the C1 optimizer and C2 backtester
ENGINE_STATUS = {
    "optimize": "ready",
    "backtest": "ready",
    "compare": "ready",
    "explain": "not_implemented",
    "report": "demo",
}

APP_HOST = "127.0.0.1"
APP_PORT = 8000

MAX_UPLOAD_MB = 10
ALLOWED_UPLOAD_EXTENSIONS = {".csv"}
SAMPLE_TICKERS = ["SPY", "QQQ", "IWM", "EFA", "GLD", "AGG"]
SAMPLE_DATA_LABEL = "ILLUSTRATIVE SAMPLE DATA — NOT ACTUAL INVESTMENT PERFORMANCE"

# Real historical market data universe (data/market/*.csv, see provenance.json).
MARKET_TICKERS = ["SPY", "QQQ", "IWM", "EFA", "GLD", "AGG"]

# Illustrative defaults used ONLY for the labelled sample data set.
DEFAULT_INITIAL_CAPITAL = 100_000.0
DEFAULT_COST_BPS = 10.0  # 10 basis points, illustrative
DEFAULT_RISK_FREE_RATE = 0.0

# Defaults for the REAL engine endpoints (C3); same conventions as the C2 analysis.
ENGINE_DEFAULT_INITIAL_CAPITAL = 1_000_000.0
ENGINE_DEFAULT_GAMMA = 2.0
ENGINE_DEFAULT_TAU = 1.0
ENGINE_DEFAULT_COST_BPS = 10.0
ENGINE_DEFAULT_DESIGN_WINDOW_DAYS = 756  # 3 * 252

# Research disclosures returned with every real computation (requirement: the
# website must clearly disclose these conventions; they are not hidden).
RESEARCH_DISCLOSURES = [
    {
        "key": "execution_convention",
        "title": "Signal / execution timing",
        "text": (
            "Signal = last trading day of each calendar quarter. The target "
            "portfolio is chosen after that close using only data through the "
            "signal date (no look-ahead). Execution happens on the next "
            "available trading day at that day's closing price; transaction "
            "costs are deducted at execution and post-cost holdings are marked "
            "at the execution price. Holding-period returns start only after "
            "execution. The same convention applies to all strategies."
        ),
    },
    {
        "key": "cost_assumption",
        "title": "Transaction-cost assumption",
        "text": (
            "Realized cost = V · sum_i c_i · |Δw_i|, where c_i is the per-asset "
            "cost rate (basis points / 10000) applied to the traded notional at "
            "the execution price. The optimizer penalty τ scales only the "
            "decision term in the objective, never the realized cost."
        ),
    },
    {
        "key": "price_basis",
        "title": "Price basis",
        "text": (
            "Daily adjusted closes (yfinance auto_adjust=True; real data "
            "2015-01-02 .. 2025-12-30). Adjusted closes are NOT total returns: "
            "dividend distributions are excluded."
        ),
    },
    {
        "key": "risk_free_rate",
        "title": "Risk-free rate",
        "text": (
            "rf = 0 in the historical Sharpe ratio: sqrt(252) · mean(daily "
            "excess return) / std(daily excess return, ddof=1), daily excess = "
            "daily simple return − rf/252."
        ),
    },
    {
        "key": "limitations",
        "title": "Methodological limitations",
        "text": (
            "Expected returns are sample means over the design window (no "
            "factor model, no mean shrinkage). Sample mean-variance can produce "
            "corner solutions (e.g., all-in QQQ). This is an offline historical "
            "research experiment — not investment advice and not live trading."
        ),
    },
]
