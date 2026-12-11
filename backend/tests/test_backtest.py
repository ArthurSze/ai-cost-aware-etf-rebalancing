"""C2 backtest tests (reviewed): signal/execution timing, no look-ahead,
holdings, cash flows, cost deduction at execution, benchmark alignment,
historical Sharpe, and baseline-consistent drawdown."""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from backend.app.services.backtest import (
    BacktestConfig,
    BacktestError,
    compute_metrics,
    design_window,
    rebalance_dates,
    schedule_dates,
    run_backtest,
    run_comparison,
)
from backend.app.services.market_data import load_market_prices

N_ANNUAL = 252


def flat_prices(days=4 * N_ANNUAL, n_assets=3, start="2018-01-01") -> pd.DataFrame:
    idx = pd.bdate_range(start, periods=days)
    return pd.DataFrame(100.0, index=idx, columns=[chr(ord("A") + i) for i in range(n_assets)])


def real_prices_small() -> pd.DataFrame:
    prices, _ = load_market_prices(end="2020-12-31")
    return prices


# ---------------------------------------------------------------------------
# schedule & design window (timing)
# ---------------------------------------------------------------------------

def test_rebalance_dates_are_quarter_ends():
    idx = pd.bdate_range("2019-01-01", periods=2 * N_ANNUAL)
    first = idx[0]
    dates = rebalance_dates(idx, first)
    assert len(dates) == 8  # 2019-Q1 .. 2020-Q4
    for d in dates:
        y, q = d.year, d.quarter
        q_dates = idx[(idx.year == y) & (idx.quarter == q)]
        assert d == q_dates[-1]
    assert dates == sorted(dates)
    assert len(set(dates)) == len(dates)


def test_rebalance_dates_respects_window_and_end():
    idx = pd.bdate_range("2019-01-01", periods=2 * N_ANNUAL)
    first = idx[63]
    dates = rebalance_dates(idx, first, end=pd.Timestamp("2020-06-30"))
    assert all(d >= first for d in dates)
    assert all(d <= pd.Timestamp("2020-06-30") for d in dates)
    assert not any(d.year == 2020 and d.quarter > 2 for d in dates)


def test_schedule_signal_execution_dates():
    # execution is the next trading day strictly after the signal; a signal is
    # dropped when no next trading day exists (or it is beyond `end`)
    idx = pd.bdate_range("2019-01-01", periods=2 * N_ANNUAL)
    signals, executions = schedule_dates(idx, idx[0])
    assert len(signals) == len(executions)
    for s, x in zip(signals, executions):
        pos = idx.get_loc(s)
        assert idx[pos + 1] == x          # strictly the next trading day
        assert s < x                      # never same-close execution
    assert signals[-1] < idx[-1]          # last signal must have an execution day
    # with an `end` cut, signals whose execution would land after `end` are dropped
    sig2, ex2 = schedule_dates(idx, idx[0], end=pd.Timestamp("2019-12-31"))
    assert all(x <= pd.Timestamp("2019-12-31") for x in ex2)
    assert len(sig2) < len(signals)


def test_design_window_uses_only_past_data():
    prices = flat_prices()
    t = prices.index[200]
    win = design_window(prices, t, 63)
    assert len(win) == 63
    assert win.index.max() == t          # no future date
    assert (win.index <= t).all()


def test_design_window_raises_when_insufficient():
    prices = flat_prices(days=80)
    t = prices.index[40]
    with pytest.raises(BacktestError, match="insufficient history"):
        design_window(prices, t, 63)


# ---------------------------------------------------------------------------
# no look-ahead & signal/execution separation in a full backtest
# ---------------------------------------------------------------------------

