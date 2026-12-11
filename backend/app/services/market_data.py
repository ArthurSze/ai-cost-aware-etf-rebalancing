"""Market data loading and validation for the financial engine (C1).

Sources:
  - data/market/{TICKER}.csv  real historical daily adjusted closes
      (see scripts/fetch_market_data.py and data/market/provenance.json)

Design rules (docs/financial_decisions.md #3):
  - Missing prices are never silently forward-filled.
  - Multi-ETF alignment uses common trading dates (inner join) by default.
  - A limited forward fill is only available as an explicit opt-in
    (ffill_max_gap>0); filled cells are flagged in the returned report.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

from backend.app.core.config import MARKET_DIR


class MarketDataError(ValueError):
    """Raised when market data is missing or fails validation."""


@dataclass
class AlignmentReport:
    source_dir: Path
    tickers: list[str]
    requested_start: str | None
    requested_end: str | None
    rows_per_ticker: dict[str, int] = field(default_factory=dict)
    missing_per_ticker: dict[str, int] = field(default_factory=dict)
    common_rows: int = 0
    total_rows: int = 0
    filled_cells: dict[str, int] = field(default_factory=dict)
    fill_method: str | None = None
    notes: list[str] = field(default_factory=list)


def validate_prices(prices: pd.DataFrame, min_assets: int = 2, min_obs: int = 60) -> None:
    """Validate a price matrix (rows = dates, cols = assets).

    Raises MarketDataError with a descriptive message on any violation.
    """
    if not isinstance(prices, pd.DataFrame):
        raise MarketDataError("prices must be a pandas DataFrame (dates x assets)")
    if prices.shape[1] < min_assets:
        raise MarketDataError(f"need at least {min_assets} assets, got {prices.shape[1]}")
    if prices.shape[0] < min_obs:
        raise MarketDataError(f"need at least {min_obs} observations, got {prices.shape[0]}")
    if not isinstance(prices.index, pd.DatetimeIndex):
        raise MarketDataError("prices index must be a DatetimeIndex")
    if prices.index.has_duplicates:
        raise MarketDataError("prices index contains duplicate dates")
    if not prices.index.is_monotonic_increasing:
        raise MarketDataError("prices index must be sorted ascending")
    if prices.isna().any().any():
        cols = [c for c in prices.columns if prices[c].isna().any()]
        raise MarketDataError(f"prices contain NaN in columns: {cols}")
    if not np.isfinite(prices.to_numpy(dtype=float)).all():
        raise MarketDataError("prices contain non-finite values (inf/nan)")
    if (prices.to_numpy(dtype=float) <= 0).any():
        raise MarketDataError("prices must be strictly positive")


def _read_ticker_csv(path: Path) -> pd.Series:
    df = pd.read_csv(path)
    if "Date" not in df.columns or "Close" not in df.columns:
        raise MarketDataError(f"{path.name}: expected columns 'Date' and 'Close'")
    s = pd.Series(
        df["Close"].to_numpy(dtype=float),
        index=pd.to_datetime(df["Date"], format="mixed"),
        name=path.stem,
    )
    s = s[~s.index.duplicated(keep="last")].sort_index()
    return s


def load_market_prices(
    tickers: list[str] | None = None,
    start: str | None = None,
    end: str | None = None,
    ffill_max_gap: int = 0,
    source_dir: Path = MARKET_DIR,
) -> tuple[pd.DataFrame, AlignmentReport]:
    """Load and align real historical adjusted closes from data/market/.

    Returns (prices_matrix, alignment_report). Missing dates are NOT filled
    unless ffill_max_gap > 0 (opt-in), in which case only gaps of at most
    ffill_max_gap business days are forward-filled and every filled cell is
    flagged in the report.
    """
    if tickers is None:
        tickers = sorted(p.name[:-4] for p in source_dir.glob("*.csv") if p.name != "provenance.json")
    if not tickers:
        raise MarketDataError(f"no ticker CSVs found in {source_dir}")

    series = {}
    for tk in tickers:
        path = source_dir / f"{tk}.csv"
        if not path.exists():
            raise MarketDataError(f"missing file for ticker {tk}: {path.name}")
        series[tk] = _read_ticker_csv(path)

    matrix = pd.concat(series, axis=1).sort_index()
    if start is not None:
        matrix = matrix.loc[matrix.index >= pd.Timestamp(start)]
    if end is not None:
        matrix = matrix.loc[matrix.index <= pd.Timestamp(end)]

    missing_per_ticker = {tk: int(matrix[tk].isna().sum()) for tk in tickers}

    filled: dict[str, int] = {}
    notes: list[str] = []
    if ffill_max_gap > 0:
        # limited opt-in forward fill: only fill gaps up to ffill_max_gap days
        for tk in tickers:
            col = matrix[tk]
            n_filled = 0
            # locate runs of NaNs
            isna = col.isna().to_numpy()
            i = 0
            while i < len(isna):
                if isna[i]:
                    j = i
                    while j < len(isna) and isna[j]:
                        j += 1
                    gap = j - i
                    if gap <= ffill_max_gap:
                        col.iloc[i:j] = col.iloc[i - 1]
                        n_filled += gap
                    else:
                        notes.append(
                            f"{tk}: un-fillable gap of {gap} days at "
                            f"{matrix.index[i].date()}..{matrix.index[j - 1].date()} left as NaN"
                        )
                    i = j
                else:
                    i += 1
            filled[tk] = n_filled
        matrix = matrix[~matrix.index.duplicated()]
        notes.append(f"opt-in forward fill applied (max gap {ffill_max_gap} business days); "
                     "filled cells are counted per ticker and must be flagged in reports")
    else:
        notes.append("no forward fill applied; alignment uses raw observations")

    # inner join on common dates (default; financial_decisions.md #3)
    aligned = matrix.dropna(how="any")
    if aligned.empty:
        raise MarketDataError("no common trading dates after alignment")

    report = AlignmentReport(
        source_dir=source_dir,
        tickers=tickers,
        requested_start=start,
        requested_end=end,
        rows_per_ticker={
            tk: int(_slice_series(series[tk], start, end).shape[0]) for tk in tickers
        },
        missing_per_ticker=missing_per_ticker,
        common_rows=int(aligned.shape[0]),
        total_rows=int(matrix.shape[0]),
        filled_cells=filled,
        fill_method=f"forward-fill(max_gap={ffill_max_gap})" if ffill_max_gap > 0 else None,
        notes=notes,
    )
    validate_prices(aligned)
    return aligned, report


def _slice_series(s: pd.Series, start: str | None, end: str | None) -> pd.Series:
    mask = pd.Series(True, index=s.index)
    if start is not None:
        mask &= s.index >= pd.Timestamp(start)
    if end is not None:
        mask &= s.index <= pd.Timestamp(end)
    return s.loc[mask]


def load_any_price_matrix(
    path_or_df,
    tickers: list[str] | None = None,
    start: str | None = None,
    end: str | None = None,
) -> pd.DataFrame:
    """Load a generic price matrix from CSV (Date + one Close column per ticker),
    or a single-ticker CSV, or an already-built DataFrame. Used by the engine
    for uploaded/sample sources in later stages; returns a validated matrix.
    """
    if isinstance(path_or_df, pd.DataFrame):
        df = path_or_df.copy()
    else:
        df = pd.read_csv(path_or_df)
    if "Date" in df.columns:
        df = df.set_index(pd.to_datetime(df["Date"], format="mixed"))
        df = df.drop(columns=["Date"], errors="ignore")
    if start is not None:
        df = df.loc[df.index >= pd.Timestamp(start)]
    if end is not None:
        df = df.loc[df.index <= pd.Timestamp(end)]
    if tickers is not None:
        missing = [t for t in tickers if t not in df.columns]
        if missing:
            raise MarketDataError(f"requested tickers missing from matrix: {missing}")
        df = df[tickers]
    validate_prices(df)
    return df
