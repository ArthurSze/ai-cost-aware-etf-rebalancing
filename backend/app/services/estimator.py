"""Expected-return and covariance estimation (C1).

Methods (units documented in docs/engine_spec.md):
  - Expected returns: annualized arithmetic mean of daily simple returns:
        mu_i = 252 * mean_t( r_i,t ),   r_i,t = P_i,t / P_i,t-1 - 1
  - Covariance: annualized sample covariance (ddof=1) of daily returns:
        Sigma = 252 * cov( r_t )
  - Optional Ledoit-Wolf shrinkage (scikit-learn LedoitWolf) applied to the
    daily covariance before annualization; guarantees a positive-definite,
    better-conditioned Sigma.

Estimation window: the last `lookback_days` rows of the price matrix
(default: all rows). Only information up to the estimation date is used
(no look-ahead), which is the contract needed for walk-forward backtesting.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from backend.app.core.config import DEFAULT_RISK_FREE_RATE
from backend.app.services.market_data import MarketDataError, validate_prices

ANNUALIZATION = 252  # trading days per year (US equity convention)


class EstimationError(ValueError):
    """Raised when estimation inputs are invalid or insufficient."""


@dataclass
class EstimationResult:
    mu: np.ndarray            # annualized expected simple returns (n,)
    sigma: np.ndarray         # annualized covariance (n, n)
    daily_mean: np.ndarray    # daily mean returns (n,)
    daily_cov: np.ndarray     # daily covariance (n, n)
    annualization: int
    n_obs: int
    n_assets: int
    lookback_days: int | None
    shrinkage: bool
    shrinkage_intensity: float | None = None  # Ledoit-Wolf shrinkage weight (1 - intensity -> sample)
    labels: list[str] | None = None
    risk_free_rate: float = DEFAULT_RISK_FREE_RATE


def _to_returns(prices: pd.DataFrame) -> pd.DataFrame:
    rets = prices.pct_change(fill_method=None).iloc[1:]
    if rets.isna().any().any():
        cols = [c for c in rets.columns if rets[c].isna().any()]
        raise EstimationError(f"returns contain NaN (non-positive or invalid prices) in: {cols}")
    if not np.isfinite(rets.to_numpy(dtype=float)).all():
        raise EstimationError("returns contain non-finite values")
    return rets


def estimate_from_returns(
    returns: pd.DataFrame,
    shrink: bool = False,
    annualization: int = ANNUALIZATION,
) -> EstimationResult:
    """Estimate annualized mu/Sigma from a daily simple-returns matrix."""
    if not isinstance(returns, pd.DataFrame) or returns.shape[1] < 2:
        raise EstimationError("returns must be a DataFrame with at least 2 asset columns")
    if returns.shape[0] <= returns.shape[1]:
        raise EstimationError(
            f"not enough observations for covariance estimation: {returns.shape[0]} obs "
            f"for {returns.shape[1]} assets (need strictly more obs than assets)"
        )
    if returns.isna().any().any() or not np.isfinite(returns.to_numpy(dtype=float)).all():
        raise EstimationError("returns contain NaN or non-finite values")

    n = returns.shape[1]
    daily_mean = returns.mean(axis=0).to_numpy(dtype=float)
    daily_cov = returns.cov(ddof=1).to_numpy(dtype=float)

    shrinkage_intensity = None
    if shrink:
        from sklearn.covariance import LedoitWolf

        lw = LedoitWolf().fit(returns.to_numpy(dtype=float))
        daily_cov = lw.covariance_
        shrinkage_intensity = float(1.0 - lw.shrinkage_)  # lw.shrinkage_ = weight on sample

    mu = daily_mean * annualization
    sigma = daily_cov * annualization

    if not np.allclose(sigma, sigma.T, atol=1e-12):
        sigma = (sigma + sigma.T) / 2.0  # symmetrize to remove float asymmetry
    # PSD guard
    eig = np.linalg.eigvalsh((sigma + sigma.T) / 2.0)
    if eig.min() < -1e-10:
        raise EstimationError(f"covariance not positive semi-definite (min eig {eig.min():.3e})")

    return EstimationResult(
        mu=mu,
        sigma=sigma,
        daily_mean=daily_mean,
        daily_cov=daily_cov,
        annualization=int(annualization),
        n_obs=int(returns.shape[0]),
        n_assets=n,
        lookback_days=None,
        shrinkage=bool(shrink),
        shrinkage_intensity=shrinkage_intensity,
        labels=list(returns.columns),
    )


def estimate_from_prices(
    prices: pd.DataFrame,
    lookback_days: int | None = None,
    shrink: bool = False,
    annualization: int = ANNUALIZATION,
) -> EstimationResult:
    """Estimate from a validated price matrix.

    lookback_days: number of most recent rows used (default None -> all).
    If given, must be >= 2 and the sliced matrix must still pass validation.
    """
    validate_prices(prices)
    if lookback_days is not None:
        if lookback_days < 2:
            raise EstimationError("lookback_days must be >= 2")
        prices = prices.iloc[-lookback_days:]
    returns = _to_returns(prices)
    res = estimate_from_returns(returns, shrink=shrink, annualization=annualization)
    res.lookback_days = lookback_days
    return res