def test_backtest_design_windows_never_use_future():
    prices = real_prices_small()
    cfg = BacktestConfig(prices=prices, strategy="cost_aware", design_window_days=63)
    res = run_backtest(cfg)
    for p in res.periods:
        win = design_window(prices, p.rebalance_date, 63)
        assert win.index.max() == p.rebalance_date   # signal data ends <= t
        assert p.design_n_obs == 63 - 1
    # evaluation series starts at the first signal date (V0 baseline)
    assert res.net_value.index[0] == res.rebalance_dates[0]
    assert res.net_value.index.is_monotonic_increasing
    assert res.net_value.index.has_duplicates is False


def test_execution_strictly_after_signal_and_costs_at_execution():
    prices = real_prices_small()
    cfg = BacktestConfig(prices=prices, strategy="cost_aware", design_window_days=63)
    res = run_backtest(cfg)
    for p in res.periods:
        pos = prices.index.get_loc(p.rebalance_date)
        assert prices.index[pos + 1] == p.execution_date  # next trading day
        assert p.execution_date > p.rebalance_date         # strictly after
        # costs are deducted AT EXECUTION, not at the signal
        assert res.net_value.loc[p.execution_date] == pytest.approx(p.value_post, abs=1e-6)
        assert p.value_post == pytest.approx(p.value_pre - p.cost, abs=1e-6)


# ---------------------------------------------------------------------------
# holdings & cost-deduction timing
# ---------------------------------------------------------------------------

def test_post_cost_holdings_and_timing():
    prices = real_prices_small()
    for strategy in ("cost_aware", "equal_weight", "buy_hold"):
        cfg = BacktestConfig(prices=prices, strategy=strategy, design_window_days=63)
        res = run_backtest(cfg)
        for p in res.periods:
            assert abs(sum(p.weights_post.values()) - 1.0) < 1e-8
            assert all(v >= -1e-9 for v in p.weights_post.values())
            # net value at the EXECUTION date equals the post-cost value
            assert res.net_value.loc[p.execution_date] == pytest.approx(p.value_post, abs=1e-6)
            assert p.value_post == pytest.approx(p.value_pre - p.cost, abs=1e-6)


def test_flat_prices_cost_deduction_timing():
    # flat prices + equal-weight: the one-time establishment drop happens
    # exactly at the first EXECUTION date; gross stays at V0 throughout
    prices = flat_prices()
    cfg = BacktestConfig(prices=prices, strategy="equal_weight", initial_capital=1_000_000.0,
                         cost_bps=10.0, design_window_days=63)
    res = run_backtest(cfg)
    assert res.establishment_cost == pytest.approx(1_000_000.0 * 0.001)   # c * V0
    first_sig = res.rebalance_dates[0]
    first_exec = res.execution_dates[0]
    # baseline at the first signal; cash (V0) until the first execution
    assert res.net_value.iloc[0] == pytest.approx(1_000_000.0, abs=1e-6)
    assert res.net_value.loc[first_sig] == pytest.approx(1_000_000.0, abs=1e-6)
    seg = res.net_value.loc[first_sig:first_exec]
    assert np.allclose(seg.iloc[:-1].to_numpy(), 1_000_000.0, atol=1e-6)   # no drop before exec
    assert res.net_value.loc[first_exec] == pytest.approx(999_000.0, abs=1e-6)
    assert np.allclose(res.net_value.loc[first_exec:].to_numpy(), 999_000.0, atol=1e-6)
    assert np.allclose(res.gross_value.to_numpy(), 1_000_000.0, atol=1e-6)
    assert res.cumulative_costs == pytest.approx(1_000.0, abs=1e-6)
    assert res.cumulative_costs_pct == pytest.approx(0.001, abs=1e-9)


def test_buy_hold_no_trades_after_establishment():
    prices = real_prices_small()
    cfg = BacktestConfig(prices=prices, strategy="buy_hold", design_window_days=63)
    res = run_backtest(cfg)
    for p in res.periods[1:]:
        assert p.cost == pytest.approx(0.0, abs=1e-9)
        assert p.turnover == pytest.approx(0.0, abs=1e-12)
        for k in p.weights_pre:
            assert p.weights_post[k] == pytest.approx(p.weights_pre[k], abs=1e-9)


