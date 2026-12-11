"""Data service: CSV parsing, validation, persistence and sample data summary.

Financial decision notes (see docs/financial_decisions.md):
- Missing prices are NOT unconditionally forward-filled. Parsing reports
  missing counts; the evaluation layer will decide whether to drop or,
  with explicit user opt-in, apply limited forward fill.
"""
from __future__ import annotations

import io
import re
import uuid
from datetime import date
from typing import Any, Optional

import numpy as np
import pandas as pd

from backend.app.core.config import (
    DEFAULT_COST_BPS,
    DEFAULT_INITIAL_CAPITAL,
    DEFAULT_RISK_FREE_RATE,
    SAMPLE_DIR,
    SAMPLE_TICKERS,
    UPLOAD_DIR,
)
from backend.app.core.errors import APIError
from backend.app.services import demo_data

_DAILY = 252
_DATE_CANDIDATES = ("date", "Date", "DATE", "timestamp", "time")
_TICKER_PATTERN = re.compile(r"^[A-Z0-9.\-]{1,10}$")


# --------------------------------------------------------------------------- #
# Upload parsing & validation
# --------------------------------------------------------------------------- #
def _detect_date_column(columns: list[str]) -> Optional[str]:
    for c in _DATE_CANDIDATES:
        if c in columns:
            return c
    return None


def parse_price_csv(content: bytes, filename: str) -> dict[str, Any]:
    """Parse and validate an uploaded wide-format CSV.

    Expected layout: first column is a date (named 'Date' or similar),
    remaining columns are adjusted-close prices, one column per ticker.
    """
    if len(content) > 10 * 1024 * 1024:  # 10 MB guard
        raise APIError("Uploaded file exceeds the 10 MB size limit.", code="FILE_TOO_LARGE", status_code=413)

    try:
        df = pd.read_csv(io.BytesIO(content))
    except Exception as exc:  # noqa: BLE001
        raise APIError(f"Could not parse CSV file '{filename}': {exc}", code="CSV_PARSE_ERROR")

    if df.empty:
        raise APIError("The uploaded CSV is empty.", code="EMPTY_FILE")

    columns = [str(c) for c in df.columns]
    date_col = _detect_date_column(columns)
    if date_col is None:
        raise APIError(
            "Missing date column. Expected a first column named 'Date' (or similar) followed "
            "by one price column per ticker.",
            code="MISSING_DATE_COLUMN",
        )

    price_columns = [c for c in columns if c != date_col]
    if len(price_columns) < 1:
        raise APIError("No price columns found after the date column.", code="NO_PRICE_COLUMNS")

    # Normalise dates.
    try:
        parsed_dates = pd.to_datetime(df[date_col], format="mixed", errors="coerce")
    except Exception as exc:  # noqa: BLE001
        raise APIError(f"Date column could not be parsed: {exc}", code="DATE_PARSE_ERROR")

    invalid_dates = parsed_dates.isna().sum()
    if invalid_dates > 0:
        raise APIError(
            f"{int(invalid_dates)} row(s) have unparseable dates in column '{date_col}'.",
            code="INVALID_DATES",
        )

    # Numeric coercion for price columns.
    missing: dict[str, int] = {}
    bad_tickers: list[str] = []
    for col in price_columns:
        token = str(col).strip().upper()
        if not _TICKER_PATTERN.match(token):
            bad_tickers.append(str(col))
        numeric = pd.to_numeric(df[col], errors="coerce")
        missing[token] = int(numeric.isna().sum())

    if bad_tickers:
        raise APIError(
            f"Invalid ticker column name(s): {', '.join(bad_tickers)}. "
            "Use uppercase tickers, e.g. SPY.",
            code="INVALID_TICKER_COLUMNS",
        )

    if all(m > 0 for m in missing.values()) and len(price_columns) > 1:
        raise APIError(
            "No usable numeric prices found in any ticker column.",
            code="NO_NUMERIC_PRICES",
        )

    data_id = str(uuid.uuid4())
    saved_path = UPLOAD_DIR / f"{data_id}.csv"
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    saved_path.write_bytes(content)

    return {
        "data_id": data_id,
        "source": "user-upload",
        "filename": filename,
        "rows": int(len(df)),
        "tickers": [str(c).strip().upper() for c in price_columns],
        "date_column": date_col,
        "start_date": parsed_dates.min().strftime("%Y-%m-%d"),
        "end_date": parsed_dates.max().strftime("%Y-%m-%d"),
        "missing_values": missing,
        "missing_value_count": int(sum(missing.values())),
        "saved_path": str(saved_path),
    }


