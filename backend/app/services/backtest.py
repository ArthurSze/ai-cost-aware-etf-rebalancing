"""Walk-forward backtesting and four-strategy comparison (C2, reviewed).

Design (per confirmed configuration and docs/financial_decisions.md #5):

  - SIGNAL dates: last trading day of each calendar quarter. After the close
    of the signal date `t`, mu/Sigma are estimated using ONLY data through `t`
    (inclusive) and the target portfolio is chosen. No future prices are used
    for estimation.
  - EXECUTION dates: the next available trading day strictly after `t`.
    Trades are executed at the execution date's closing price, transaction
    costs are deducted at execution, and actual post-cost holdings
    (`w_target * (V - Cost)`) are marked at the execution price. The
    holding-period return starts only after execution.
  - The same signal/execution convention applies to all four strategies.
  - The net equity curve includes the INITIAL CAPITAL baseline point at the
    first signal date (before any trade), so the establishment cost appears in
    cumulative return, CAGR and maximum drawdown.
  - Identical dates, universe, initial capital and price basis across all
    four strategies (benchmark alignment).
  - Net performance: value after deducting realized costs at execution.
    Gross performance: identical trades with NO cost deduction.

Strategies:
  1. cost_aware  - CVXPY optimizer with tau in the objective.
  2. cost_free   - identical estimation/constraints, tau = 0 in the
                   objective (trades as if costs were zero; actual costs are
                   still deducted for net performance).
  3. equal_weight - quarterly rebalance to 1/n.
  4. buy_hold     - initial 1/n allocation, no trading afterwards.

Metrics (per strategy, net and gross): cumulative return, annualized return
(CAGR, 252 trading days/year), annualized volatility, historical Sharpe
ratio, maximum drawdown, total one-way turnover, cumulative transaction costs.

Sharpe ratio (historical, conventional):
  Sharpe = sqrt(252) * mean(daily excess return) / std(daily excess return)
  where daily excess return = daily simple return - rf/252 (rf = 0 baseline).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone

import numpy as np
import pandas as pd

from backend.app.core.config import DEFAULT_INITIAL_CAPITAL, DEFAULT_COST_BPS, DEFAULT_RISK_FREE_RATE
from backend.app.services.estimator import estimate_from_prices
from backend.app.services.market_data import validate_prices
from backend.app.services.optimizer import OptimizeInputs, solve_cvxpy

STRATEGIES = ("cost_aware", "cost_free", "equal_weight", "buy_hold")
N_ANNUAL = 252


class BacktestError(ValueError):
    """Raised for invalid backtest configuration or insufficient data."""


@dataclass
class BacktestConfig:
    prices: pd.DataFrame
    strategy: str = "cost_aware"
    initial_capital: float = DEFAULT_INITIAL_CAPITAL
    cost_bps: float | np.ndarray = DEFAULT_COST_BPS
    gamma: float = 2.0
    tau: float = 1.0
    max_position: float | None = None
    turnover_max: float | None = None
    design_window_days: int = 3 * 252
    risk_free_rate: float = DEFAULT_RISK_FREE_RATE
    shrink: bool = True
    end: str | None = None  # evaluation end (default: last price date)


@dataclass
class PeriodRecord:
    period_index: int
    rebalance_date: pd.Timestamp   # SIGNAL date (estimation uses data <= this)
    execution_date: pd.Timestamp   # EXECUTION date (strictly after signal)
    value_pre: float               # net value at execution before trade
    value_post: float              # net value at execution after cost deduction
    cost: float                    # realized transaction cost at execution (currency)
    turnover: float                # one-way turnover at execution
    design_n_obs: int | None       # return observations in the design window
    weights_pre: dict[str, float]  # actual weights at execution (pre-trade)
    weights_post: dict[str, float] # target weights applied at execution
    period_net_return: float       # drift from V_post(x_i) to V_pre(x_{i+1})
    period_gross_return: float
    solver: str | None = None


@dataclass
class BacktestResult:
    strategy: str
    config: BacktestConfig
    periods: list[PeriodRecord] = field(default_factory=list)
    net_value: pd.Series | None = None      # daily net portfolio value (V0 baseline at t0)
    gross_value: pd.Series | None = None    # daily gross portfolio value (V0 baseline at t0)
    metrics_net: dict = field(default_factory=dict)
    metrics_gross: dict = field(default_factory=dict)
    total_turnover: float = 0.0
    cumulative_costs: float = 0.0
    cumulative_costs_pct: float = 0.0
    establishment_cost: float = 0.0
    rebalance_dates: list[pd.Timestamp] = field(default_factory=list)      # signals
    execution_dates: list[pd.Timestamp] = field(default_factory=list)
    generated_utc: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


def rebalance_dates(
    index: pd.DatetimeIndex, first_possible: pd.Timestamp,
    end: pd.Timestamp | None = None,
) -> list[pd.Timestamp]:
    """Last trading day of each calendar quarter within [first_possible, end]."""
    idx = index[(index >= first_possible) & (index <= (end or index[-1]))]
    if len(idx) == 0:
        return []
    s = pd.Series(idx)
    grp = s.groupby([s.dt.year, s.dt.quarter])
    return [ts for ts in grp.apply(lambda g: g.iloc[-1]).tolist()]


def schedule_dates(
    index: pd.DatetimeIndex, first_possible: pd.Timestamp,
    end: pd.Timestamp | None = None,
) -> tuple[list[pd.Timestamp], list[pd.Timestamp]]:
    """Signal dates (quarter-ends) and their strictly-following execution dates.

    A signal is kept only if a next trading day exists and (when `end` is
    given) that execution day is <= end. Execution is the next trading day
    strictly after the signal, never the same day (no same-close look-ahead).
    """
    end_ts = end or index[-1]
    sigs = rebalance_dates(index, first_possible, end_ts)
    pos = index.get_indexer(sigs)
    signals, executions = [], []
    for t, p in zip(sigs, pos):
        if p + 1 < len(index) and index[p + 1] <= end_ts:
            signals.append(t)
            executions.append(index[p + 1])
    return signals, executions


def design_window(prices: pd.DataFrame, t: pd.Timestamp, days: int) -> pd.DataFrame:
    """Design window: the last `days` rows of prices up to and including t."""
    hist = prices.loc[:t]
    if len(hist) < days:
        raise BacktestError(f"insufficient history at {t.date()}: {len(hist)} < {days}")
    return hist.iloc[-days:]


def _target_weights(
    cfg: BacktestConfig,
    prices: pd.DataFrame,
    t: pd.Timestamp,
    w_old: np.ndarray,
    labels: list[str],
) -> tuple[np.ndarray, int | None, str | None]:
    """Return (target_weights, design_n_obs, solver_name) for optimizer strategies.

    `t` is the SIGNAL date; estimation uses only prices <= t (no look-ahead).
    `w_old` is the portfolio's actual weights at the signal date close, so the
    cost penalty reflects trading from the position known at signal time.
    """
    if cfg.strategy in ("equal_weight", "buy_hold"):
        return np.full(len(labels), 1.0 / len(labels)), None, None
    win = design_window(prices, t, cfg.design_window_days)
    est = estimate_from_prices(win, shrink=cfg.shrink)
    inp = OptimizeInputs(
        mu=est.mu, sigma=est.sigma, w_old=w_old,
        gamma=cfg.gamma,
        tau=0.0 if cfg.strategy == "cost_free" else cfg.tau,
        cost_bps=cfg.cost_bps,
        max_position=cfg.max_position,
        turnover_max=cfg.turnover_max,
        portfolio_value=1.0,
        labels=labels,
    )
    res = solve_cvxpy(inp)
    w = res.weights.copy()
    # project onto the sum-to-one simplex: the solver keeps sum(w) == 1 only
    # within its constraint tolerance (~1e-9); renormalizing makes the
    # portfolio exactly fully invested so value accounting is exact.
    w = np.where(np.abs(w) < 1e-9, 0.0, w)
    w = np.clip(w, 0.0, None)  # long-only (solver may return ~1e-9 negatives)
    w = w / w.sum()
    return w, est.n_obs, res.solver_name


def compute_metrics(value: pd.Series, initial_capital: float, rf: float = 0.0) -> dict:
    """Annualized performance metrics from a daily portfolio-value series.

    The series includes the initial-capital baseline as its first point, so the
    establishment cost is reflected in cumulative return, CAGR and drawdown.

    Sharpe (historical): sqrt(252) * mean(daily excess) / std(daily excess),
    daily excess = daily simple return - rf/252.
    """
    v = value.dropna()
    if len(v) < 2:
        return {
            "cumulative_return": np.nan, "annualized_return": np.nan,
            "annualized_volatility": np.nan, "sharpe": np.nan, "max_drawdown": np.nan,
            "final_value": np.nan, "days": 0,
        }
    total_return = float(v.iloc[-1] / initial_capital - 1.0)
    years = len(v) / float(N_ANNUAL)
    cagr = float((v.iloc[-1] / initial_capital) ** (1.0 / years) - 1.0) if years > 0 else np.nan
    r = v.pct_change().dropna()
    daily_rf = rf / float(N_ANNUAL)
    e = r - daily_rf
    mean_e = float(e.mean())
    std_e = float(e.std(ddof=1)) if len(e) > 1 else 0.0
    ann_vol = std_e * np.sqrt(float(N_ANNUAL))
    sharpe = float(mean_e * float(N_ANNUAL) / ann_vol) if ann_vol > 1e-12 else np.nan
    dd = float((v / v.cummax() - 1.0).min())
    return {
        "cumulative_return": round(total_return, 6),
        "annualized_return": round(cagr, 6),
        "annualized_volatility": round(ann_vol, 6),
        "sharpe": round(sharpe, 6),
        "max_drawdown": round(dd, 6),
        "final_value": round(float(v.iloc[-1]), 2),
        "days": int(len(v)),
    }


def run_backtest(cfg: BacktestConfig) -> BacktestResult:
    """Run a single-strategy walk-forward backtest on the given price matrix.

    Timing (reviewed convention):
      - At signal date t (quarter-end, after close): estimate mu/Sigma using
        prices <= t and choose the target portfolio. No trades happen yet.
      - At execution date x (next trading day strictly after t): execute at
        the closing price of x, deduct costs, mark holdings to x's price.
      - Holding-period returns are computed only after execution.
      - The daily net curve starts with the V0 baseline at the first signal.
    """
    if cfg.strategy not in STRATEGIES:
        raise BacktestError(f"unknown strategy: {cfg.strategy}")
    validate_prices(cfg.prices, min_assets=2, min_obs=60)
    prices = cfg.prices
    idx = prices.index
    n = prices.shape[1]
    labels = list(prices.columns)
    if cfg.design_window_days < 60:
        raise BacktestError("design_window_days must be >= 60")
    if len(idx) <= cfg.design_window_days:
        raise BacktestError("insufficient history for the design window")

    if np.isscalar(cfg.cost_bps):
        c_frac = np.full(n, float(cfg.cost_bps) / 1e4)
    else:
        c_frac = np.asarray(cfg.cost_bps, dtype=float) / 1e4
    if (c_frac < 0).any():
        raise BacktestError("cost rates must be non-negative")

    first_possible = idx[cfg.design_window_days - 1]
    end_ts = pd.Timestamp(cfg.end) if cfg.end else idx[-1]
    signals, executions = schedule_dates(idx, first_possible, end_ts)
    if not signals:
        raise BacktestError("no signal dates after satisfying the design window")

    V0 = float(cfg.initial_capital)
    w_initial = np.full(n, 1.0 / n)

    sig_map = {s: i for i, s in enumerate(signals)}
    exec_map = {x: i for i, x in enumerate(executions)}

    periods: list[PeriodRecord] = []
    net_units: np.ndarray | None = None     # None until the first execution
    gross_units: np.ndarray | None = None
    pending_target: np.ndarray | None = None
    pending_des: int | None = None
    pending_sol: str | None = None
    v_post_prev: float | None = None        # net post-execution value (previous period)
    g_post_prev: float | None = None        # gross pre-execution value (previous period)
    daily_rows: list[tuple[pd.Timestamp, float, float]] = []
    total_turnover = 0.0
    cumulative_costs = 0.0
    establishment_cost = 0.0

    all_days = idx[(idx >= signals[0]) & (idx <= end_ts)]
    for s in all_days:
        p_s = prices.loc[s].to_numpy(dtype=float)

        # ---- SIGNAL: choose target after the close of s (no portfolio change) ----
        if s in sig_map:
            i = sig_map[s]
            if net_units is None:
                w_old = np.zeros(n)
            else:
                v_now = float(np.sum(net_units * p_s))
                w_old = net_units * p_s / v_now
            if cfg.strategy in ("cost_aware", "cost_free"):
                pending_target, pending_des, pending_sol = _target_weights(
                    cfg, prices, s, w_old, labels)
            else:
                pending_target = w_initial.copy()
                pending_des, pending_sol = None, None

        # ---- EXECUTION: trade at the closing price of s, deduct costs ----
        if s in exec_map:
            i = exec_map[s]
            if net_units is None:
                V_net_pre = V0
                V_gross_pre = V0
                w_actual = np.zeros(n)
            else:
                V_net_pre = float(np.sum(net_units * p_s))
                V_gross_pre = float(np.sum(gross_units * p_s))
                w_actual = net_units * p_s / V_net_pre

            if cfg.strategy == "buy_hold":
                if i == 0:
                    # establishment: build the initial 1/n portfolio from cash
                    # (paid at the first execution); no trading afterwards
                    dw = pending_target - w_actual   # w_actual = zeros (cash)
                    cost = V_net_pre * float(np.sum(c_frac * np.abs(dw)))
                    turnover = 0.5 * float(np.abs(dw).sum())
                    V_net_post = V_net_pre - cost
                    net_units = pending_target * V_net_post / p_s
                    gross_units = pending_target * V_gross_pre / p_s
                    weight_post = pending_target
                else:
                    # buy-and-hold: NO trading after establishment; holdings drift
                    cost = 0.0
                    turnover = 0.0
                    V_net_post = V_net_pre
                    weight_post = w_actual
            else:
                dw = pending_target - w_actual
                cost = V_net_pre * float(np.sum(c_frac * np.abs(dw)))
                turnover = 0.5 * float(np.abs(dw).sum())
                V_net_post = V_net_pre - cost
                net_units = pending_target * V_net_post / p_s
                gross_units = pending_target * V_gross_pre / p_s
                weight_post = pending_target

            if i == 0:
                establishment_cost = cost
            total_turnover += turnover
            cumulative_costs += cost

            # period return for the PREVIOUS period: drift from its post-
            # execution value to this pre-execution value
            if v_post_prev is not None:
                periods[i - 1].period_net_return = V_net_pre / v_post_prev - 1.0
                periods[i - 1].period_gross_return = V_gross_pre / g_post_prev - 1.0
            v_post_prev = V_net_post
            g_post_prev = V_gross_pre

            periods.append(PeriodRecord(
                period_index=i,
                rebalance_date=signals[i],
                execution_date=s,
                value_pre=V_net_pre,
                value_post=V_net_post,
                cost=cost,
                turnover=turnover,
                design_n_obs=pending_des,
                weights_pre={lab: round(float(w), 10) for lab, w in zip(labels, w_actual)},
                weights_post={lab: round(float(w), 10) for lab, w in zip(labels, weight_post)},
                period_net_return=np.nan,
                period_gross_return=np.nan,
                solver=pending_sol,
            ))

        # ---- daily value for this day ----
        # before the first execution the portfolio is cash at V0; at an
        # execution day the value below is the post-cost value because
        # net_units was just updated to the post-cost holdings.
        if net_units is None:
            net_val = V0
        else:
            net_val = float(np.sum(net_units * p_s))
        if gross_units is None:
            gross_val = V0
        else:
            gross_val = float(np.sum(gross_units * p_s))
        daily_rows.append((s, net_val, gross_val))

    # final (partial) period return: from the last post-execution value to the
    # final daily value
    if v_post_prev is not None:
        periods[-1].period_net_return = daily_rows[-1][1] / v_post_prev - 1.0
        periods[-1].period_gross_return = daily_rows[-1][2] / g_post_prev - 1.0

    daily = pd.DataFrame(daily_rows, columns=["date", "net", "gross"]).set_index("date")
    daily = daily[~daily.index.duplicated(keep="first")].sort_index()

    return BacktestResult(
        strategy=cfg.strategy,
        config=cfg,
        periods=periods,
        net_value=daily["net"],
        gross_value=daily["gross"],
        metrics_net=compute_metrics(daily["net"], V0, cfg.risk_free_rate),
        metrics_gross=compute_metrics(daily["gross"], V0, cfg.risk_free_rate),
        total_turnover=total_turnover,
        cumulative_costs=cumulative_costs,
        cumulative_costs_pct=cumulative_costs / V0,
        establishment_cost=establishment_cost,
        rebalance_dates=signals,
        execution_dates=executions,
    )


def run_comparison(cfg: BacktestConfig) -> dict[str, BacktestResult]:
    """Run all four strategies on identical dates/universe/capital/price basis."""
    out: dict[str, BacktestResult] = {}
    for s in STRATEGIES:
        c = BacktestConfig(
            prices=cfg.prices, strategy=s, initial_capital=cfg.initial_capital,
            cost_bps=cfg.cost_bps, gamma=cfg.gamma, tau=cfg.tau,
            max_position=cfg.max_position, turnover_max=cfg.turnover_max,
            design_window_days=cfg.design_window_days, risk_free_rate=cfg.risk_free_rate,
            shrink=cfg.shrink, end=cfg.end,
        )
        out[s] = run_backtest(c)
    return out


def run_sensitivity(
    cfg: BacktestConfig,
    costs_bps: list[float] | None = None,
    gammas: list[float] | None = None,
) -> dict:
    """Cost and gamma sensitivity walk-forward runs (cost_aware + cost_free).

    costs_bps defaults to [5, 10, 20, 30, 50] at cfg.gamma;
    gammas defaults to [1, 2, 5, 7, 10] at cfg.cost_bps.
    Returns {"cost_sweep": [...], "gamma_sweep": [...]}.
    """
    costs = costs_bps or [5, 10, 20, 30, 50]
    gammas = gammas or [1, 2, 5, 7, 10]

    cost_sweep: list[dict] = []
    for c in costs:
        row: dict = {"cost_bps": c}
        for s in ("cost_aware", "cost_free"):
            c2 = BacktestConfig(
                prices=cfg.prices, strategy=s, initial_capital=cfg.initial_capital,
                cost_bps=float(c), gamma=cfg.gamma, tau=cfg.tau,
                max_position=cfg.max_position, turnover_max=cfg.turnover_max,
                design_window_days=cfg.design_window_days, risk_free_rate=cfg.risk_free_rate,
                shrink=cfg.shrink, end=cfg.end,
            )
            r = run_backtest(c2)
            row[f"{s}_net_cagr"] = r.metrics_net["annualized_return"]
            row[f"{s}_net_vol"] = r.metrics_net["annualized_volatility"]
            row[f"{s}_net_sharpe"] = r.metrics_net["sharpe"]
            row[f"{s}_turnover"] = round(r.total_turnover, 6)
            row[f"{s}_costs_pct"] = round(r.cumulative_costs_pct, 6)
        cost_sweep.append(row)

    gamma_sweep: list[dict] = []
    for g in gammas:
        row = {"gamma": g}
        for s in ("cost_aware", "cost_free"):
            c2 = BacktestConfig(
                prices=cfg.prices, strategy=s, initial_capital=cfg.initial_capital,
                cost_bps=cfg.cost_bps, gamma=float(g), tau=cfg.tau,
                max_position=cfg.max_position, turnover_max=cfg.turnover_max,
                design_window_days=cfg.design_window_days, risk_free_rate=cfg.risk_free_rate,
                shrink=cfg.shrink, end=cfg.end,
            )
            r = run_backtest(c2)
            row[f"{s}_net_cagr"] = r.metrics_net["annualized_return"]
            row[f"{s}_net_vol"] = r.metrics_net["annualized_volatility"]
            row[f"{s}_net_sharpe"] = r.metrics_net["sharpe"]
            row[f"{s}_turnover"] = round(r.total_turnover, 6)
        gamma_sweep.append(row)

    return {"cost_sweep": cost_sweep, "gamma_sweep": gamma_sweep}


def periods_to_frame(result: BacktestResult) -> pd.DataFrame:
    """Flatten period records to a DataFrame for reproducible CSV export."""
    rows = []
    for p in result.periods:
        row = {
            "strategy": result.strategy,
            "period_index": p.period_index,
            "rebalance_date": p.rebalance_date.strftime("%Y-%m-%d"),
            "execution_date": p.execution_date.strftime("%Y-%m-%d"),
            "value_pre": round(p.value_pre, 4),
            "value_post": round(p.value_post, 4),
            "cost": round(p.cost, 4),
            "turnover": round(p.turnover, 8),
            "design_n_obs": p.design_n_obs,
            "period_net_return": round(p.period_net_return, 8),
            "period_gross_return": round(p.period_gross_return, 8),
            "solver": p.solver or "",
        }
        row.update({f"w_pre_{k}": v for k, v in p.weights_pre.items()})
        row.update({f"w_post_{k}": v for k, v in p.weights_post.items()})
        rows.append(row)
    return pd.DataFrame(rows)


def summary_frame(results: dict[str, BacktestResult]) -> pd.DataFrame:
    """Flatten net/gross metrics, turnover and costs for all strategies."""
    rows = []
    for strategy, r in results.items():
        row = {"strategy": strategy}
        for prefix, m in (("net", r.metrics_net), ("gross", r.metrics_gross)):
            for k in ("cumulative_return", "annualized_return", "annualized_volatility",
                      "sharpe", "max_drawdown", "final_value"):
                row[f"{prefix}_{k}"] = m.get(k)
        row["total_turnover"] = round(r.total_turnover, 6)
        row["cumulative_costs"] = round(r.cumulative_costs, 2)
        row["cumulative_costs_pct"] = round(r.cumulative_costs_pct, 6)
        row["establishment_cost"] = round(r.establishment_cost, 2)
        row["n_periods"] = len(r.periods)
        rows.append(row)
    return pd.DataFrame(rows)