def test_equal_weight_rebalances_to_one_over_n():
    prices = real_prices_small()
    cfg = BacktestConfig(prices=prices, strategy="equal_weight", design_window_days=63)
    res = run_backtest(cfg)
    n = prices.shape[1]
    for p in res.periods:
        for k in p.weights_post:
            assert p.weights_post[k] == pytest.approx(1.0 / n, abs=1e-8)


# ---------------------------------------------------------------------------
# benchmark alignment & zero-cost consistency
# ---------------------------------------------------------------------------

def test_benchmark_alignment_identical_dates_capital():
    prices = real_prices_small()
    base = BacktestConfig(prices=prices, initial_capital=777_000.0, cost_bps=10.0,
                          design_window_days=63)
    results = run_comparison(base)
    assert set(results) == {"cost_aware", "cost_free", "equal_weight", "buy_hold"}
    dates = results["cost_aware"].rebalance_dates
    exes = results["cost_aware"].execution_dates
    for s, r in results.items():
        assert r.rebalance_dates == dates                       # identical signal dates
        assert r.execution_dates == exes                        # identical execution dates
        assert r.config.initial_capital == 777_000.0
        assert r.config.prices is prices
        assert r.net_value.index[0] == dates[0]                 # identical evaluation start
        assert r.net_value.index[-1] <= prices.index[-1]


def test_zero_cost_net_equals_gross():
    prices = real_prices_small()
    cfg = BacktestConfig(prices=prices, strategy="cost_aware", cost_bps=0.0,
                         design_window_days=63)
    res = run_backtest(cfg)
    assert np.allclose(res.net_value.to_numpy(), res.gross_value.to_numpy(), atol=1e-6)
    assert res.metrics_net == res.metrics_gross


# ---------------------------------------------------------------------------
# establishment cost & metrics (baseline-consistent)
# ---------------------------------------------------------------------------

def test_establishment_cost_uniform_rate():
    prices = real_prices_small()
    cfg = BacktestConfig(prices=prices, strategy="equal_weight", initial_capital=500_000.0,
                         cost_bps=20.0, design_window_days=63)
    res = run_backtest(cfg)
    assert res.establishment_cost == pytest.approx(500_000.0 * 20 / 1e4, abs=1e-6)


def test_drawdown_includes_establishment_cost():
    # flat prices: max drawdown equals the establishment cost drop (-0.1%),
    # which is only visible because the equity curve includes the V0 baseline
    prices = flat_prices()
    cfg = BacktestConfig(prices=prices, strategy="equal_weight", initial_capital=1_000_000.0,
                         cost_bps=10.0, design_window_days=63)
    res = run_backtest(cfg)
    assert res.metrics_net["max_drawdown"] == pytest.approx(-0.001, abs=1e-6)
    assert res.metrics_gross["max_drawdown"] == pytest.approx(0.0, abs=1e-12)


def test_compute_metrics_historical_sharpe():
    # conventional historical Sharpe: sqrt(252) * mean(daily excess) /
    # std(daily excess), daily excess = r - rf/252. Verified on a known series.
    idx = pd.bdate_range("2020-01-01", periods=100)
    v = pd.Series(1.0 + np.arange(100) * 0.001, index=idx)  # +0.1% per day
    m = compute_metrics(v, initial_capital=1.0, rf=0.0)
    r = v.pct_change().dropna()
    exp_vol = float(r.std(ddof=1) * np.sqrt(252.0))
    exp_sharpe = float(r.mean() * 252.0 / exp_vol)
    # engine rounds metrics to 6 decimals
    assert m["annualized_volatility"] == pytest.approx(exp_vol, abs=1e-6)
    assert m["sharpe"] == pytest.approx(exp_sharpe, abs=1e-6)
    # rf convention: daily excess = r - rf/252
    m2 = compute_metrics(v, initial_capital=1.0, rf=0.02)
    e = r - 0.02 / 252.0
    assert m2["sharpe"] == pytest.approx(float(e.mean() * 252.0 / (e.std(ddof=1) * np.sqrt(252.0))),
                                          abs=1e-6)


