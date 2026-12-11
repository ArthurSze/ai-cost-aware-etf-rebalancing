"""run_case.py — Execution runner for the etf-portfolio-rebalancing Skill.

Runs the REAL, tested C1/C2 research engine (cost-aware optimizer, quarterly
walk-forward backtest, four-strategy comparison) for a user-supplied case.
All financial logic is reused from the project engine
(backend.app.services.*); this script only wires configuration, executes and
writes outputs — it contains NO duplicated financial calculations and never
fabricates results.

Repository detection:
  - Auto: when this file lives at <repo>/skills/etf-portfolio-rebalancing/
    scripts/run_case.py, the repository root is resolved relative to it.
  - Explicit: pass --repo-root <path-to-repository> when the Skill is
    installed elsewhere (e.g. a WorkSwarm skills directory).

Usage (run from the repository root):
  .venv\\Scripts\\python skills\\etf-portfolio-rebalancing\\scripts\\run_case.py \
      --mode backtest --tickers SPY QQQ GLD AGG --capital 500000 \
      --gamma 5 --tau 2 --cost-bps 20 --end-date 2024-12-31 \
      --out-dir reports/fresh_case_skill_run
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path


def _repo_root() -> Path:
    here = Path(__file__).resolve()
    # <repo>/skills/<skill-name>/scripts/run_case.py -> parents[3] == <repo>
    candidate = here.parents[3]
    if (candidate / "backend").is_dir() and (candidate / "data" / "market").is_dir():
        return candidate
    raise SystemExit(
        "run_case.py: could not auto-locate the repository root. "
        "Pass --repo-root <path-to-repository>."
    )


def _parse_args(argv: list[str]) -> argparse.Namespace:
    p = argparse.ArgumentParser(
        prog="run_case.py",
        description="Run the etf-portfolio-rebalancing research engine on a case.",
    )
    p.add_argument("--repo-root", type=Path, default=None,
                   help="Path to the project repository checkout (auto-detected when omitted).")
    p.add_argument("--mode", choices=["optimize", "backtest", "compare"], default="backtest",
                   help="Engine mode to run.")
    p.add_argument("--tickers", nargs="+", required=True,
                   help="ETF tickers (subset of SPY QQQ IWM EFA GLD AGG, at least 2).")
    p.add_argument("--start-date", default=None, help="Optional start date YYYY-MM-DD.")
    p.add_argument("--end-date", default=None, help="Optional end date YYYY-MM-DD.")
    p.add_argument("--capital", type=float, default=1_000_000.0, help="Initial capital.")
    p.add_argument("--gamma", type=float, default=2.0, help="Risk-aversion parameter (>0).")
    p.add_argument("--tau", type=float, default=1.0, help="Cost penalty multiplier (>=0).")
    p.add_argument("--cost-bps", type=float, action="append",
                   help="Transaction cost in bps; repeat per ticker for per-ETF costs, "
                        "or give once for a uniform rate.")
    p.add_argument("--w-old", type=float, nargs="*", default=None,
                   help="Current portfolio weights (must sum to 1, one per ticker).")
    p.add_argument("--design-window-days", type=int, default=756,
                   help="Design window in trading days (>=60).")
    p.add_argument("--lookback-days", type=int, default=756,
                   help="Estimation lookback for optimize mode (>=60).")
    p.add_argument("--strategy", choices=["cost_aware", "cost_free", "equal_weight", "buy_hold"],
                   default="cost_aware", help="Strategy for backtest mode.")
    p.add_argument("--sensitivity", action="store_true",
                   help="Compare mode: run cost (5/10/20/30/50 bps) and gamma (1/2/5/7/10) sweeps.")
    p.add_argument("--risk-free-rate", type=float, default=0.0, help="Risk-free rate for Sharpe.")
    p.add_argument("--max-position", type=float, default=None, help="Optional max weight cap.")
    p.add_argument("--turnover-max", type=float, default=None, help="Optional one-way turnover cap.")
    p.add_argument("--no-shrink", action="store_true", help="Disable Ledoit-Wolf shrinkage.")
    p.add_argument("--out-dir", type=Path, required=True, help="Output directory (created if needed).")
    return p.parse_args(argv)


def _json_safe(obj):
    return json.loads(json.dumps(obj, default=str))


def main(argv: list[str]) -> int:
    """Entry point: run the engine and map all failures to clean exit codes."""
    try:
        return _main_impl(argv)
    except SystemExit:
        raise
    except Exception as exc:  # noqa: BLE001
        print(f"Error: {exc}", file=sys.stderr)
        return 1


def _main_impl(argv: list[str]) -> int:
    args = _parse_args(argv)
    repo_root = args.repo_root or _repo_root()
    sys.path.insert(0, str(repo_root))

    import numpy as np
    import pandas as pd

    from backend.app.core.errors import APIError
    from backend.app.services.api_views import (
        backtest_view, comparison_view, disclosures_payload,
        load_prices_for_request, optimize_view,
    )
    from backend.app.services.backtest import (
        BacktestConfig, BacktestError, run_backtest, run_comparison, run_sensitivity,
    )
    from backend.app.services.estimator import estimate_from_prices
    from backend.app.services.optimizer import OptimizeError, OptimizeInputs, solve_cvxpy

    tickers = [t.upper() for t in args.tickers]
    if len(tickers) < 2:
        print("Error: at least 2 tickers are required.", file=sys.stderr)
        return 1
    if args.gamma <= 0:
        print("Error: gamma must be > 0.", file=sys.stderr)
        return 1
    if args.tau < 0 or (args.cost_bps or [0])[0] < 0:
        print("Error: tau and cost_bps must be >= 0.", file=sys.stderr)
        return 1
    if args.w_old is not None:
        if len(args.w_old) != len(tickers):
            print(f"Error: w_old must have one weight per ticker ({len(tickers)}), "
                  f"got {len(args.w_old)}.", file=sys.stderr)
            return 1
        if abs(sum(args.w_old) - 1.0) > 1e-6:
            print(f"Error: w_old must sum to 1 (got {sum(args.w_old):.6f}).", file=sys.stderr)
            return 1
    if args.design_window_days < 60:
        print("Error: design_window_days must be >= 60.", file=sys.stderr)
        return 1

    cost_bps = (args.cost_bps or [10.0])
    if len(cost_bps) == 1:
        cost_bps = cost_bps[0]
    elif len(cost_bps) != len(tickers):
        print(f"Error: either one --cost-bps or one per ticker ({len(tickers)}) is required.",
              file=sys.stderr)
        return 1
    else:
        cost_bps = np.asarray(cost_bps, dtype=float)

    out_dir = Path(args.out_dir)
    if not out_dir.is_absolute():
        out_dir = repo_root / out_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    try:
        prices, _report = load_prices_for_request(tickers, args.start_date, args.end_date)
    except APIError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    n = len(tickers)
    w_old = np.asarray(args.w_old, dtype=float) if args.w_old is not None else np.full(n, 1.0 / n)
    disclosures = disclosures_payload()

    data = None
    if args.mode == "optimize":
        as_of = prices.index[-1]
        est = estimate_from_prices(
            prices.loc[:as_of], lookback_days=args.lookback_days, shrink=not args.no_shrink
        )
        inp = OptimizeInputs(
            mu=est.mu, sigma=est.sigma, w_old=w_old,
            gamma=args.gamma, tau=args.tau, cost_bps=cost_bps,
            max_position=args.max_position, turnover_max=args.turnover_max,
            cash_mode="separate", portfolio_value=args.capital, labels=tickers,
        )
        result = solve_cvxpy(inp)
        data = optimize_view(
            result, est,
            as_of_date=as_of.strftime("%Y-%m-%d"),
            portfolio_value=args.capital,
            w_old_payload={t: round(float(v), 10) for t, v in zip(tickers, w_old)},
            disclosures=disclosures,
        )
        (out_dir / "optimize_result.json").write_text(
            json.dumps(data, indent=2), encoding="utf-8"
        )
    else:
        cfg = BacktestConfig(
            prices=prices,
            strategy=args.strategy,
            initial_capital=args.capital,
            cost_bps=cost_bps,
            gamma=args.gamma,
            tau=args.tau,
            max_position=args.max_position,
            turnover_max=args.turnover_max,
            design_window_days=args.design_window_days,
            risk_free_rate=args.risk_free_rate,
            shrink=not args.no_shrink,
            end=args.end_date,
        )
        if args.mode == "backtest":
            result = run_backtest(cfg)
            data = backtest_view(result, disclosures)
            (out_dir / "backtest_result.json").write_text(
                json.dumps(data, indent=2), encoding="utf-8"
            )
            pd.DataFrame(data["periods"]).to_csv(out_dir / "period_results.csv", index=False)
            pd.DataFrame({
                "date": data["daily"]["dates"],
                "net": data["daily"]["net"],
                "gross": data["daily"]["gross"],
            }).to_csv(out_dir / "daily_values.csv", index=False)
            summary = {
                "strategy": data["strategy"],
                **{f"net_{k}": v for k, v in data["metrics_net"].items()},
                **{f"gross_{k}": v for k, v in data["metrics_gross"].items()},
                "total_turnover": data["total_turnover"],
                "cumulative_costs": data["cumulative_costs"],
                "cumulative_costs_pct": data["cumulative_costs_pct"],
                "establishment_cost": data["establishment_cost"],
                "n_periods": data["n_periods"],
            }
            pd.DataFrame([summary]).to_csv(out_dir / "summary.csv", index=False)
        else:  # compare
            results = run_comparison(cfg)
            sensitivity = (
                run_sensitivity(cfg, costs_bps=[5.0, 10.0, 20.0, 30.0, 50.0],
                                gammas=[1.0, 2.0, 5.0, 7.0, 10.0])
                if args.sensitivity else None
            )
            data = comparison_view(results, sensitivity, disclosures)
            (out_dir / "compare_result.json").write_text(
                json.dumps(data, indent=2), encoding="utf-8"
            )
            rows = []
            for name, s in data["strategies"].items():
                rows.append({
                    "strategy": name,
                    **{f"net_{k}": v for k, v in s["metrics_net"].items()},
                    **{f"gross_{k}": v for k, v in s["metrics_gross"].items()},
                    "total_turnover": s["total_turnover"],
                    "cumulative_costs": s["cumulative_costs"],
                    "cumulative_costs_pct": s["cumulative_costs_pct"],
                    "establishment_cost": s["establishment_cost"],
                    "n_periods": s["n_periods"],
                })
            pd.DataFrame(rows).to_csv(out_dir / "strategies_summary.csv", index=False)
            if sensitivity is not None:
                (out_dir / "sensitivity.json").write_text(
                    json.dumps(_json_safe(sensitivity), indent=2), encoding="utf-8"
                )

    # Reproducibility metadata
    import cvxpy
    import scipy
    meta = {
        "skill": "etf-portfolio-rebalancing",
        "mode": args.mode,
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "inputs": {
            "tickers": tickers,
            "start_date": args.start_date,
            "end_date": args.end_date,
            "initial_capital": args.capital,
            "gamma": args.gamma,
            "tau": args.tau,
            "cost_bps": (cost_bps.tolist() if isinstance(cost_bps, np.ndarray) else cost_bps),
            "w_old": w_old.tolist(),
            "design_window_days": args.design_window_days,
            "strategy": args.strategy,
            "sensitivity": bool(args.sensitivity),
            "risk_free_rate": args.risk_free_rate,
            "max_position": args.max_position,
            "turnover_max": args.turnover_max,
            "shrink": not args.no_shrink,
        },
        "data": {
            "source": "data/market (real historical daily adjusted closes, auto_adjust=True)",
            "common_dates": int(len(prices)),
            "first_date": str(prices.index[0].date()),
            "last_date": str(prices.index[-1].date()),
        },
        "engine_versions": {
            "python": sys.version.split()[0],
            "numpy": np.__version__,
            "pandas": pd.__version__,
            "cvxpy": cvxpy.__version__,
            "scipy": scipy.__version__,
        },
        "output_files": sorted(p.name for p in out_dir.iterdir()),
    }
    (out_dir / "run_meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")

    print(f"OK: mode={args.mode} tickers={','.join(tickers)} -> {out_dir}")
    if args.mode == "backtest":
        m = data["metrics_net"]
        print(f"  net CAGR={m['annualized_return']} vol={m['annualized_volatility']} "
              f"sharpe={m['sharpe']} max_dd={m['max_drawdown']} "
              f"final={m['final_value']} costs={data['cumulative_costs']} "
              f"turnover={data['total_turnover']} periods={data['n_periods']}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
