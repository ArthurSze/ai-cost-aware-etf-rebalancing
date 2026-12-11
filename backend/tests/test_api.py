"""API tests for the Stage B backend foundation."""
from __future__ import annotations

import io

import pytest
from fastapi.testclient import TestClient

from backend.app.main import app

client = TestClient(app)

VALID_PORTFOLIO = {
    "tickers": ["SPY", "QQQ", "IWM", "EFA", "GLD", "AGG"],
    "weights": [1 / 6, 1 / 6, 1 / 6, 1 / 6, 1 / 6, 1 / 6],
    "initial_capital": 100000,
    "available_cash": 10000,
    "start_date": "2023-01-02",
    "end_date": "2025-11-28",
    "rebalance_frequency": "quarterly",
}


def _small_csv() -> bytes:
    return (
        "Date,AAA,BBB\n"
        "2024-01-02,100,50\n"
        "2024-01-03,101,51\n"
        "2024-01-04,102,50.5\n"
        "2024-01-05,103,52\n"
    ).encode()


# --------------------------------------------------------------- system
def test_health():
    res = client.get("/api/health")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "ok"
    assert body["data"]["status"] == "healthy"


def test_meta():
    res = client.get("/api/meta")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "ok"
    assert body["data"]["engine_status"]["optimize"] == "ready"
    assert body["data"]["engine_status"]["backtest"] == "ready"
    assert body["data"]["engine_status"]["compare"] == "ready"
    assert body["data"]["app"]["stage"] == "C3"
    assert len(body["data"]["disclosures"]) >= 4


# ------------------------------------------------------------ validation
def test_portfolio_validate_valid():
    res = client.post("/api/portfolio/validate", json=VALID_PORTFOLIO)
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "ok"
    assert body["data"]["valid"] is True
    assert body["data"]["errors"] == []


def test_portfolio_validate_weight_sum():
    payload = dict(VALID_PORTFOLIO)
    payload["weights"] = [0.5, 0.5, 0.5, 0.5, 0.5, 0.5]  # sums to 3.0
    res = client.post("/api/portfolio/validate", json=payload)
    assert res.status_code == 200
    body = res.json()
    assert body["data"]["valid"] is False
    assert any("sum to 1.0" in e for e in body["data"]["errors"])


def test_portfolio_validate_duplicate_tickers():
    payload = dict(VALID_PORTFOLIO)
    payload["tickers"] = ["SPY", "SPY", "QQQ", "IWM", "EFA", "GLD"]
    payload["weights"] = [1 / 6, 1 / 6, 1 / 6, 1 / 6, 1 / 6, 1 / 6]
    res = client.post("/api/portfolio/validate", json=payload)
    body = res.json()
    assert body["data"]["valid"] is False
    assert any("duplicates" in e for e in body["data"]["errors"])


def test_portfolio_validate_bad_frequency():
    payload = dict(VALID_PORTFOLIO)
    payload["rebalance_frequency"] = "hourly"
    res = client.post("/api/portfolio/validate", json=payload)
    assert res.status_code == 422  # pydantic rejects before service


def test_portfolio_validate_negative_cash():
    payload = dict(VALID_PORTFOLIO)
    payload["available_cash"] = -5
    res = client.post("/api/portfolio/validate", json=payload)
    assert res.status_code == 422


# ---------------------------------------------------------------- sample
def test_data_sample():
    res = client.get("/api/data/sample")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "ok"
    data = body["data"]
    assert data["is_sample"] is True
    assert "ILLUSTRATIVE SAMPLE DATA" in data["label"]
    assert len(data["tickers"]) >= 5
    assert len(data["chart"]["dates"]) == len(data["chart"]["equal_weight_cumulative"])