def test_metrics_hand_calculated_flat_prices():
    # Hand-calculated on flat prices (V0 = 1,000,000, cost = 0.1% of V0):
    # the equity curve is [V0 at the first signal] + [V0-c at the first
    # execution] + flat at V0-c. Returns are exactly one -0.001 and zeros.
    prices = flat_prices()
    cfg = BacktestConfig(prices=prices, strategy="equal_weight", initial_capital=1_000_000.0,
                         cost_bps=10.0, design_window_days=63)
    res = run_backtest(cfg)
    v = res.net_value.to_numpy(dtype=float)
    n = len(v)
    n_r = n - 1
    mean_r = -0.001 / n_r
    std_r = np.sqrt(((-0.001 - mean_r) ** 2 + (n_r - 1) * mean_r ** 2) / (n_r - 1))
    exp_vol = std_r * np.sqrt(252.0)
    exp_sharpe = mean_r * 252.0 / exp_vol
    m = res.metrics_net
    assert m["cumulative_return"] == pytest.approx(-0.001, abs=1e-6)
    assert m["annualized_return"] == pytest.approx(
        (v[-1] / 1_000_000.0) ** (252.0 / n) - 1.0, abs=1e-6)
    assert m["annualized_volatility"] == pytest.approx(exp_vol, abs=1e-6)
    assert m["sharpe"] == pytest.approx(exp_sharpe, abs=1e-6)
    assert m["max_drawdown"] == pytest.approx(-0.001, abs=1e-6)


# ---------------------------------------------------------------------------
# economic sanity: cost-aware trades less than cost-free
# ---------------------------------------------------------------------------

def test_cost_aware_trades_less_than_cost_free():
    # Asset A's drift alternates sign each quarter (+0.005%/day, -0.004%/day),
    # asset B is flat. The design window (one quarter) sees a clean sign, so the
    # cost-free optimizer flips all-in A <-> all-in B every quarter (high
    # turnover), while the cost-aware optimizer (50 bps, tau=1) judges the
    # 0.5%-one-way cost greater than the ~0.25%/quarter expected-benefit of
    # switching and holds (low turnover).
    q = 63
    n_q = 8
    blocks = []
    for k in range(n_q):
        blocks.append(np.full(q, 0.00005 if k % 2 == 0 else -0.00004))
    ret_a = np.concatenate(blocks)
    idx = pd.bdate_range("2018-01-01", periods=len(ret_a))
    prices = pd.DataFrame({
        "A": 100.0 * np.cumprod(1.0 + ret_a),
        "B": 100.0 * np.ones(len(ret_a)),
    }, index=idx)
    results = {}
    for strategy in ("cost_aware", "cost_free"):
        cfg = BacktestConfig(prices=prices, strategy=strategy, cost_bps=50.0,
                             gamma=2.0, tau=1.0, design_window_days=q)
        results[strategy] = run_backtest(cfg)
    ca, cf = results["cost_aware"], results["cost_free"]
    assert ca.total_turnover < cf.total_turnover
    assert ca.cumulative_costs < cf.cumulative_costs
    assert cf.total_turnover > 5.0  # chased the sign flips every quarter


def test_config_validation():
    prices = flat_prices()
    with pytest.raises(BacktestError, match="unknown strategy"):
        run_backtest(BacktestConfig(prices=prices, strategy="nope"))
    with pytest.raises(BacktestError, match="design_window_days"):
        run_backtest(BacktestConfig(prices=prices, strategy="equal_weight", design_window_days=10))
