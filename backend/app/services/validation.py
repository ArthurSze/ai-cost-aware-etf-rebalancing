"""Portfolio configuration validation.

Independent of any financial engine: checks inputs against the documented
rules (long-only weights, fully invested, sensible cash/capital, dates,
frequency). The optimisation engine in a later stage will consume the
normalised config produced here.
"""
from __future__ import annotations

from datetime import date
from typing import Any

from backend.app.core.config import DEFAULT_INITIAL_CAPITAL
from backend.app.models.schemas import PortfolioConfig, REBALANCE_FREQUENCIES, ValidationResult

WEIGHT_TOLERANCE = 0.02  # allow small rounding differences on the client side
RECOMMENDED_MIN_TICKERS = 5
RECOMMENDED_MAX_TICKERS = 10
HARD_MAX_TICKERS = 20
MIN_PERIOD_DAYS = 30


def validate_portfolio(config: PortfolioConfig) -> ValidationResult:
    errors: list[str] = []
    warnings: list[str] = []

    tickers = config.tickers
    if not tickers:
        errors.append("At least one ETF ticker is required.")
    if len(tickers) > HARD_MAX_TICKERS:
        errors.append(f"No more than {HARD_MAX_TICKERS} tickers are supported.")
    elif len(tickers) < RECOMMENDED_MIN_TICKERS:
        warnings.append(
            f"The project brief recommends {RECOMMENDED_MIN_TICKERS}-{RECOMMENDED_MAX_TICKERS} "
            "diversified ETFs; you currently have fewer."
        )
    if len(set(tickers)) != len(tickers):
        errors.append("Ticker list contains duplicates.")

    weights = config.weights
    if weights is not None:
        if len(weights) != len(tickers):
            errors.append("weights must have the same length as tickers.")
        else:
            if any(w < 0 for w in weights):
                errors.append("All weights must be non-negative (long-only portfolio).")
            total = sum(weights)
            if abs(total - 1.0) > WEIGHT_TOLERANCE:
                errors.append(
                    f"Initial weights sum to {total:.4f}, but must sum to 1.0 "
                    f"(fully invested) within a tolerance of {WEIGHT_TOLERANCE}."
                )
    else:
        warnings.append("No initial weights provided — equal weights will be assumed.")

    if config.initial_capital <= 0:
        errors.append("Initial investment must be a positive amount.")
    if config.available_cash < 0:
        errors.append("Available cash cannot be negative.")
    if config.available_cash > config.initial_capital:
        warnings.append("Available cash exceeds initial capital — confirm this is intended.")

    if config.start_date and config.end_date:
        if config.start_date >= config.end_date:
            errors.append("Evaluation start date must be earlier than the end date.")
        else:
            period_days = (config.end_date - config.start_date).days
            if period_days < MIN_PERIOD_DAYS:
                warnings.append(
                    f"Evaluation period is only {period_days} days; "
                    f"at least {MIN_PERIOD_DAYS} days is recommended for meaningful estimates."
                )
    elif config.start_date or config.end_date:
        errors.append("Provide both start and end dates for the evaluation period.")

    if config.rebalance_frequency not in REBALANCE_FREQUENCIES:
        errors.append(f"rebalance_frequency must be one of {sorted(REBALANCE_FREQUENCIES)}.")

    normalized = {
        "tickers": tickers,
        "weights": weights,
        "initial_capital": config.initial_capital,
        "available_cash": config.available_cash,
        "start_date": config.start_date.isoformat() if config.start_date else None,
        "end_date": config.end_date.isoformat() if config.end_date else None,
        "rebalance_frequency": config.rebalance_frequency,
    }

    return ValidationResult(valid=len(errors) == 0, errors=errors, warnings=warnings, normalized=normalized)
