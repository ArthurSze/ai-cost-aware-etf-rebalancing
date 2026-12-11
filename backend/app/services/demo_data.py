"""Synthetic demonstration dataset generator.

IMPORTANT: This module generates SYNTHETIC price series for UI testing only.
The data is clearly labelled ILLUSTRATIVE SAMPLE DATA and must never be
presented as real market data. It is not connected to any financial engine.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from backend.app.core.config import DEFAULT_COST_BPS, SAMPLE_DIR, SAMPLE_TICKERS

_DAILY_ANNUALIZATION = 252
_GENERATION_SEED = 4000


def _ticker_params(ticker: str) -> dict:
    """Distinct, plausible drift/volatility profiles so the chart looks varied."""
    profiles = {
        "SPY": {"annual_drift": 0.07, "annual_vol": 0.16},
        "QQQ": {"annual_drift": 0.11, "annual_vol": 0.24},
        "IWM": {"annual_drift": 0.05, "annual_vol": 0.22},
        "EFA": {"annual_drift": 0.06, "annual_vol": 0.18},
        "GLD": {"annual_drift": 0.04, "annual_vol": 0.15},
        "AGG": {"annual_drift": 0.03, "annual_vol": 0.06},
    }
    return profiles.get(ticker, {"annual_drift": 0.05, "annual_vol": 0.18})


def generate_sample_prices(
    start: str = "2023-01-02",
    end: str = "2025-11-28",
    tickers: list[str] | None = None,
) -> pd.DataFrame:
    """Generate a synthetic daily adjusted-close matrix (Date + one column per ticker)."""
    tickers = tickers or SAMPLE_TICKERS
    rng = np.random.default_rng(_GENERATION_SEED)
    dates = pd.bdate_range(start=start, end=end)
    n = len(dates)

    # Shared market factor + idiosyncratic noise -> realistic cross-correlation.
    market = rng.normal(0, 1, n)
    columns: dict[str, np.ndarray] = {}
    for i, tk in enumerate(tickers):
        p = _ticker_params(tk)
        mu = p["annual_drift"] / _DAILY_ANNUALIZATION
        sigma = p["annual_vol"] / np.sqrt(_DAILY_ANNUALIZATION)
        noise = rng.normal(0, 1, n)
        ret = mu + sigma * (0.6 * market + 0.8 * noise)  # type: ignore[operator]
        ret = np.clip(ret, -0.15, 0.15)
        price = 100.0 * np.cumprod(1 + ret)
        columns[tk] = price

    df = pd.DataFrame(columns)
    df.insert(0, "Date", dates.strftime("%Y-%m-%d"))
    return df


def ensure_sample_data() -> list[str]:
    """Generate sample CSVs into data/sample if missing. Returns created file names."""
    SAMPLE_DIR.mkdir(parents=True, exist_ok=True)
    created: list[str] = []
    for tk in SAMPLE_TICKERS:
        path = SAMPLE_DIR / f"{tk}.csv"
        if not path.exists():
            full = generate_sample_prices()
            full[["Date", tk]].to_csv(path, index=False)
            created.append(path.name)
    _write_sample_readme()
    return created


def _write_sample_readme() -> None:
    readme = SAMPLE_DIR / "README.md"
    content = (
        "# Sample Data (SYNTHETIC — UI testing only)\n\n"
        "These CSV files contain **synthetic, randomly generated price series**.\n"
        "They are NOT real market data and must never be presented as investment\n"
        "performance. Tickers are used only as convenient labels.\n\n"
        "- Tickers: " + ", ".join(SAMPLE_TICKERS) + "\n"
        "- Period: 2023-01-02 to 2025-11-28 (business days)\n"
        "- Generation: geometric random walk with per-asset drift/volatility and\n"
        "  a shared market factor (seed 4000), starting price 100 per ETF.\n"
        "- Purpose: exercise the UI, charts, upload flow and validation logic.\n"
        f"- Illustrative cost assumption used by dashboard demo: {DEFAULT_COST_BPS} bps\n"
    )
    readme.write_text(content, encoding="utf-8")
