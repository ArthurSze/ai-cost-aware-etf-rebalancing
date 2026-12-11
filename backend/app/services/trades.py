"""Trade derivation, turnover and realized transaction costs (C1).

This module NEVER receives `tau` — realized costs are a pure function of the
trades and the actual cost-rate assumptions c_i (financial_decisions.md #1, #2):

    one-way turnover  = 0.5 * sum_i |w_i - w_i_old|
    realized cost     = V * sum_i ( c_i * |w_i - w_i_old| )
    buys  notional    = V * sum_{i: dw_i>0} dw_i
    sells notional    = V * sum_{i: dw_i<0} |dw_i|

Units:
  - weights w, w_old: fractions of the relevant sleeve (sum to 1 in
    'separate' cash mode; risky sum to 1 - w_cash in 'include' mode)
  - cost rates c_i: fraction of traded notional per unit weight change
    (e.g. 10 bps = 0.001)
  - V: portfolio value in currency units (e.g. USD)
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from backend.app.core.config import DEFAULT_COST_BPS


class TradeError(ValueError):
    """Raised when trade inputs are inconsistent."""


@dataclass
class TradeLeg:
    asset: str
    weight_change: float   # dw_i = w_i - w_i_old
    direction: str         # "buy" | "sell" | "hold"
    notional: float        # V * |dw_i| (0 for hold)
    cost_rate: float       # fraction
    cost_amount: float     # V * c_i * |dw_i|


@dataclass
class TradeResult:
    legs: list[TradeLeg]
    one_way_turnover: float
    gross_notional: float        # V * sum |dw_i| (buys+sells combined)
    buys_notional: float
    sells_notional: float
    realized_cost: float         # V * sum c_i |dw_i|
    net_cash_change: float       # sells - buys - realized_cost
    cash_after: float | None     # only when cash_before is provided
    weights: np.ndarray
    w_old: np.ndarray
    labels: list[str]
    portfolio_value: float


def compute_trades(
    weights: np.ndarray,
    w_old: np.ndarray,
    cost_bps: float | np.ndarray,
    portfolio_value: float = 1.0,
    labels: list[str] | None = None,
    cash_before: float | None = None,
) -> TradeResult:
    """Derive trades, turnover and realized costs from target vs. old weights.

    cost_bps: uniform scalar or per-asset array (basis points). Converted to
    fractions internally (bps / 10000). tau is intentionally absent.
    """
    w = np.asarray(weights, dtype=float)
    wo = np.asarray(w_old, dtype=float)
    if w.shape != wo.shape:
        raise TradeError("weights and w_old must have the same shape")
    n = w.shape[0]

    if np.isscalar(cost_bps):
        c_frac = np.full(n, float(cost_bps) / 10_000.0)
    else:
        c_arr = np.asarray(cost_bps, dtype=float)
        if c_arr.shape != (n,):
            raise TradeError("per-asset cost_bps must match the number of assets")
        c_frac = c_arr / 10_000.0
    if (c_frac < 0).any():
        raise TradeError("cost rates must be non-negative")

    dw = w - wo
    one_way_turnover = 0.5 * np.abs(dw).sum()
    realized_cost = portfolio_value * float(np.sum(c_frac * np.abs(dw)))
    gross = portfolio_value * float(np.abs(dw).sum())
    buys = portfolio_value * float(np.maximum(dw, 0.0).sum())
    sells = portfolio_value * float(np.maximum(-dw, 0.0).sum())

    names = labels if labels is not None else [f"asset_{i}" for i in range(n)]
    legs = []
    for i in range(n):
        delta = float(dw[i])
        if abs(delta) < 1e-14:
            direction = "hold"
        else:
            direction = "buy" if delta > 0 else "sell"
        legs.append(
            TradeLeg(
                asset=str(names[i]),
                weight_change=delta,
                direction=direction,
                notional=portfolio_value * abs(delta),
                cost_rate=float(c_frac[i]),
                cost_amount=portfolio_value * float(c_frac[i] * abs(delta)),
            )
        )

    cash_after = None
    if cash_before is not None:
        cash_after = cash_before + sells - buys - realized_cost

    return TradeResult(
        legs=legs,
        one_way_turnover=one_way_turnover,
        gross_notional=gross,
        buys_notional=buys,
        sells_notional=sells,
        realized_cost=realized_cost,
        net_cash_change=sells - buys - realized_cost,
        cash_after=cash_after,
        weights=w,
        w_old=wo,
        labels=names,
        portfolio_value=portfolio_value,
    )
