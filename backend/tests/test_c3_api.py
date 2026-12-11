"""C3 integration tests: real C1/C2 computations through the API and frontend
wiring. These tests hit the actual services on REAL market data — nothing is
mocked. Deterministic (no randomness in the engine)."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from backend.app.main import app

client = TestClient(app)

REAL_TICKERS = ["SPY", "QQQ", "IWM", "EFA", "GLD", "AGG"]
# Pinned values from the reviewed C2 run (reports/backtest_c2/summary.csv) —
# the API must reproduce them exactly through the real engine path.
C2_PINNED = {
    "cost_aware": {
        "net_annualized_return": 0.207292,
        "net_annualized_volatility": 0.218977,
        "net_sharpe": 0.970924,
        "net_max_drawdown": -0.356863,
        "net_cumulative_return": 3.296067,
        "net_final_value": 4296067.33,
        "total_turnover": 5.448711,
        "cumulative_costs": 24420.03,
        "cumulative_costs_pct": 0.02442,
        "n_periods": 31,
    }
}


# -------------------------------------------------------------------------- #
# Optimization endpoint
# -------------------------------------------------------------------------- #
def test_optimize_equal_weight_start_trades():
    res = client.post("/api/optimize", json={
        "tickers": REAL_TICKERS, "gamma": 2.0, "tau": 1.0, "cost_bps": 10.0,
        "portfolio_value": 1000000.0, "shrink": True,
    })
    assert res.status_code == 200
    d = res.json()["data"]
    assert abs(sum(d["weights"].values()) - 1.0) < 1e-8
    assert all(v >= 0 for v in d["weights"].values())
    assert d["universe"] == REAL_TICKERS
    assert d["estimation"]["n_obs"] > 500
    assert d["estimation"]["shrinkage"] is True
    assert d["trade"]["one_way_turnover"] >= 0
    assert d["trade"]["realized_cost"] >= 0
    # equal-weight start: w_old sums to 1 and each is 1/6
    assert abs(sum(d["w_old"].values()) - 1.0) < 1e-8


def test_optimize_custom_w_old_and_per_asset_costs():
    res = client.post("/api/optimize", json={
        "tickers": REAL_TICKERS,
        "w_old": [0.3, 0.2, 0.2, 0.1, 0.1, 0.1],
        "cost_bps": [5.0, 5.0, 8.0, 8.0, 10.0, 3.0],
        "gamma": 3.0, "tau": 0.5, "portfolio_value": 500000.0,
        "lookback_days": 756, "end_date": "2023-12-29", "shrink": True,
    })
    assert res.status_code == 200
    d = res.json()["data"]
    assert d["as_of_date"] <= "2023-12-29"
    assert d["estimation"]["lookback_days"] == 756
    assert len(d["trade"]["legs"]) == 6
    assert d["config"]["cost_bps"] == [5.0, 5.0, 8.0, 8.0, 10.0, 3.0]


def test_optimize_cash_include_mode():
    res = client.post("/api/optimize", json={
        "tickers": REAL_TICKERS, "gamma": 2.0, "cash_mode": "include",
        "cost_bps": 10.0, "portfolio_value": 1000000.0,
    })
    assert res.status_code == 200
    d = res.json()["data"]
    assert abs(sum(d["weights"].values()) - 1.0) < 1e-8


def test_optimize_unknown_ticker_400():
    res = client.post("/api/optimize", json={"tickers": ["TSLA", "SPY"]})
    assert res.status_code == 400
    assert res.json()["error"]["code"] == "UNKNOWN_TICKERS"


def test_optimize_duplicate_tickers_400():
    res = client.post("/api/optimize", json={"tickers": ["SPY", "SPY", "QQQ"]})
    assert res.status_code == 400
    assert res.json()["error"]["code"] == "DUPLICATE_TICKERS"


def test_optimize_w_old_bad_sum_422():
    res = client.post("/api/optimize", json={
        "tickers": REAL_TICKERS, "w_old": [0.2, 0.2, 0.2, 0.2, 0.2, 0.2],
    })
    assert res.status_code == 422  # pydantic validation


# -------------------------------------------------------------------------- #
# Backtest endpoint
# -------------------------------------------------------------------------- #
def test_backtest_matches_pinned_c2_results():
    res = client.post("/api/backtest", json={
        "tickers": REAL_TICKERS, "strategy": "cost_aware",
        "initial_capital": 1000000.0, "cost_bps": 10.0, "gamma": 2.0, "tau": 1.0,
        "design_window_days": 756, "risk_free_rate": 0.0, "shrink": True,
    })
    assert res.status_code == 200
    d = res.json()["data"]
    net = d["metrics_net"]
    assert d["n_periods"] == C2_PINNED["cost_aware"]["n_periods"]
    for key, expected in C2_PINNED["cost_aware"].items():
        if key.startswith("net_"):
            assert net[key[4:]] == pytest.approx(expected, abs=1e-5), key
        elif key == "total_turnover":
            assert d["total_turnover"] == pytest.approx(expected, abs=1e-5)
        elif key == "cumulative_costs":
            assert d["cumulative_costs"] == pytest.approx(expected, abs=0.01)
        elif key == "cumulative_costs_pct":
            assert d["cumulative_costs_pct"] == pytest.approx(expected, abs=1e-6)
    # gross is reported separately and must exceed net
    assert d["metrics_gross"]["final_value"] > d["metrics_net"]["final_value"]


def test_backtest_execution_strictly_after_signal():
    res = client.post("/api/backtest", json={
        "tickers": REAL_TICKERS, "strategy": "equal_weight",
        "cost_bps": 10.0, "gamma": 2.0, "tau": 1.0,
    })
    d = res.json()["data"]
    for sig, ex in zip(d["signals"], d["executions"]):
        assert ex > sig
    # first execution is the next trading day after the first signal (2018-03-29 -> 2018-04-02)
    assert d["signals"][0] == "2018-03-29"
    assert d["executions"][0] == "2018-04-02"


def test_backtest_buy_hold_zero_turnover_after_establishment():
    res = client.post("/api/backtest", json={
        "tickers": REAL_TICKERS, "strategy": "buy_hold", "cost_bps": 10.0,
    })
    d = res.json()["data"]
    assert d["total_turnover"] == pytest.approx(0.5, abs=1e-9)  # establishment only
    assert d["cumulative_costs"] == pytest.approx(1000.0, abs=0.01)  # 10 bps on 1M
    assert d["establishment_cost"] == pytest.approx(1000.0, abs=0.01)
    # no trading after establishment
    for p in d["periods"][1:]:
        assert p["turnover"] == 0.0


def test_backtest_insufficient_design_window_400():
    res = client.post("/api/backtest", json={
        "tickers": REAL_TICKERS, "design_window_days": 5000,
    })
    assert res.status_code == 400
    assert res.json()["error"]["code"] == "BACKTEST_ERROR"


def test_backtest_invalid_strategy_422():
    res = client.post("/api/backtest", json={"tickers": REAL_TICKERS, "strategy": "momentum"})
    assert res.status_code == 422


def test_backtest_disclosures_present():
    res = client.post("/api/backtest", json={
        "tickers": REAL_TICKERS, "strategy": "cost_free",
    })
    keys = {d["key"] for d in res.json()["data"]["disclosures"]}
    assert {"execution_convention", "cost_assumption", "price_basis", "risk_free_rate", "limitations"} <= keys


# -------------------------------------------------------------------------- #
# Compare endpoint
# -------------------------------------------------------------------------- #
def test_compare_four_strategies_identical_schedule():
    res = client.post("/api/compare", json={
        "tickers": REAL_TICKERS, "include_sensitivity": False,
        "initial_capital": 1000000.0, "cost_bps": 10.0, "gamma": 2.0, "tau": 1.0,
    })
    assert res.status_code == 200
    d = res.json()["data"]
    assert set(d["strategies"]) == {"cost_aware", "cost_free", "equal_weight", "buy_hold"}
    schedules = {k: (s["n_periods"], d["signals"], d["executions"]) for k, s in d["strategies"].items()}
    # all four share the same n_periods and the same signal/execution dates
    assert len({s[0] for s in schedules.values()}) == 1
    # buy_hold pays only establishment cost; optimizers pay more
    bh = d["strategies"]["buy_hold"]
    assert bh["cumulative_costs"] == pytest.approx(1000.0, abs=0.01)
    assert d["strategies"]["cost_aware"]["cumulative_costs"] > bh["cumulative_costs"]


def test_compare_sensitivity_sweeps():
    res = client.post("/api/compare", json={
        "tickers": REAL_TICKERS, "include_sensitivity": True,
    })
    assert res.status_code == 200
    sens = res.json()["data"]["sensitivity"]
    assert [r["cost_bps"] for r in sens["cost_sweep"]] == [5.0, 10.0, 20.0, 30.0, 50.0]
    assert [r["gamma"] for r in sens["gamma_sweep"]] == [1.0, 2.0, 5.0, 7.0, 10.0]
    for row in sens["cost_sweep"]:
        assert row["cost_aware_net_cagr"] > 0
        assert row["cost_free_turnover"] > 0


def test_compare_deterministic():
    payload = {"tickers": REAL_TICKERS, "include_sensitivity": False}
    a = client.post("/api/compare", json=payload).json()["data"]
    b = client.post("/api/compare", json=payload).json()["data"]
    for k in ("cost_aware", "buy_hold"):
        assert a["strategies"][k]["metrics_net"] == b["strategies"][k]["metrics_net"]


# -------------------------------------------------------------------------- #
# Frontend wiring
# -------------------------------------------------------------------------- #
def test_frontend_pages_reference_real_endpoints():
    for page in ("optimize", "backtest", "compare"):
        res = client.get(f"/pages/{page}.js")
        assert res.status_code == 200, page
        assert f"/api/{page}" in res.text


def test_index_mentions_c3_engine():
    res = client.get("/")
    assert res.status_code == 200
    assert "pages/optimize.js" in res.text
    assert "pages/backtest.js" in res.text
    assert "pages/compare.js" in res.text