# ---------------------------------------------------------------- upload
def test_data_upload_valid():
    res = client.post(
        "/api/data/upload",
        files={"file": ("prices.csv", io.BytesIO(_small_csv()), "text/csv")},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "ok"
    assert body["data"]["tickers"] == ["AAA", "BBB"]
    assert body["data"]["rows"] == 4


def test_data_upload_missing_date_column():
    bad = "AAA,BBB\n100,50\n101,51\n"
    res = client.post(
        "/api/data/upload",
        files={"file": ("bad.csv", io.BytesIO(bad.encode()), "text/csv")},
    )
    assert res.status_code == 400
    assert res.json()["error"]["code"] == "MISSING_DATE_COLUMN"


def test_data_upload_bad_extension():
    res = client.post(
        "/api/data/upload",
        files={"file": ("prices.txt", io.BytesIO(b"abc"), "text/plain")},
    )
    assert res.status_code == 400
    assert res.json()["error"]["code"] == "UNSUPPORTED_TYPE"


def test_data_upload_invalid_dates():
    bad = "Date,AAA,BBB\nnot-a-date,100,50\n2024-01-03,101,51\n"
    res = client.post(
        "/api/data/upload",
        files={"file": ("bad.csv", io.BytesIO(bad.encode()), "text/csv")},
    )
    assert res.status_code == 400
    assert res.json()["error"]["code"] == "INVALID_DATES"


# ------------------------------------------------ engine endpoints (C3)
REAL_TICKERS = ["SPY", "QQQ", "IWM", "EFA", "GLD", "AGG"]


def test_optimize_real_computation():
    res = client.post("/api/optimize", json={
        "tickers": REAL_TICKERS, "gamma": 2.0, "tau": 1.0, "cost_bps": 10.0,
        "portfolio_value": 1000000.0, "shrink": True,
    })
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "ok"
    data = body["data"]
    assert abs(sum(data["weights"].values()) - 1.0) < 1e-8
    assert all(v >= 0 for v in data["weights"].values())
    assert data["solver"] in ("CLARABEL", "OSQP", "SCS")
    assert data["trade"]["realized_cost"] >= 0
    assert len(data["disclosures"]) >= 4


def test_backtest_real_computation():
    res = client.post("/api/backtest", json={
        "tickers": REAL_TICKERS, "strategy": "cost_aware",
        "initial_capital": 1000000.0, "cost_bps": 10.0, "gamma": 2.0, "tau": 1.0,
    })
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "ok"
    data = body["data"]
    assert data["n_periods"] >= 20
    assert len(data["signals"]) == data["n_periods"]
    assert len(data["executions"]) == data["n_periods"]
    assert data["executions"][0] > data["signals"][0]
    assert set(("annualized_return", "annualized_volatility", "sharpe", "max_drawdown",
                "cumulative_return", "final_value")) <= set(data["metrics_net"])
    assert len(data["daily"]["dates"]) == len(data["daily"]["net"]) == len(data["daily"]["gross"])


def test_compare_real_computation():
    res = client.post("/api/compare", json={
        "tickers": REAL_TICKERS, "include_sensitivity": False,
    })
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "ok"
    assert set(("cost_aware", "cost_free", "equal_weight", "buy_hold")) <= set(body["data"]["strategies"])
    for s in body["data"]["strategies"].values():
        assert s["metrics_net"]["final_value"] > 0
    assert body["data"]["sensitivity"] is None


def test_explain_demo():
    res = client.post("/api/explain", json={"topic": "costs"})
    assert res.json()["status"] == "demo"
    assert res.json()["data"]["is_demo"] is True


# ---------------------------------------------------------------- report
def test_report_html():
    res = client.get("/api/report")
    assert res.status_code == 200
    assert "DEMO REPORT" in res.text
    assert "ILLUSTRATIVE SAMPLE DATA" in res.text


def test_report_csv():
    res = client.get("/api/report/csv")
    assert res.status_code == 200
    assert "SYNTHETIC SAMPLE DATA" in res.text


# ---------------------------------------------------------------- frontend
def test_index_served():
    res = client.get("/")
    assert res.status_code == 200
    assert 'id="app"' in res.text


def test_static_assets_served():
    for path in ("/assets/css/main.css", "/assets/vendor/vue.global.prod.js", "/assets/vendor/echarts.min.js"):
        res = client.get(path)
        assert res.status_code == 200, path
