"""C2 walk-forward analysis on REAL historical data (reproducible).

Usage:  .venv\\Scripts\\python.exe scripts/run_c2_analysis.py

Writes to reports/backtest_c2/:
  period_results.csv    per-period records for all four strategies
  daily_values.csv      daily net & gross portfolio value per strategy
  summary.csv           performance metrics (net & gross) per strategy
  sensitivity_cost.csv  cost sweep (5/10/20/30/50 bps) at gamma=2, tau=1
  sensitivity_gamma.csv gamma sweep (1/2/5/7/10) at cost=10 bps, tau=1
  run_meta.json         inputs, warm-up, establishment-cost conventions

This is an offline historical experiment - NOT investment advice and NOT
live performance. All inputs are documented for reproducibility.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend.app.services.backtest import (  # noqa: E402
    BacktestConfig,
    periods_to_frame,
    run_comparison,
    run_sensitivity,
    summary_frame,
)
from backend.app.services.market_data import load_market_prices  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "reports" / "backtest_c2"
TICKERS = ["SPY", "QQQ", "IWM", "EFA", "GLD", "AGG"]


def main() -> None:
    prices, align = load_market_prices()
    assert list(prices.columns) == sorted(TICKERS), "universe mismatch"

    base = BacktestConfig(
        prices=prices,
        initial_capital=1_000_000.0,
        cost_bps=10.0,
        gamma=2.0,
        tau=1.0,
        design_window_days=3 * 252,   # ~3 calendar years
        risk_free_rate=0.0,           # documented assumption
        shrink=True,
    )

    print("Running 4-strategy comparison (baseline gamma=2, cost=10bps, tau=1) ...")
    results = run_comparison(base)

    print("Running cost & gamma sensitivity sweeps ...")
    sens = run_sensitivity(base)  # costs [5,10,20,30,50], gammas [1,2,5,7,10]

    OUT_DIR.mkdir(parents=True, exist_ok=True)

    periods = pd.concat([periods_to_frame(r) for r in results.values()], ignore_index=True)
    periods.to_csv(OUT_DIR / "period_results.csv", index=False)

    daily_rows = []
    for strategy, r in results.items():
        frame = pd.DataFrame({
            "date": r.net_value.index.strftime("%Y-%m-%d"),
            "net": r.net_value.to_numpy(),
            "gross": r.gross_value.to_numpy(),
        })
        frame.insert(0, "strategy", strategy)
        daily_rows.append(frame)
    daily = pd.concat(daily_rows, ignore_index=True)
    daily.to_csv(OUT_DIR / "daily_values.csv", index=False)

    summary = summary_frame(results)
    summary.to_csv(OUT_DIR / "summary.csv", index=False)

    pd.DataFrame(sens["cost_sweep"]).to_csv(OUT_DIR / "sensitivity_cost.csv", index=False)
    pd.DataFrame(sens["gamma_sweep"]).to_csv(OUT_DIR / "sensitivity_gamma.csv", index=False)

    meta = {
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "inputs": {
            "universe": TICKERS,
            "prices": "data/market (real historical daily adjusted closes)",
            "price_dates": f"{prices.index.min().date()} .. {prices.index.max().date()}",
            "common_dates": int(prices.shape[0]),
            "initial_capital": 1_000_000.0,
            "design_window_days": base.design_window_days,
            "rebalance": "signal = last trading day of each calendar quarter; "
                         "execution = next trading day after the signal",
            "risk_free_rate": 0.0,
            "shrinkage": "Ledoit-Wolf",
        },
        "warm_up": {
            "note": "The first 3 years (2015-01-02 .. ~2018-Q1) are used ONLY as the "
                    "initial design window; evaluation starts at the first feasible "
                    "quarter-end signal.",
            "first_signal": str(results["cost_aware"].rebalance_dates[0].date()),
            "first_execution": str(results["cost_aware"].execution_dates[0].date()),
            "last_signal": str(results["cost_aware"].rebalance_dates[-1].date()),
            "last_execution": str(results["cost_aware"].execution_dates[-1].date()),
        },
        "timing": {
            "note": "At each signal date t (quarter-end, after close) mu/Sigma are "
                    "estimated using ONLY prices <= t and the target is chosen. "
                    "Execution happens on the next available trading day at that "
                    "day's closing price; transaction costs are deducted at "
                    "execution; post-cost holdings are marked at the execution "
                    "price; holding-period returns start after execution. The same "
                    "convention applies to all four strategies.",
            "execution_price_convention": "close of the execution date (next trading day after the signal)",
        },
        "establishment": {
            "note": "Each strategy establishes its own first target weights and pays "
                    "the establishment cost V0 * sum(c_i * w_i) (= c * V0 for uniform "
                    "cost) at the FIRST EXECUTION date. The net equity curve includes "
                    "the V0 baseline at the first signal date, so establishment cost "
                    "is reflected in cumulative return, CAGR and maximum drawdown.",
            "equal_weight_establishment_cost": round(results["equal_weight"].establishment_cost, 2),
        },
        "metrics": {
            "sharpe": "Historical Sharpe = sqrt(252) * mean(daily excess return) / "
                      "std(daily excess return, ddof=1); daily excess = daily simple "
                      "return - rf/252 (rf = 0 baseline).",
            "max_drawdown": "min(V / cummax(V) - 1) over the full equity curve "
                            "including the V0 baseline point.",
        },
        "cost_and_tau": {
            "note": "tau scales the cost penalty inside the optimizer objective only; "
                    "realized costs = V * sum(c_i * |dw_i|) are never scaled by tau.",
        },
        "files": {
            "period_results": "reports/backtest_c2/period_results.csv",
            "daily_values": "reports/backtest_c2/daily_values.csv",
            "summary": "reports/backtest_c2/summary.csv",
            "sensitivity_cost": "reports/backtest_c2/sensitivity_cost.csv",
            "sensitivity_gamma": "reports/backtest_c2/sensitivity_gamma.csv",
        },
    }
    (OUT_DIR / "run_meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")

    # console summary
    print("\n=== NET performance summary (gamma=2, cost=10bps, tau=1) ===")
    cols = ["strategy", "net_cumulative_return", "net_annualized_return",
            "net_annualized_volatility", "net_sharpe", "net_max_drawdown",
            "total_turnover", "cumulative_costs_pct"]
    print(summary[cols].to_string(index=False, float_format=lambda x: f"{x:.4f}"))
    print("\nCost sensitivity (net, cost_aware / cost_free):")
    print(pd.DataFrame(sens["cost_sweep"]).to_string(index=False, float_format=lambda x: f"{x:.4f}"))
    print("\nGamma sensitivity (net, cost_aware / cost_free):")
    print(pd.DataFrame(sens["gamma_sweep"]).to_string(index=False, float_format=lambda x: f"{x:.4f}"))
    print(f"\nOutputs written to {OUT_DIR}")


if __name__ == "__main__":
    main()
