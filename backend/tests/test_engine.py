"""C1 engine tests: estimator, optimizer (CVXPY + SLSQP), trades, market data.

Includes hand-calculable two- and three-asset cases, solver cross-check,
zero-trade / zero-cost cases, constraint tests, and market-data validation.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from backend.app.services.estimator import EstimationError, estimate_from_prices, estimate_from_returns
from backend.app.services.market_data import MarketDataError, load_market_prices, validate_prices
from backend.app.services.optimizer import OptimizeInputs, cross_check, solve_cvxpy, solve_slsqp
from backend.app.services.trades import compute_trades

# ---------------------------------------------------------------------------
# hand-checkable 2-asset inputs
# ---------------------------------------------------------------------------
MU2 = np.array([0.08, 0.12])
SIG2 = np.array([[0.04, 0.005], [0.005, 0.09]])

W_STAR_NOCOST = np.array([13 / 24, 11 / 24])  # budget-constrained tangency, gamma=2
OBJ_NOCOST = -0.06520833333333333            # (gamma/2=1) w'S w - mu'w at w*
RET_NOCOST = 0.09833333333333333
VAR_NOCOST = 0.033125
W_STAR_COST = np.array([0.625, 0.375])  # hand-solved, tau=1, c=100 bps, w_old=[1,0]
OBJ_COST = -0.056875
TURNOVER_COST = 0.375
REALIZED_COST_COST = 0.0075             # V=1, c=0.01, |dw| sum = 0.75


def inp2(cost=0.0, tau=1.0, gamma=2.0, w_old=None, **kw) -> OptimizeInputs:
    return OptimizeInputs(
        mu=MU2,
        sigma=SIG2,
        w_old=np.array([1.0, 0.0]) if w_old is None else np.asarray(w_old, dtype=float),
        gamma=gamma,
        tau=tau,
        cost_bps=cost,
        labels=["SPY", "QQQ"],
        **kw,
    )


# ---------------------------------------------------------------------------
# estimator
# ---------------------------------------------------------------------------

def test_estimator_hand_calculated():
    # 3 days of crafted returns: r = [[0.01, 0.02], [0.03, 0.04], [0.05, 0.06]]
    rets = pd.DataFrame({"A": [0.01, 0.03, 0.05], "B": [0.02, 0.04, 0.06]})
    res = estimate_from_returns(rets)
    assert res.mu == pytest.approx(np.array([0.03, 0.04]) * 252)
    # sample cov (ddof=1) of A: ((0.01-0.03)^2+(0.03-0.03)^2+(0.05-0.03)^2)/2 = 0.0004
    assert res.sigma[0, 0] == pytest.approx(0.0004 * 252)
    cov_AB = ((-0.02) * (-0.02) + 0.0 * 0.0 + 0.02 * 0.02) / 2
    assert res.sigma[0, 1] == pytest.approx(cov_AB * 252)


def test_estimator_requires_enough_obs():
    rets = pd.DataFrame(np.random.default_rng(0).normal(size=(3, 4)))
    with pytest.raises(EstimationError, match="not enough observations"):
        estimate_from_returns(rets)


def test_estimator_rejects_nonpositive_prices():
    prices = pd.DataFrame(
        {"A": [100.0, 101.0, 102.0, 103.0, 104.0, 105.0], "B": [50.0, 49.0, 0.0, 52.0, 53.0, 54.0]},
        index=pd.date_range("2020-01-01", periods=6),
    )
    with pytest.raises((MarketDataError, EstimationError)):
        estimate_from_prices(prices)


def test_ledoit_wolf_psd():
    rng = np.random.default_rng(42)
    rets = pd.DataFrame(rng.normal(0.001, 0.01, size=(300, 5)), columns=list("ABCDE"))
    res_lw = estimate_from_returns(rets, shrink=True)
    assert res_lw.shrinkage is True
    assert res_lw.shrinkage_intensity is not None and 0 <= res_lw.shrinkage_intensity <= 1
    sym = (res_lw.sigma + res_lw.sigma.T) / 2
    assert np.linalg.eigvalsh(sym).min() > -1e-9


def test_estimator_lookback_window():
    rng = np.random.default_rng(7)
    prices = pd.DataFrame(
        100 * np.exp(np.cumsum(rng.normal(0.0003, 0.01, size=(260, 3)), axis=0)),
        index=pd.date_range("2020-01-01", periods=260),
        columns=list("XYZ"),
    )
    res_all = estimate_from_prices(prices)
    res_last = estimate_from_prices(prices, lookback_days=130)
    assert res_all.n_obs == 259
    assert res_last.n_obs == 129
    assert res_last.lookback_days == 130


# ---------------------------------------------------------------------------
# optimizer — hand cases
# ---------------------------------------------------------------------------

def test_2asset_closed_form_no_cost_cvxpy():
    r = solve_cvxpy(inp2(cost=0.0, tau=0.0))
    assert r.status == "ok"
    assert r.weights == pytest.approx(W_STAR_NOCOST, abs=1e-6)
    assert r.expected_return == pytest.approx(RET_NOCOST, abs=1e-6)
    assert r.expected_variance == pytest.approx(VAR_NOCOST, abs=1e-6)
    assert r.objective == pytest.approx(OBJ_NOCOST, abs=1e-6)


def test_2asset_closed_form_no_cost_slsqp():
    r = solve_slsqp(inp2(cost=0.0, tau=0.0))
    assert r.weights == pytest.approx(W_STAR_NOCOST, abs=1e-5)
    assert r.objective == pytest.approx(OBJ_NOCOST, abs=1e-5)


def test_2asset_with_cost_hand_solved():
    r = solve_cvxpy(inp2(cost=100.0, tau=1.0))  # c=100 bps, w_old=[1,0]
    assert r.weights == pytest.approx(W_STAR_COST, abs=1e-6)
    assert r.objective == pytest.approx(OBJ_COST, abs=1e-6)
    assert r.trade.one_way_turnover == pytest.approx(TURNOVER_COST, abs=1e-6)
    assert r.trade.realized_cost == pytest.approx(REALIZED_COST_COST, abs=1e-9)
    assert r.trade.buys_notional == pytest.approx(0.375, abs=1e-9)
    assert r.trade.sells_notional == pytest.approx(0.375, abs=1e-9)


def test_zero_trade_when_at_optimum_and_costs_high():
    w_old = W_STAR_NOCOST
    r = solve_cvxpy(inp2(cost=100.0, tau=1000.0, w_old=w_old))
    assert r.weights == pytest.approx(w_old, abs=1e-6)
    assert r.trade.one_way_turnover == pytest.approx(0.0, abs=1e-9)
    assert r.trade.realized_cost == pytest.approx(0.0, abs=1e-9)


def test_zero_cost_tau_zero_matches_cost_free():
    # tau=0 with costs present must equal the cost-free optimum; the trades
    # still exist and still carry their actual cost (tau only gates the penalty
    # inside the objective, never the realized cost formula)
    r1 = solve_cvxpy(inp2(cost=100.0, tau=0.0))
    r2 = solve_cvxpy(inp2(cost=0.0, tau=0.0))
    assert r1.weights == pytest.approx(r2.weights, abs=1e-8)
    assert r1.objective == pytest.approx(r2.objective, abs=1e-8)
    # trades exist: |dw1| = 11/24, |dw2| = 11/24 -> cost = c * (11/12) * V
    assert r1.trade.realized_cost == pytest.approx(0.01 * 11 / 12, abs=1e-9)


def test_realized_cost_independent_of_tau():
    # formula check: realized cost = V * sum(c_i * |dw_i|), computed without tau
    dw = np.array([0.2, -0.1, 0.05, -0.15])
    tr = compute_trades(
        np.array([0.7, 0.1, 0.15, 0.05]), np.array([0.5, 0.2, 0.1, 0.2]),
        cost_bps=np.array([10.0, 20.0, 5.0, 50.0]), portfolio_value=100_000.0,
    )
    expected = 100_000.0 * (10 / 1e4 * 0.2 + 20 / 1e4 * 0.1 + 5 / 1e4 * 0.05 + 50 / 1e4 * 0.15)
    assert tr.realized_cost == pytest.approx(expected)
    assert tr.one_way_turnover == pytest.approx(0.5 * np.abs(dw).sum())

    # solver-level: at the unconstrained optimum, tau=0 vs tau=10 produce
    # essentially no trades, so realized costs are both ~0 (within solver noise)
    r0 = solve_cvxpy(inp2(cost=100.0, tau=0.0, w_old=W_STAR_NOCOST))
    r10 = solve_cvxpy(inp2(cost=100.0, tau=10.0, w_old=W_STAR_NOCOST))
    assert r0.weights == pytest.approx(r10.weights, abs=1e-8)
    assert r0.trade.realized_cost == pytest.approx(0.0, abs=1e-9)
    assert r10.trade.realized_cost == pytest.approx(0.0, abs=1e-9)


def test_turnover_constraint_binding():
    # unconstrained solution moves from [1,0] to [0.6,0.4] (0.5 turnover);
    # with turnover cap 0.2 the solution must satisfy 0.5*sum|dw| <= 0.2
    cap = 0.2
    r = solve_cvxpy(inp2(cost=10.0, tau=1.0, turnover_max=cap))
    assert r.trade.one_way_turnover <= cap + 1e-6
    assert r.trade.one_way_turnover == pytest.approx(cap, abs=1e-3)  # binding here
    r2 = solve_slsqp(inp2(cost=10.0, tau=1.0, turnover_max=cap))
    assert r2.weights == pytest.approx(r.weights, abs=1e-4)


def test_max_position_constraint():
    cap = 0.5
    r = solve_cvxpy(inp2(cost=0.0, tau=0.0, max_position=cap))
    assert (r.weights <= cap + 1e-8).all()
    assert r.weights.sum() == pytest.approx(1.0, abs=1e-6)
    assert r.weights[0] == pytest.approx(cap, abs=1e-3)  # first asset hits the cap


def test_weights_sum_and_long_only_both_solvers():
    for solver in (solve_cvxpy, solve_slsqp):
        r = solver(inp2(cost=10.0, tau=2.0, max_position=0.8))
        assert r.weights.sum() == pytest.approx(1.0, abs=1e-6)
        assert (r.weights >= -1e-8).all()
        assert (r.weights <= 1.0 + 1e-8).all()


# ---------------------------------------------------------------------------
# solver cross-check
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("seed", range(5))
def test_cvxpy_vs_slsqp_random_clean(seed):
    rng = np.random.default_rng(seed)
    n = 4
    A = rng.normal(size=(n, n))
    sigma = A @ A.T + np.diag(rng.uniform(0.02, 0.1, n))
    mu = rng.uniform(0.02, 0.15, n)
    w_old = np.abs(rng.normal(size=n)) + 0.05
    w_old = w_old / w_old.sum()
    inp = OptimizeInputs(
        mu=mu, sigma=sigma, w_old=w_old, gamma=float(rng.choice([1, 2, 5, 7, 10])),
        tau=float(rng.choice([0, 1, 2])), cost_bps=float(rng.choice([5, 10, 20, 30, 50])),
        labels=[f"A{i}" for i in range(n)],
    )
    cc = cross_check(inp, tol=1e-5, objective_tol=1e-4)
    assert cc["ok"], cc


@pytest.mark.parametrize("seed", range(3))
def test_cvxpy_vs_slsqp_random_with_constraints(seed):
    rng = np.random.default_rng(100 + seed)
    n = 4
    A = rng.normal(size=(n, n))
    sigma = A @ A.T + np.diag(rng.uniform(0.02, 0.1, n))
    mu = rng.uniform(0.02, 0.15, n)
    w_old = np.abs(rng.normal(size=n)) + 0.05
    w_old = w_old / w_old.sum()
    inp = OptimizeInputs(
        mu=mu, sigma=sigma, w_old=w_old, gamma=2.0, tau=1.0,
        cost_bps=20.0, max_position=0.6, turnover_max=0.3,
        labels=[f"A{i}" for i in range(n)],
    )
    cc = cross_check(inp, tol=5e-4, objective_tol=5e-3)
    assert cc["ok"], cc


def test_cvxpy_vs_slsqp_hand_case_tight():
    cc = cross_check(inp2(cost=100.0, tau=1.0), tol=1e-6, objective_tol=1e-5)
    assert cc["ok"], cc


# ---------------------------------------------------------------------------
# cash treatment
# ---------------------------------------------------------------------------

def test_cash_mode_include_forces_cash_when_position_capped():
    # 3 risky assets capped at 0.3 each -> risky sum <= 0.9, cash >= 0.1
    mu = np.array([0.10, 0.12, 0.09])
    A = np.array([[0.05, 0.01, 0.01], [0.01, 0.06, 0.02], [0.01, 0.02, 0.04]])
    sigma = A @ A.T + np.diag([0.02, 0.02, 0.02])
    w_old = np.array([0.3, 0.3, 0.3])
    inp = OptimizeInputs(
        mu=mu, sigma=sigma, w_old=w_old, gamma=2.0, tau=0.0,
        cost_bps=10.0, max_position=0.3, cash_mode="include",
        labels=["A", "B", "C"],
    )
    r = solve_cvxpy(inp)
    assert r.weights.shape == (4,)
    risky, cash = r.weights[:3], r.weights[3]
    assert risky.sum() == pytest.approx(0.9, abs=1e-6)
    assert cash == pytest.approx(0.1, abs=1e-6)
    assert (risky <= 0.3 + 1e-8).all()
    assert r.weights.sum() == pytest.approx(1.0, abs=1e-6)
    assert r.trade.legs[3].asset == "CASH"
    assert r.trade.buys_notional == pytest.approx(r.trade.sells_notional, abs=1e-9)
    r2 = solve_slsqp(inp)
    assert r2.weights == pytest.approx(r.weights, abs=1e-4)


def test_cash_mode_separate_keeps_risky_sum_one():
    inp = OptimizeInputs(
        mu=np.array([0.10, 0.12]), sigma=SIG2, w_old=np.array([0.4, 0.6]),
        gamma=2.0, tau=0.0, cost_bps=10.0, cash_mode="separate", labels=["A", "B"],
    )
    r = solve_cvxpy(inp)
    assert r.weights.shape == (2,)
    assert r.weights.sum() == pytest.approx(1.0, abs=1e-6)


# ---------------------------------------------------------------------------
# trades — hand derivation (3 assets)
# ---------------------------------------------------------------------------

def test_hand_trade_derivation_3asset():
    w = np.array([0.5, 0.3, 0.2])
    w_old = np.array([0.6, 0.1, 0.3])
    # dw = [-0.10, +0.20, -0.10]; sum dw = 0
    tr = compute_trades(w, w_old, cost_bps=10.0, portfolio_value=50_000.0,
                        labels=["SPY", "QQQ", "IWM"])
    assert tr.one_way_turnover == pytest.approx(0.5 * (0.10 + 0.20 + 0.10))
    assert tr.buys_notional == pytest.approx(50_000.0 * 0.20)
    assert tr.sells_notional == pytest.approx(50_000.0 * 0.20)
    assert tr.realized_cost == pytest.approx(50_000.0 * 0.001 * (0.10 + 0.20 + 0.10))
    assert tr.net_cash_change == pytest.approx(-tr.realized_cost)
    assert [leg.direction for leg in tr.legs] == ["sell", "buy", "sell"]
    assert tr.cash_after is None  # cash_before not provided


def test_trades_cash_flow_with_cash_before():
    tr = compute_trades(np.array([0.6, 0.4]), np.array([1.0, 0.0]), cost_bps=100.0,
                        portfolio_value=100_000.0, cash_before=10_000.0)
    # asset1 sold (1.0 -> 0.6, notional 40,000), asset2 bought (0 -> 0.4, 40,000)
    # |dw| sum = 0.8 -> cost = 100,000 * 0.01 * 0.8 = 800
    assert tr.buys_notional == pytest.approx(40_000.0)
    assert tr.sells_notional == pytest.approx(40_000.0)
    assert tr.realized_cost == pytest.approx(800.0)
    assert tr.net_cash_change == pytest.approx(-800.0)
    assert tr.cash_after == pytest.approx(10_000.0 - 800.0)  # buys financed by sells


# ---------------------------------------------------------------------------
# market data
# ---------------------------------------------------------------------------

def test_market_data_loader_real_history():
    prices, report = load_market_prices()
    assert list(prices.columns) == sorted(["SPY", "QQQ", "IWM", "EFA", "GLD", "AGG"])
    assert prices.shape[1] == 6
    assert report.common_rows == prices.shape[0] > 2500
    assert (prices.to_numpy() > 0).all()
    assert prices.isna().sum().sum() == 0
    assert sum(report.missing_per_ticker.values()) == 0


def test_market_data_loader_slicing():
    prices, report = load_market_prices(start="2023-01-01", end="2025-12-31")
    assert prices.index.min() >= pd.Timestamp("2023-01-01")
    assert prices.index.max() <= pd.Timestamp("2025-12-31")
    assert prices.shape[0] >= 700  # ~3 years of trading days


def test_market_data_validation_errors():
    bad = pd.DataFrame(
        {"A": [100.0, 101.0, 102.0], "B": [50.0, 49.0, 48.0]},
        index=pd.date_range("2020-01-01", periods=3),
    )
    with pytest.raises(MarketDataError, match="at least 60 observations"):
        validate_prices(bad)

    neg = pd.DataFrame(
        {"A": list(range(100, 170)), "B": [50.0 + i * 1.0 if i != 10 else -1.0 for i in range(70)]},
        index=pd.date_range("2020-01-01", periods=70, freq="B"),
    )
    with pytest.raises(MarketDataError, match="strictly positive"):
        validate_prices(neg)


def test_market_data_opt_in_forward_fill(tmp_path):
    # two tickers over 70 business days; B has a 2-day NaN gap -> ffill_max_gap=5 fills it
    idx = pd.date_range("2020-01-01", periods=70, freq="B")
    a = pd.Series(np.arange(100.0, 100.0 + 70.0), index=idx)
    b = a.copy()
    b.iloc[30:32] = np.nan
    for name, s in (("A", a), ("B", b)):
        pd.DataFrame({"Date": s.index.strftime("%Y-%m-%d"), "Close": s.to_numpy()}).to_csv(
            tmp_path / f"{name}.csv", index=False
        )
    prices, report = load_market_prices(tickers=["A", "B"], source_dir=tmp_path, ffill_max_gap=5)
    assert prices.isna().sum().sum() == 0
    assert report.filled_cells["B"] == 2
    assert report.common_rows == 70
    # un-fillable gap (6 days > max 5) leaves NaN and gets flagged
    c = a.copy()
    c.iloc[30:36] = np.nan
    pd.DataFrame({"Date": c.index.strftime("%Y-%m-%d"), "Close": c.to_numpy()}).to_csv(
        tmp_path / "C.csv", index=False
    )
    prices2, report2 = load_market_prices(tickers=["A", "C"], source_dir=tmp_path, ffill_max_gap=5)
    assert any("un-fillable gap" in n for n in report2.notes)
    assert prices2.shape[0] < 70  # gap rows dropped by inner join


def test_engine_on_real_market_data_smoke():
    # integration: estimate on the last 3 years of real data and rebalance
    # from equal weight at the confirmed config values
    prices, _ = load_market_prices(start="2023-01-01", end="2025-12-31")
    est = estimate_from_prices(prices, shrink=True)
    assert est.mu.shape == (6,)
    assert est.sigma.shape == (6, 6)
    w_old = np.full(6, 1 / 6)
    inp = OptimizeInputs(
        mu=est.mu, sigma=est.sigma, w_old=w_old, gamma=2.0, tau=1.0,
        cost_bps=10.0, labels=list(prices.columns),
    )
    r = solve_cvxpy(inp)
    assert r.status == "ok"
    assert r.weights.sum() == pytest.approx(1.0, abs=1e-6)
    assert (r.weights >= -1e-8).all()
    assert r.expected_volatility > 0
    cc = cross_check(inp, tol=5e-4, objective_tol=5e-3)
    assert cc["ok"], cc
