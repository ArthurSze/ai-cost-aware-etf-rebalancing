"""Cost-aware portfolio optimizer (C1).

Objective (financial_decisions.md #1):

    min_w  (gamma/2) * w^T Sigma w  -  mu^T w  +  tau * sum_i( c_i * |w_i - w_i_old| )
    s.t.   w_i >= 0 (long-only)
           sum_i w_i = 1 (fully invested)
           optional: w_i <= max_position ;  0.5 * sum_i |w_i - w_i_old| <= turnover_max

The absolute-value trading-cost term is convexified with epigraph variables
t_i (t_i >= |w_i - w_i_old|), giving a convex QP that CVXPY solves with
CLARABEL (fallback OSQP, SCS). An independent SciPy SLSQP solve of the same
problem (same epigraph variables, smooth objective) is provided as a
cross-check (mandatory C1 verification).

Cash treatment:
  - cash_mode="separate" (default): weights are the risky sleeve, sum to 1;
    cash is a separate bucket, NOT optimized.
  - cash_mode="include": cash is an extra (risk-free, zero-cost) asset whose
    weight is 1 - sum(risky weights); the optimizer solves the augmented
    (n+1)-asset system with sum(w_all) = 1.

Realized costs are computed by backend.app.services.trades and are
independent of `tau` (financial_decisions.md #2).
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from backend.app.core.config import DEFAULT_COST_BPS
from backend.app.services.trades import TradeResult, compute_trades

try:
    import cvxpy as cp
except Exception:  # pragma: no cover - dependency check
    cp = None

try:
    from scipy.optimize import minimize
except Exception:  # pragma: no cover
    minimize = None


class OptimizeError(ValueError):
    """Raised when the optimization problem is invalid or cannot be solved."""


@dataclass
class OptimizeInputs:
    mu: np.ndarray            # annualized expected returns (n,)
    sigma: np.ndarray         # annualized covariance (n, n)
    w_old: np.ndarray         # current weights (n,), risky sleeve
    gamma: float = 2.0        # risk aversion (dimensionless, > 0)
    tau: float = 1.0          # cost penalty scaling (dimensionless, >= 0)
    cost_bps: float | np.ndarray = DEFAULT_COST_BPS  # per-asset cost rate (bps)
    max_position: float | None = None
    turnover_max: float | None = None     # one-way turnover cap (0..1)
    cash_mode: str = "separate"           # "separate" | "include"
    portfolio_value: float = 1.0
    labels: list[str] | None = None


@dataclass
class OptimizeResult:
    status: str                # "ok" | "warning" | "error"
    message: str
    weights: np.ndarray        # risky weights (or augmented with CASH in include mode)
    objective: float
    expected_return: float     # mu^T w (annualized)
    expected_variance: float   # w^T Sigma w (annualized)
    expected_volatility: float
    solver_name: str
    trade: TradeResult
    gamma: float
    tau: float
    cost_bps: np.ndarray
    max_position: float | None
    turnover_max: float | None
    cash_mode: str
    n_assets: int
    iterations: int = 0
    raw_status: str = ""


def _validate_inputs(inp: OptimizeInputs) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    mu = np.asarray(inp.mu, dtype=float)
    sigma = np.asarray(inp.sigma, dtype=float)
    w_old = np.asarray(inp.w_old, dtype=float)
    if mu.ndim != 1 or sigma.ndim != 2 or sigma.shape[0] != sigma.shape[1] or sigma.shape[0] != mu.shape[0]:
        raise OptimizeError("mu and sigma shapes must be (n,) and (n, n)")
    n = mu.shape[0]
    if n < 2:
        raise OptimizeError("need at least 2 assets")
    if w_old.shape != (n,):
        raise OptimizeError(f"w_old must have shape (n,) = ({n},)")
    if not (np.isfinite(mu).all() and np.isfinite(sigma).all() and np.isfinite(w_old).all()):
        raise OptimizeError("inputs contain non-finite values")
    if not np.allclose(sigma, sigma.T, atol=1e-12):
        raise OptimizeError("sigma must be symmetric")
    if inp.gamma <= 0:
        raise OptimizeError("gamma must be > 0")
    if inp.tau < 0:
        raise OptimizeError("tau must be >= 0")
    if inp.max_position is not None and not (0 < inp.max_position <= 1):
        raise OptimizeError("max_position must be in (0, 1]")
    if inp.turnover_max is not None and not (0 <= inp.turnover_max <= 1):
        raise OptimizeError("turnover_max must be in [0, 1]")
    if inp.cash_mode not in ("separate", "include"):
        raise OptimizeError("cash_mode must be 'separate' or 'include'")
    return mu, sigma, w_old


def _cost_fraction(n_risky: int, cost_bps: float | np.ndarray, include_cash: bool) -> np.ndarray:
    """Per-asset cost rates as fractions; cash (if present) has zero cost."""
    if np.isscalar(cost_bps):
        c = np.full(n_risky, float(cost_bps) / 10_000.0)
    else:
        c_arr = np.asarray(cost_bps, dtype=float)
        if c_arr.shape != (n_risky,):
            raise OptimizeError("per-asset cost_bps must match the number of risky assets")
        c = c_arr / 10_000.0
    if (c < 0).any():
        raise OptimizeError("cost rates must be non-negative")
    if include_cash:
        c = np.append(c, 0.0)
    return c


def _augment_for_cash(inp: OptimizeInputs, mu: np.ndarray, sigma: np.ndarray, w_old: np.ndarray):
    """cash_mode='include': append a cash asset with zero return/risk/cost."""
    if inp.cash_mode == "separate":
        return mu, sigma, w_old, False, inp.labels
    n = mu.shape[0]
    mu_a = np.append(mu, 0.0)
    sigma_a = np.zeros((n + 1, n + 1))
    sigma_a[:n, :n] = sigma
    w_old_a = np.append(w_old, 1.0 - w_old.sum())
    labels_a = (inp.labels or [f"asset_{i}" for i in range(n)]) + ["CASH"]
    return mu_a, sigma_a, w_old_a, True, labels_a


def solve_cvxpy(inp: OptimizeInputs) -> OptimizeResult:
    if cp is None:
        raise OptimizeError("cvxpy is not installed")
    mu, sigma, w_old = _validate_inputs(inp)
    mu, sigma, w_old, include_cash, labels = _augment_for_cash(inp, mu, sigma, w_old)
    n = mu.shape[0]
    c_frac = _cost_fraction(n - (1 if include_cash else 0), inp.cost_bps, include_cash)
    labels = labels or [f"asset_{i}" for i in range(n)]

    w = cp.Variable(n)
    t = cp.Variable(n, nonneg=True)
    obj = cp.Minimize(
        0.5 * inp.gamma * cp.quad_form(w, sigma) - mu @ w + inp.tau * (c_frac @ t)
    )
    cons = [w >= 0, cp.sum(w) == 1, t >= w - w_old, t >= w_old - w]
    if inp.max_position is not None:
        n_risky = n - (1 if include_cash else 0)
        cons.append(w[:n_risky] <= inp.max_position)
    if inp.turnover_max is not None:
        cons.append(cp.sum(t) <= 2.0 * inp.turnover_max)

    problem = cp.Problem(obj, cons)
    solver_name = "CLARABEL"
    solver = getattr(cp, "CLARABEL", None)
    if solver is None:
        solver = cp.OSQP
        solver_name = "OSQP"
    try:
        problem.solve(solver=solver)
    except Exception as exc:  # pragma: no cover - fallback chain
        problem.solve(solver=cp.OSQP)
        solver_name = "OSQP"
        if problem.status not in ("optimal", "optimal_inaccurate"):
            problem.solve(solver=cp.SCS)
            solver_name = "SCS"

    status = problem.status
    if status not in ("optimal", "optimal_inaccurate"):
        raise OptimizeError(f"cvxpy solve failed: status={status}")
    w_opt = np.asarray(w.value, dtype=float).flatten()
    return _finalize(
        inp, w_opt, objective=float(problem.value), solver_name=solver_name,
        raw_status=status, include_cash=include_cash, labels=labels, mu=mu, sigma=sigma,
    )


def solve_slsqp(inp: OptimizeInputs) -> OptimizeResult:
    if minimize is None:
        raise OptimizeError("scipy is not installed")
    mu, sigma, w_old = _validate_inputs(inp)
    mu, sigma, w_old, include_cash, labels = _augment_for_cash(inp, mu, sigma, w_old)
    n = mu.shape[0]
    c_frac = _cost_fraction(n - (1 if include_cash else 0), inp.cost_bps, include_cash)
    labels = labels or [f"asset_{i}" for i in range(n)]
    n_risky = n - (1 if include_cash else 0)

    def obj(z):
        w = z[:n]
        t = z[n:]
        return 0.5 * inp.gamma * float(w @ sigma @ w) - float(mu @ w) + inp.tau * float(c_frac @ t)

    bounds = [(0.0, 1.0)] * n + [(0.0, 1.0)] * n

    cons = [{"type": "eq", "fun": lambda z: np.sum(z[:n]) - 1.0}]
    cons.append({"type": "ineq", "fun": lambda z: z[n:] - z[:n] + w_old})          # t >= w - w_old
    cons.append({"type": "ineq", "fun": lambda z: z[n:] + z[:n] - w_old})          # t >= w_old - w
    if inp.max_position is not None:
        cons.append({"type": "ineq", "fun": lambda z: inp.max_position - z[:n_risky]})
    if inp.turnover_max is not None:
        cons.append({"type": "ineq", "fun": lambda z: 2.0 * inp.turnover_max - np.sum(z[n:])})

    # feasible-ish start
    w0 = w_old.copy()
    if inp.max_position is not None:
        w0 = np.clip(w0, 0.0, inp.max_position)
        s = w0.sum()
        w0 = w0 / s if s > 1e-12 else np.full(n, 1.0 / n)
        if include_cash:
            w0[-1] = 1.0 - w0[:n_risky].sum()  # keep augmented consistent
    t0 = np.abs(w0 - w_old)
    x0 = np.concatenate([w0, t0])

    res = minimize(
        obj, x0, method="SLSQP", bounds=bounds, constraints=cons,
        options={"ftol": 1e-12, "maxiter": 20000, "disp": False},
    )
    if not res.success and res.status not in (0,):
        raise OptimizeError(f"SLSQP failed: {res.message}")
    w_opt = np.asarray(res.x[:n], dtype=float)
    return _finalize(
        inp, w_opt, objective=float(res.fun), solver_name="SLSQP",
        raw_status=res.message, include_cash=include_cash, labels=labels,
        mu=mu, sigma=sigma, iterations=int(res.nit) if hasattr(res, "nit") else 0,
    )


def _finalize(
    inp: OptimizeInputs,
    w_opt: np.ndarray,
    objective: float,
    solver_name: str,
    raw_status: str,
    include_cash: bool,
    labels: list[str],
    mu: np.ndarray,
    sigma: np.ndarray,
    iterations: int = 0,
) -> OptimizeResult:
    # numerical clean-up for reporting
    tol = 1e-9
    w_opt = np.where(np.abs(w_opt) < tol, 0.0, w_opt)
    if include_cash:
        # in include mode the solver enforces sum(w_all) = 1 with cash >= 0;
        # re-derive the cash weight from the risky sleeve for reporting
        w_opt[-1] = max(0.0, 1.0 - w_opt[: len(w_opt) - 1].sum())

    exp_ret = float(mu @ w_opt)
    exp_var = float(w_opt @ sigma @ w_opt)
    exp_vol = float(np.sqrt(max(exp_var, 0.0)))

    w_old_raw = np.asarray(inp.w_old, dtype=float)
    if include_cash:
        w_old_raw = np.append(w_old_raw, 1.0 - w_old_raw.sum())

    trade = compute_trades(
        weights=w_opt,
        w_old=w_old_raw,
        cost_bps=inp.cost_bps,
        portfolio_value=inp.portfolio_value,
        labels=labels,
    )
    status = "ok" if solver_name != "SCS" else "warning"
    return OptimizeResult(
        status=status,
        message="solved",
        weights=w_opt,
        objective=objective,
        expected_return=exp_ret,
        expected_variance=exp_var,
        expected_volatility=exp_vol,
        solver_name=solver_name,
        trade=trade,
        gamma=inp.gamma,
        tau=inp.tau,
        cost_bps=np.asarray(inp.cost_bps, dtype=float) if not np.isscalar(inp.cost_bps) else float(inp.cost_bps),
        max_position=inp.max_position,
        turnover_max=inp.turnover_max,
        cash_mode=inp.cash_mode,
        n_assets=len(w_opt),
        iterations=iterations,
        raw_status=raw_status,
    )


def cross_check(inp: OptimizeInputs, tol: float = 1e-6, objective_tol: float = 1e-5) -> dict:
    """Solve with both CVXPY and SLSQP and compare within documented tolerances."""
    r_cvx = solve_cvxpy(inp)
    r_sls = solve_slsqp(inp)
    w_diff = float(np.max(np.abs(r_cvx.weights - r_sls.weights)))
    obj_diff = abs(r_cvx.objective - r_sls.objective)
    return {
        "ok": bool(w_diff <= tol and obj_diff <= objective_tol),
        "max_abs_weight_diff": w_diff,
        "objective_diff": obj_diff,
        "weight_tol": tol,
        "objective_tol": objective_tol,
        "cvxpy": {"weights": r_cvx.weights.tolist(), "objective": r_cvx.objective, "solver": r_cvx.solver_name},
        "slsqp": {"weights": r_sls.weights.tolist(), "objective": r_sls.objective, "solver": r_sls.solver_name},
    }
