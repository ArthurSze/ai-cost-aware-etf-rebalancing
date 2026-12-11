"""Report generation endpoint.

Stage B provides a clearly-labelled demonstration HTML report built from the
synthetic sample data with Jinja2, plus a CSV export of the sample prices.
The real report generator (full financial analysis report) arrives with the
engine in a later stage.
"""
from __future__ import annotations

import io

import pandas as pd
from fastapi import APIRouter
from fastapi.responses import HTMLResponse, StreamingResponse

from backend.app.core.config import APP_NAME, APP_VERSION, SAMPLE_DIR, SAMPLE_TICKERS, TEMPLATES_DIR
from backend.app.core.errors import APIError
from backend.app.services import demo_data
from backend.app.services.data_service import get_sample_summary

router = APIRouter(tags=["reports"])


def _render_demo_report() -> str:
    from jinja2 import Environment, FileSystemLoader

    env = Environment(loader=FileSystemLoader(str(TEMPLATES_DIR)))
    template = env.get_template("report_demo.html")
    summary = get_sample_summary()
    allocations = summary["allocations"]
    metrics = summary["metrics"]

    rows = [
        {
            "ticker": tk,
            "current": allocations["current"][tk],
            "target": allocations["target"][tk],
            "drift": allocations["drift"][tk],
        }
        for tk in summary["tickers"]
    ]

    return template.render(
        app_name=APP_NAME,
        version=APP_VERSION,
        sample_label=summary["label"],
        start_date=summary["start_date"],
        end_date=summary["end_date"],
        rows_count=summary["rows"],
        tickers=summary["tickers"],
        total_value=summary["total_value"],
        annualized_return=metrics["annualized_return"],
        annualized_volatility=metrics["annualized_volatility"],
        sharpe_ratio=metrics["sharpe_ratio"],
        max_drawdown=metrics["max_drawdown"],
        turnover_to_target=allocations["turnover_to_target"],
        indicative_cost=allocations["indicative_cost"],
        indicative_cost_rate_bps=allocations["indicative_cost_rate_bps"],
        allocation_rows=rows,
        is_demo=True,
    )


@router.get("/api/report", response_class=HTMLResponse)
def report_html() -> HTMLResponse:
    html = _render_demo_report()
    return HTMLResponse(content=html)


@router.get("/api/report/csv")
def report_csv() -> StreamingResponse:
    """Export the sample price matrix as CSV (labelled demo export)."""
    frames: list[pd.DataFrame] = []
    demo_data.ensure_sample_data()
    for tk in SAMPLE_TICKERS:
        path = SAMPLE_DIR / f"{tk}.csv"
        if not path.exists():
            continue
        df = pd.read_csv(path)
        df = df[["Date", tk]]
        frames.append(df.set_index("Date"))
    if not frames:
        raise APIError("Sample data not available for CSV export.", code="SAMPLE_MISSING")
    merged = pd.concat(frames, axis=1).sort_index().reset_index()
    merged.insert(0, "note", "SYNTHETIC SAMPLE DATA — UI TESTING ONLY, NOT REAL MARKET DATA")
    buf = io.StringIO()
    merged.to_csv(buf, index=False)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=etf_rebalance_sample_export.csv"},
    )