# --------------------------------------------------------------------------- #
# Sample data summary (clearly labelled illustrative)
# --------------------------------------------------------------------------- #
def _load_sample_matrix() -> pd.DataFrame:
    """Load aligned sample prices with Date as index and one column per ticker."""
    demo_data.ensure_sample_data()
    frames: list[pd.Series] = []
    for tk in SAMPLE_TICKERS:
        path = SAMPLE_DIR / f"{tk}.csv"
        if not path.exists():
            continue
        df = pd.read_csv(path)
        df["Date"] = pd.to_datetime(df["Date"])
        frames.append(df.set_index("Date")[tk])
    if not frames:
        raise APIError("Sample data could not be loaded.", code="SAMPLE_MISSING")
    matrix = pd.concat(frames, axis=1).sort_index()
    # Align on common dates; do NOT forward fill unconditionally (see docs).
    matrix = matrix.dropna(how="any")
    return matrix


def get_sample_summary(initial_capital: float = DEFAULT_INITIAL_CAPITAL) -> dict[str, Any]:
    """Compute a clearly-labelled illustrative dashboard summary from sample data.

    These numbers are computed from the SYNTHETIC sample prices for UI
    demonstration only. They are real arithmetic on synthetic data, never
    presented as actual investment performance.
    """
    matrix = _load_sample_matrix()
    returns = matrix.pct_change().iloc[1:].dropna(how="any")
    n = len(returns)
    if n == 0:
        raise APIError("Sample data has no usable returns.", code="SAMPLE_EMPTY")

    # Equal-weight (daily rebalanced) portfolio on sample prices.
    ew_ret = returns.mean(axis=1)
    cumulative = (1 + ew_ret).cumprod()
    total_value = initial_capital * float(cumulative.iloc[-1])

    annual_return = float(cumulative.iloc[-1] ** (_DAILY / n) - 1) if n > 0 else 0.0
    annual_vol = float(ew_ret.std(ddof=1) * np.sqrt(_DAILY)) if n > 1 else 0.0
    sharpe = (annual_return - DEFAULT_RISK_FREE_RATE) / annual_vol if annual_vol > 0 else None

    running_max = cumulative.cummax()
    drawdown = cumulative / running_max - 1
    max_drawdown = float(drawdown.min())

    # Drift: current value weights (from equal start, no rebalancing) vs target equal weight.
    current_prices = matrix.loc[returns.index].iloc[-1]
    current_weights = (current_prices / current_prices.sum()).round(6)
    target_weights = pd.Series(1.0 / len(matrix.columns), index=matrix.columns)
    drift = (current_weights - target_weights).round(6)
    turnover = float(0.5 * drift.abs().sum())

    # Indicative illustrative rebalancing cost (cost rate only, independent of tau).
    cost_rate = DEFAULT_COST_BPS / 10_000.0
    indicative_cost = float(total_value * cost_rate * drift.abs().sum())

    dates = [d.strftime("%Y-%m-%d") for d in returns.index]
    chart = {
        "dates": dates,
        "prices": {tk: [round(float(v), 4) for v in matrix.loc[returns.index, tk].tolist()] for tk in matrix.columns},
        "equal_weight_cumulative": [round(float(v), 6) for v in cumulative.tolist()],
        "drawdown": [round(float(v), 6) for v in drawdown.tolist()],
    }

    return {
        "data_id": "sample",
        "source": "synthetic-demo",
        "is_sample": True,
        "label": "ILLUSTRATIVE SAMPLE DATA — NOT ACTUAL INVESTMENT PERFORMANCE",
        "tickers": list(matrix.columns),
        "start_date": str(matrix.index[0].date()),
        "end_date": str(matrix.index[-1].date()),
        "rows": n,
        "initial_capital": initial_capital,
        "total_value": round(total_value, 2),
        "metrics": {
            "annualized_return": round(annual_return, 6),
            "annualized_volatility": round(annual_vol, 6),
            "sharpe_ratio": round(sharpe, 4) if sharpe is not None else None,
            "max_drawdown": round(max_drawdown, 6),
        },
        "allocations": {
            "current": {tk: round(float(current_weights[tk]), 6) for tk in matrix.columns},
            "target": {tk: round(float(target_weights[tk]), 6) for tk in matrix.columns},
            "drift": {tk: round(float(drift[tk]), 6) for tk in matrix.columns},
            "turnover_to_target": turnover,
            "indicative_cost_rate_bps": DEFAULT_COST_BPS,
            "indicative_cost": round(indicative_cost, 2),
        },
        "chart": chart,
    }
