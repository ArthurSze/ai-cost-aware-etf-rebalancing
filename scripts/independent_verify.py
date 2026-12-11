#!/usr/bin/env python3
"""Independent financial verification for the IEDA4000H ETF rebalancing project (C4).

Recomputes key financial results from the CSV/JSON artifacts produced by the C1/C2
engine WITHOUT importing any engine module (the point is independence). Every
reference value is derived here from raw series (daily portfolio values, per-period
weights, transaction costs) using pandas/numpy only.

Coverage
  (a) C2 baseline outputs in reports/backtest_c2/
  (b) fresh-case skill-run outputs in reports/fresh_case_skill_run/

Reference formulas (conventions documented in each run_meta.json and
backend/app/services/backtest.py; computed here from raw data, never by calling the engine):
  cumulative return      = V_final / V0 - 1
  CAGR (annualized)      = (V_final / V0)^(252 / len(V)) - 1
  annualized volatility  = std(daily simple returns, ddof=1) * sqrt(252)
  Sharpe (historical)    = mean(daily excess) * 252 / ann_vol   (rf = 0 baseline)
  max drawdown           = min(V / cummax(V) - 1)
  one-way turnover_i     = 0.5 * sum_j |w_post_j - w_pre_j|
  transaction cost_i     = V_pre_i * sum_j c_j * |w_post_j - w_pre_j|
  value_post_i           = value_pre_i - cost_i
  period net return_i    = value_pre_{i+1} / value_post_i - 1   (holding period after execution)

Cost rates:
  - C2 baseline: uniform rate implied by the period-0 establishment row
    (cost_0 = V0 * c * sum|w_post_0|  =>  c = cost_0 / V0, == 10 bps for V0=1,000,000).
  - Fresh case : explicit per-ticker vector from run_meta.json inputs.cost_bps.

Outputs
  reports/independent_verify/verify_results.json   (machine-readable JSON contract)
  docs/final_verification_report.md                (human-readable table + methodology)

Usage
  .venv/Scripts/python.exe scripts/independent_verify.py [--scope baseline|fresh|both] [--no-write]

Tolerances (strict but justified by CSV rounding):
  money 0.02 | cost 0.01 | weight sum 1e-5 | returns 1e-4 | turnover 1e-4 |
  metrics 1e-4 | final value 0.01 | costs pct 1e-5 | n_periods/structure exact
"""

import argparse
import datetime
import json
import pathlib
import sys

import numpy as np
import pandas as pd

PROJECT = pathlib.Path(__file__).resolve().parent.parent
BASELINE_DIR = PROJECT / "reports" / "backtest_c2"
FRESH_DIR = PROJECT / "reports" / "fresh_case_skill_run"
OUT_DIR = PROJECT / "reports" / "independent_verify"
REPORT_PATH = PROJECT / "docs" / "final_verification_report.md"

N_ANNUAL = 252
RF = 0.0

TOL_MONEY = 0.02     # value_post == value_pre - cost
TOL_COST = 0.01      # recomputed transaction cost
TOL_WSUM = 1e-5      # sum(weights) == 1
TOL_RET = 1e-4       # period return chain
TOL_TURN = 1e-4      # turnover recomputation
TOL_METRIC = 1e-4    # cagr / vol / sharpe / mdd / cum return
TOL_FINAL = 0.01     # final value
TOL_COSTPCT = 1e-5   # cumulative_costs_pct


def chk(checks, case, reference, actual, passed, notes=""):
    checks.append({
        "case": case,
        "reference": reference,
        "actual": actual,
        "pass": bool(passed),
        "notes": notes,
    })


def recompute_metrics(value, initial_capital, rf=RF):
    """Recompute annualized metrics from a raw daily value series (own formulas)."""
    v = pd.to_numeric(value, errors="coerce").dropna()
    if len(v) < 2:
        return None
    total_return = float(v.iloc[-1] / initial_capital - 1.0)
    years = len(v) / float(N_ANNUAL)
    cagr = float((v.iloc[-1] / initial_capital) ** (1.0 / years) - 1.0) if years > 0 else np.nan
    r = v.pct_change().dropna()
    daily_rf = rf / float(N_ANNUAL)
    e = r - daily_rf
    mean_e = float(e.mean())
    std_e = float(e.std(ddof=1)) if len(e) > 1 else 0.0
    ann_vol = float(std_e * np.sqrt(N_ANNUAL))
    sharpe = float(mean_e * float(N_ANNUAL) / ann_vol) if ann_vol > 1e-12 else np.nan
    mdd = float((v / v.cummax() - 1.0).min())
    return {
        "cumulative_return": total_return,
        "annualized_return": cagr,
        "annualized_volatility": ann_vol,
        "sharpe": sharpe,
        "max_drawdown": mdd,
        "final_value": float(v.iloc[-1]),
        "n_days": int(len(v)),
    }


def load_periods(data_dir):
    return pd.read_csv(data_dir / "period_results.csv")


def load_summary(data_dir):
    return pd.read_csv(data_dir / "summary.csv")


def load_daily(data_dir):
    df = pd.read_csv(data_dir / "daily_values.csv")
    df["date"] = pd.to_datetime(df["date"])
    return df


def weight_columns(df):
    pre = sorted([c for c in df.columns if c.startswith("w_pre_")])
    post = sorted([c for c in df.columns if c.startswith("w_post_")])
    return pre, post


def verify_scope(scope_label, data_dir, checks):
    """Run the full independent check battery for one output scope."""
    run_meta = json.loads((data_dir / "run_meta.json").read_text(encoding="utf-8"))
    period_df = load_periods(data_dir)
    summary_df = load_summary(data_dir)
    daily_df = load_daily(data_dir)

    if scope_label == "baseline":
        tickers = list(run_meta["inputs"]["universe"])
        initial_capital = float(run_meta["inputs"]["initial_capital"])
        cost_rates = None  # derived from the establishment row (uniform)
        meta_note = "uniform rate derived from establishment row"
    else:
        tickers = list(run_meta["inputs"]["tickers"])
        initial_capital = float(run_meta["inputs"]["initial_capital"])
        cost_rates = dict(zip(tickers, [float(x) / 1.0e4 for x in run_meta["inputs"]["cost_bps"]]))
        meta_note = "per-ticker vector " + str(cost_rates)

    pre_cols, post_cols = weight_columns(period_df)
    actual_tickers = sorted({c.replace("w_post_", "") for c in post_cols})

    chk(checks,
        f"{scope_label} - run_meta tickers match period_results weight columns",
        f"tickers == {tickers}",
        actual_tickers,
        actual_tickers == sorted(tickers),
        "from run_meta.json inputs and w_post_* column names")

    chk(checks,
        f"{scope_label} - initial capital matches first period value_pre",
        f"value_pre[period 0] == {initial_capital}",
        float(period_df.iloc[0]["value_pre"]),
        abs(float(period_df.iloc[0]["value_pre"]) - initial_capital) <= TOL_MONEY,
        "period_results.csv row 0")

    strategies = sorted(summary_df["strategy"].tolist())
    period_strategies = sorted(period_df["strategy"].unique().tolist())
    daily_strategies = sorted(daily_df["strategy"].unique().tolist())
    chk(checks,
        f"{scope_label} - strategy sets consistent across artifacts",
        "summary == period_results == daily_values strategy sets",
        {"summary": strategies, "periods": period_strategies, "daily": daily_strategies},
        strategies == period_strategies == daily_strategies,
        "summary.csv / period_results.csv / daily_values.csv")

    for strat in strategies:
        sp = period_df[period_df["strategy"] == strat].sort_values("period_index").reset_index(drop=True)
        sd = daily_df[daily_df["strategy"] == strat].sort_values("date").reset_index(drop=True)
        ss = summary_df[summary_df["strategy"] == strat].iloc[0]

        w_post = sp[post_cols].to_numpy(dtype=float)
        w_pre = sp[pre_cols].to_numpy(dtype=float)

        # --- weights sum to one (w_post) ---
        max_dev_post = float(np.max(np.abs(w_post.sum(axis=1) - 1.0)))
        chk(checks,
            f"{scope_label} - weights sum to one (w_post) - {strat}",
            "sum_j w_post_j == 1 for every period (tol 1e-5)",
            round(max_dev_post, 8),
            max_dev_post <= TOL_WSUM,
            f"max |sum(w_post)-1| over {len(sp)} periods from period_results.csv")

        # --- weights sum to one (w_pre after establishment) ---
        mask_est = sp["period_index"] > 0
        if mask_est.any():
            max_dev_pre = float(np.max(np.abs(w_pre[mask_est.to_numpy()].sum(axis=1) - 1.0)))
            chk(checks,
                f"{scope_label} - weights sum to one (w_pre, after establishment) - {strat}",
                "sum_j w_pre_j == 1 for period_index > 0 (tol 1e-5)",
                round(max_dev_pre, 8),
                max_dev_pre <= TOL_WSUM,
                "establishment period (idx 0) starts from cash (w_pre = 0)")

        # --- one-way turnover ---
        turnover_calc = 0.5 * np.abs(w_post - w_pre).sum(axis=1)
        max_dev_turn = float(np.max(np.abs(turnover_calc - sp["turnover"].to_numpy(dtype=float))))
        chk(checks,
            f"{scope_label} - one-way turnover recomputed - {strat}",
            "turnover_i == 0.5 * sum_j |w_post - w_pre| (tol 1e-4)",
            round(max_dev_turn, 8),
            max_dev_turn <= TOL_TURN,
            "per-period, aggregated as max absolute deviation")

        # --- transaction costs ---
        if cost_rates is None:
            cost0 = float(sp.iloc[0]["cost"])
            vpre0 = float(sp.iloc[0]["value_pre"])
            c_rate = cost0 / (vpre0 * float(np.abs(w_post[0]).sum())) if vpre0 > 0 else np.nan
        else:
            c_rate = cost_rates
        if cost_rates is None:
            cost_calc = (sp["value_pre"].to_numpy(dtype=float)
                         * float(c_rate) * np.abs(w_post - w_pre).sum(axis=1))
        else:
            # align per-ticker rates with the (alphabetically sorted) weight columns
            ticker_order = [c.replace("w_post_", "") for c in post_cols]
            c_vec = np.asarray([cost_rates[t] for t in ticker_order], dtype=float)
            cost_calc = sp["value_pre"].to_numpy(dtype=float) * (
                np.abs(w_post - w_pre) @ c_vec
            )
        max_dev_cost = float(np.max(np.abs(cost_calc - sp["cost"].to_numpy(dtype=float))))
        chk(checks,
            f"{scope_label} - transaction costs recomputed - {strat}",
            "cost_i == V_pre_i * sum_j c_j |w_post - w_pre| (tol 0.01)",
            round(max_dev_cost, 6),
            max_dev_cost <= TOL_COST,
            f"{meta_note}; max |computed - reported| over {len(sp)} periods")

        # --- value_post == value_pre - cost ---
        value_post_calc = sp["value_pre"].to_numpy(dtype=float) - sp["cost"].to_numpy(dtype=float)
        max_dev_val = float(np.max(np.abs(value_post_calc - sp["value_post"].to_numpy(dtype=float))))
        chk(checks,
            f"{scope_label} - value_post == value_pre - cost - {strat}",
            "value_post_i == value_pre_i - cost_i (tol 0.02)",
            round(max_dev_val, 6),
            max_dev_val <= TOL_MONEY,
            "per-period, aggregated as max absolute deviation")

        # --- holding-period net return chain ---
        n = len(sp)
        if n > 1:
            ret_chain = (sp["value_pre"].iloc[1:].to_numpy(dtype=float)
                         / sp["value_post"].iloc[:-1].to_numpy(dtype=float) - 1.0)
            max_dev_ret = float(np.max(np.abs(
                ret_chain - sp["period_net_return"].iloc[:-1].to_numpy(dtype=float))))
            chk(checks,
                f"{scope_label} - holding-period net return chain - {strat}",
                "value_pre_{i+1}/value_post_i - 1 == period_net_return_i (tol 1e-4)",
                round(max_dev_ret, 8),
                max_dev_ret <= TOL_RET,
                f"checked {n-1} transitions (last period has no successor)")

        # --- summary metrics vs recomputed (net & gross) ---
        for kind, col in (("net", "net"), ("gross", "gross")):
            m = recompute_metrics(sd[col], initial_capital, rf=RF)
            if m is None:
                chk(checks,
                    f"{scope_label} - {kind} metrics recomputed from daily_values - {strat}",
                    "recompute == summary.csv",
                    "insufficient daily data",
                    False, "daily_values has < 2 rows")
                continue
            devs = [
                abs(m["cumulative_return"] - float(ss[f"{kind}_cumulative_return"])),
                abs(m["annualized_return"] - float(ss[f"{kind}_annualized_return"])),
                abs(m["annualized_volatility"] - float(ss[f"{kind}_annualized_volatility"])),
                abs(m["sharpe"] - float(ss[f"{kind}_sharpe"])),
                abs(m["max_drawdown"] - float(ss[f"{kind}_max_drawdown"])),
            ]
            max_dev = float(np.max(devs)) if len(devs) else 0.0
            final_dev = abs(m["final_value"] - float(ss[f"{kind}_final_value"]))
            chk(checks,
                f"{scope_label} - {kind} metrics recomputed from daily_values - {strat}",
                "cum/cagr/vol/sharpe/mdd/final recomputed == summary.csv (tol 1e-4 / 0.01)",
                {"max_dev_metric": round(max_dev, 6), "final_dev": round(final_dev, 4)},
                max_dev <= TOL_METRIC and final_dev <= TOL_FINAL,
                f"recomputed from {m['n_days']} daily rows (full precision)")

        # --- summary internal consistency ---
        tot_cost_calc = float(sp["cost"].sum())
        chk(checks,
            f"{scope_label} - cumulative costs == sum of period costs - {strat}",
            "sum(cost_i) == cumulative_costs (tol 0.02)",
            round(tot_cost_calc, 2),
            abs(tot_cost_calc - float(ss["cumulative_costs"])) <= TOL_MONEY,
            "period_results.csv costs summed")

        tot_turn_calc = float(sp["turnover"].sum())
        chk(checks,
            f"{scope_label} - total turnover == sum of period turnover - {strat}",
            "sum(turnover_i) == total_turnover (tol 1e-4)",
            round(tot_turn_calc, 6),
            abs(tot_turn_calc - float(ss["total_turnover"])) <= TOL_TURN,
            "period_results.csv turnovers summed")

        cost_pct_calc = tot_cost_calc / initial_capital
        chk(checks,
            f"{scope_label} - cumulative costs pct of initial capital - {strat}",
            "sum(cost_i)/V0 == cumulative_costs_pct (tol 1e-5)",
            round(cost_pct_calc, 6),
            abs(cost_pct_calc - float(ss["cumulative_costs_pct"])) <= TOL_COSTPCT,
            f"initial capital {initial_capital:,.0f}")

        chk(checks,
            f"{scope_label} - n_periods consistent - {strat}",
            "count(period rows) == n_periods",
            int(len(sp)),
            int(len(sp)) == int(ss["n_periods"]),
            "period_results.csv row count vs summary.csv n_periods")

    # --- scope-level structural checks ---
    required_cols = ["strategy", "period_index", "rebalance_date", "execution_date",
                     "value_pre", "value_post", "cost", "turnover",
                     "period_net_return", "period_gross_return", "solver"]
    missing = [c for c in required_cols if c not in period_df.columns]
    chk(checks,
        f"{scope_label} - period_results has expected columns",
        "required columns present: " + ", ".join(required_cols),
        {"missing": missing},
        len(missing) == 0,
        "period_results.csv schema")

    dmin = daily_df["date"].min().date()
    dmax = daily_df["date"].max().date()
    pos_ok = bool((daily_df[["net", "gross"]].to_numpy(dtype=float) > 0).all())
    chk(checks,
        f"{scope_label} - daily_values sane (dates span, positive values)",
        "net/gross > 0 for every row; date span reported",
        {"first": str(dmin), "last": str(dmax), "all_positive": pos_ok},
        pos_ok,
        "daily_values.csv net/gross columns strictly positive")

    if scope_label == "baseline":
        # --- baseline sensitivity sweeps must contain the baseline run point ---
        sens_cost = pd.read_csv(data_dir / "sensitivity_cost.csv")
        row10 = sens_cost[sens_cost["cost_bps"] == 10.0]
        ss_ca = summary_df[summary_df["strategy"] == "cost_aware"].iloc[0]
        ss_cf = summary_df[summary_df["strategy"] == "cost_free"].iloc[0]
        ok10 = len(row10) == 1 and (
            abs(float(row10.iloc[0]["cost_aware_net_cagr"]) - float(ss_ca["net_annualized_return"])) <= TOL_METRIC
            and abs(float(row10.iloc[0]["cost_aware_net_vol"]) - float(ss_ca["net_annualized_volatility"])) <= TOL_METRIC
            and abs(float(row10.iloc[0]["cost_aware_net_sharpe"]) - float(ss_ca["net_sharpe"])) <= TOL_METRIC
            and abs(float(row10.iloc[0]["cost_aware_turnover"]) - float(ss_ca["total_turnover"])) <= TOL_TURN
            and abs(float(row10.iloc[0]["cost_aware_costs_pct"]) - float(ss_ca["cumulative_costs_pct"])) <= TOL_COSTPCT
            and abs(float(row10.iloc[0]["cost_free_net_cagr"]) - float(ss_cf["net_annualized_return"])) <= TOL_METRIC
            and abs(float(row10.iloc[0]["cost_free_turnover"]) - float(ss_cf["total_turnover"])) <= TOL_TURN)
        chk(checks,
            "baseline - sensitivity_cost.csv @ 10 bps matches baseline run",
            "cost_bps=10 row == summary.csv cost_aware/cost_free net metrics",
            {"cost_bps_present": bool(len(row10)), "match": ok10},
            ok10,
            "the C2 baseline was run at 10 bps uniform cost (gamma sweep @ 2)")

        sens_gamma = pd.read_csv(data_dir / "sensitivity_gamma.csv")
        rowg2 = sens_gamma[sens_gamma["gamma"] == 2.0]
        okg2 = len(rowg2) == 1 and (
            abs(float(rowg2.iloc[0]["cost_aware_net_cagr"]) - float(ss_ca["net_annualized_return"])) <= TOL_METRIC
            and abs(float(rowg2.iloc[0]["cost_aware_net_vol"]) - float(ss_ca["net_annualized_volatility"])) <= TOL_METRIC
            and abs(float(rowg2.iloc[0]["cost_aware_net_sharpe"]) - float(ss_ca["net_sharpe"])) <= TOL_METRIC
            and abs(float(rowg2.iloc[0]["cost_aware_turnover"]) - float(ss_ca["total_turnover"])) <= TOL_TURN)
        chk(checks,
            "baseline - sensitivity_gamma.csv @ gamma 2 matches baseline run",
            "gamma=2 row == summary.csv cost_aware net metrics",
            {"gamma_present": bool(len(rowg2)), "match": okg2},
            okg2,
            "the C2 baseline used gamma=2")

    else:
        # --- fresh case: run_meta consistency ---
        end_ok = str(dmax) == str(run_meta["inputs"]["end_date"])
        mode_ok = run_meta.get("mode") == "compare"
        chk(checks,
            "fresh - run_meta end_date matches last daily value date",
            f"end_date == {run_meta['inputs']['end_date']}",
            str(dmax),
            end_ok,
            "run_meta.json inputs.end_date vs daily_values.csv last date")

        chk(checks,
            "fresh - run_meta mode == compare",
            "mode == compare",
            run_meta.get("mode"),
            mode_ok,
            "fresh case ran the strategy comparison")

        # --- fresh sensitivity.json structure ---
        sens = json.loads((data_dir / "sensitivity.json").read_text(encoding="utf-8"))
        cost_sweep = sens.get("cost_sweep", [])
        gamma_sweep = sens.get("gamma_sweep", [])
        cost_bps_vals = [r["cost_bps"] for r in cost_sweep]
        gamma_vals = [r["gamma"] for r in gamma_sweep]

        def _rows_finite(rows):
            arr = pd.json_normalize(rows).select_dtypes("number").to_numpy()
            return bool(arr.size == 0 or np.isfinite(arr).all())

        finite_ok = _rows_finite(cost_sweep) and _rows_finite(gamma_sweep)
        inc_ok = len(cost_sweep) >= 2 and all(
            cost_sweep[i]["cost_aware_costs_pct"] < cost_sweep[i + 1]["cost_aware_costs_pct"]
            for i in range(len(cost_sweep) - 1))
        struct_ok = (cost_bps_vals == [5.0, 10.0, 20.0, 30.0, 50.0]
                     and gamma_vals == [1.0, 2.0, 5.0, 7.0, 10.0]
                     and finite_ok and inc_ok)
        chk(checks,
            "fresh - sensitivity.json structure valid",
            "cost_sweep [5,10,20,30,50]; gamma_sweep [1,2,5,7,10]; finite; costs_pct increasing",
            {"cost_bps": cost_bps_vals, "gamma": gamma_vals, "finite": finite_ok,
             "costs_pct_increasing": inc_ok},
            struct_ok,
            "sensitivity.json sweeps")

        # --- fresh compare_result.json structure ---
        comp = json.loads((data_dir / "compare_result.json").read_text(encoding="utf-8"))
        keys = sorted(comp.keys())
        keys_ok = keys == ["disclosures", "executions", "sensitivity", "signals", "strategies"]
        comp_strats = sorted(comp.get("strategies", []))
        strats_ok = comp_strats == strategies
        chk(checks,
            "fresh - compare_result.json structure valid",
            "keys == disclosures/executions/sensitivity/signals/strategies; strategies match summary",
            {"keys": keys, "strategies": comp_strats},
            keys_ok and strats_ok,
            "compare_result.json (strategy comparison payload)")

def add_structure_checks(scope_label, data_dir, checks):
    """Long-only weights, timing (signal < execution, next trading day), design-window
    no-look-ahead, net <= gross, and cross-strategy date alignment."""
    run_meta = json.loads((data_dir / "run_meta.json").read_text(encoding="utf-8"))
    period_df = load_periods(data_dir)
    daily_df = load_daily(data_dir)

    if scope_label == "baseline":
        tickers = list(run_meta["inputs"]["universe"])
        design_window_days = int(run_meta["inputs"]["design_window_days"])
    else:
        tickers = list(run_meta["inputs"]["tickers"])
        design_window_days = int(run_meta["inputs"]["design_window_days"])

    pre_cols, post_cols = weight_columns(period_df)

    # --- long-only weights ---
    w_pre = period_df[pre_cols].to_numpy(dtype=float)
    w_post = period_df[post_cols].to_numpy(dtype=float)
    min_pre = float(np.min(w_pre)) if w_pre.size else 0.0
    min_post = float(np.min(w_post)) if w_post.size else 0.0
    long_only_ok = min_pre >= -1e-8 and min_post >= -1e-8
    chk(checks,
        f"{scope_label} - long-only weights (w >= 0)",
        "all w_pre / w_post >= -1e-8 (no short positions)",
        {"min_w_pre": round(min_pre, 9), "min_w_post": round(min_post, 9)},
        long_only_ok,
        "period_results.csv weight columns; tolerance absorbs solver 1e-9 noise")

    # --- signal < execution, execution is next common trading day ---
    mkt = {}
    for t in tickers:
        s = pd.Index(pd.read_csv(PROJECT / "data" / "market" / f"{t}.csv",
                                  parse_dates=["Date"])["Date"])
        mkt[t] = s
    common_cal = None
    for s in mkt.values():
        common_cal = s if common_cal is None else common_cal.intersection(s)

    sig = pd.to_datetime(period_df["rebalance_date"])
    exe = pd.to_datetime(period_df["execution_date"])
    strict_ok = bool((exe > sig).all())
    chk(checks,
        f"{scope_label} - signal dates strictly precede execution dates",
        "execution_date > rebalance_date for every row",
        {"n_rows": int(len(period_df)), "min_gap_days": int((exe - sig).dt.days.min())},
        strict_ok,
        "trades happen on the next trading day after the quarter-end signal (no same-day execution)")

    exe_in_cal = pd.Series(exe).isin(common_cal)
    no_mid_date = []
    for s_, e_ in zip(sig, exe):
        between = int(((common_cal > s_) & (common_cal < e_)).sum())
        no_mid_date.append(between == 0)
    chk(checks,
        f"{scope_label} - execution is the next available trading day after signal",
        "execution_date in common calendar; no common trading date strictly between signal and execution",
        {"exec_in_calendar": int(exe_in_cal.sum()),
         "rows_with_intervening_date": int((~np.asarray(no_mid_date)).sum())},
        bool(exe_in_cal.all()) and all(no_mid_date),
        "verified against data/market common trading calendar")

    # --- design-window no-look-ahead (optimizer strategies only) ---
    counts_before = np.asarray([int((common_cal < s_).sum()) for s_ in sig])
    n_obs_raw = pd.to_numeric(period_df["design_n_obs"], errors="coerce")
    obs_mask = n_obs_raw.notna().to_numpy()
    n_obs = n_obs_raw[obs_mask].astype(int)
    counts_before_m = counts_before[obs_mask]
    n_defined = int(obs_mask.sum())
    n_ok = (bool((n_obs <= counts_before_m).all())
            and bool((n_obs == n_obs[0]).all()))
    w_ok = bool((n_obs >= design_window_days - 2).all()) and bool((n_obs <= design_window_days).all())
    chk(checks,
        f"{scope_label} - design window uses only data before the signal (no look-ahead)",
        "design_n_obs constant, <= count(common dates < signal), within [design_window_days-2, design_window_days]",
        {"design_window_days": design_window_days, "design_n_obs_min": int(n_obs.min()),
         "design_n_obs_max": int(n_obs.max()), "n_rows_with_obs": n_defined,
         "min_avail_before_signal": int(counts_before_m.min())},
        n_ok and w_ok,
        f"design_n_obs defined on {n_defined} rows (optimizer strategies); "
        "estimates at signal t use prices <= t only")

    # --- net <= gross within each strategy ---
    net_le_gross_ok = True
    for strat in sorted(daily_df["strategy"].unique().tolist()):
        sub = daily_df[daily_df["strategy"] == strat]
        if not bool((sub["net"].to_numpy(dtype=float) <= sub["gross"].to_numpy(dtype=float) + 1e-6).all()):
            net_le_gross_ok = False
    chk(checks,
        f"{scope_label} - net <= gross within each strategy",
        "net(t) <= gross(t) for every row of every strategy (tol 1e-6)",
        {"net_le_gross": net_le_gross_ok},
        net_le_gross_ok,
        "transaction costs only ever reduce net value vs the gross curve")

    # --- cross-strategy date alignment ---
    date_sets = {strat: frozenset(daily_df[daily_df["strategy"] == strat]["date"])
                 for strat in sorted(daily_df["strategy"].unique().tolist())}
    aligned = len(set(date_sets.values())) == 1
    chk(checks,
        f"{scope_label} - benchmark dates aligned across strategies",
        "all strategies share the identical daily date set",
        {"n_strategies": len(date_sets), "n_distinct_date_sets": len(set(date_sets.values()))},
        aligned,
        "daily_values.csv date columns per strategy")


def add_cost_compounding_checks(scope_label, data_dir, checks):
    """Verify the exact cost-compounding identity, per strategy:

        net_final == gross_final - sum_i cost_i * growth_i

    where growth_i is the growth of $1 from the close of the period-i execution
    date to the end, measured along the (cost-free) gross daily curve:
        growth_i = gross_final / gross_value(execution_date_i)
    Costs are deducted at execution, so the residual cash keeps earning the
    portfolio return - hence the naive identity net_final == gross_final - sum(cost)
    does NOT hold in general; that gap is expected and explained by compounding.
    """
    daily_df = load_daily(data_dir)
    period_df = load_periods(data_dir)
    summary_df = load_summary(data_dir)

    for strat in sorted(summary_df["strategy"].unique().tolist()):
        sd = daily_df[daily_df["strategy"] == strat].sort_values("date").reset_index(drop=True)
        sp = period_df[period_df["strategy"] == strat].sort_values("period_index").reset_index(drop=True)
        ss = summary_df[summary_df["strategy"] == strat].iloc[0]

        gross_final = float(sd["gross"].iloc[-1])
        net_final = float(sd["net"].iloc[-1])
        gross_by_date = dict(zip(sd["date"], sd["gross"].to_numpy(dtype=float)))

        total = 0.0
        n_missing = 0
        for _, row in sp.iterrows():
            exec_dt = pd.Timestamp(row["execution_date"])
            g_exec = gross_by_date.get(exec_dt)
            if g_exec is None or g_exec <= 0:
                n_missing += 1
                continue
            growth = gross_final / float(g_exec)
            total += float(row["cost"]) * growth

        expected = gross_final - total
        dev = abs(expected - net_final)
        naive_gap = net_final - (gross_final - float(ss["cumulative_costs"]))
        chk(checks,
            f"{scope_label} - exact cost-compounding identity - {strat}",
            "net_final == gross_final - sum(cost_i * growth_i) (tol 0.05)",
            {"exact_expected": round(expected, 2), "net_final": round(net_final, 2),
             "dev": round(dev, 4), "naive_gap_net_minus(gross-costs)": round(naive_gap, 2)},
            dev <= 0.05 and n_missing == 0,
            "growth_i measured on the gross daily curve from execution close to end; "
            "naive identity gap is expected (cost compounding), not a defect")


def cross_scope_distinctness(checks):
    """Fresh case must be a genuinely different configuration from the C2 baseline."""
    base = json.loads((BASELINE_DIR / "run_meta.json").read_text(encoding="utf-8"))
    fresh = json.loads((FRESH_DIR / "run_meta.json").read_text(encoding="utf-8"))
    base_t = sorted(base["inputs"]["universe"])
    fresh_t = sorted(fresh["inputs"]["tickers"])
    distinct = (set(fresh_t) < set(base_t)
                and fresh["inputs"]["initial_capital"] != base["inputs"]["initial_capital"]
                and fresh["inputs"]["end_date"] != base["inputs"]["price_dates"].split("..")[1].strip()
                and fresh["inputs"]["gamma"] != 2.0)
    chk(checks,
        "cross-scope - fresh case is a distinct configuration",
        "ticker subset of baseline universe; capital, end date, gamma differ",
        {"baseline_tickers": base_t, "fresh_tickers": fresh_t,
         "baseline_capital": base["inputs"]["initial_capital"],
         "fresh_capital": fresh["inputs"]["initial_capital"],
         "fresh_gamma": fresh["inputs"]["gamma"], "fresh_tau": fresh["inputs"]["tau"],
         "fresh_end": fresh["inputs"]["end_date"]},
        distinct,
        "fresh case: SPY/QQQ/GLD/AGG, 2.5M capital, end 2024-12-31, gamma=3, tau=2, "
        "per-ticker costs [5,8,12,6] bps")


def main():
    parser = argparse.ArgumentParser(description="Independent financial verification (C4)")
    parser.add_argument("--scope", choices=["baseline", "fresh", "both"], default="both")
    parser.add_argument("--no-write", action="store_true",
                        help="print results only; do not write JSON/report files")
    args = parser.parse_args()

    checks = []
    scopes_run = []
    if args.scope in ("baseline", "both"):
        verify_scope("baseline", BASELINE_DIR, checks)
        add_structure_checks("baseline", BASELINE_DIR, checks)
        add_cost_compounding_checks("baseline", BASELINE_DIR, checks)
        scopes_run.append("baseline")
    if args.scope in ("fresh", "both"):
        verify_scope("fresh", FRESH_DIR, checks)
        add_structure_checks("fresh", FRESH_DIR, checks)
        add_cost_compounding_checks("fresh", FRESH_DIR, checks)
        scopes_run.append("fresh")
    if args.scope == "both":
        cross_scope_distinctness(checks)

    passed = sum(1 for c in checks if c["pass"])
    failed = len(checks) - passed
    summary = {"total": len(checks), "passed": passed, "failed": failed}

    if args.no_write:
        print(json.dumps(checks, indent=2, default=str))
        print("SUMMARY:", json.dumps(summary))
        sys.exit(0 if failed == 0 else 1)

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    result = {
        "generated_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "scope": [f"baseline C2 (reports/backtest_c2)",
                  f"fresh case (reports/fresh_case_skill_run)"],
        "checks": checks,
        "summary": summary,
        "files": {"script": "scripts/independent_verify.py",
                  "outputs": "reports/independent_verify/"},
    }
    (OUT_DIR / "verify_results.json").write_text(
        json.dumps(result, indent=2, default=str), encoding="utf-8")
    write_report(checks, summary, scopes_run)
    print(f"verify_results.json written to {OUT_DIR}")
    print(f"report written to {REPORT_PATH}")
    print(f"PASS {passed}/{len(checks)}  FAIL {failed}")
    return 0 if failed == 0 else 1


def write_report(checks, summary, scopes_run):
    """Write the human-readable evaluation table + methodology to docs/final_verification_report.md."""
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    now_utc = datetime.datetime.now(datetime.timezone.utc).isoformat()
    lines = []
    lines.append("# Independent Financial Verification Report (C4)")
    lines.append("")
    lines.append(f"Generated (UTC): {now_utc}")
    lines.append("")
    lines.append(f"Scopes verified: {', '.join(scopes_run)}")
    lines.append("")
    lines.append("## Methodology")
    lines.append("")
    lines.append("This report is produced by `scripts/independent_verify.py`, which recomputes")
    lines.append("every reference value from the raw CSV/JSON artifacts (daily portfolio values,")
    lines.append("per-period weights, transaction costs) using pandas/numpy only. **No backend")
    lines.append("engine module is imported or executed** - the point is independence.")
    lines.append("")
    lines.append("This is **independent verification**, distinct from the engine's own regression")
    lines.append("suite (`backend/tests/`), which is ordinary regression testing of the engine code.")
    lines.append("The checks below are written from scratch against the raw artifacts and are not")
    lines.append("derived from the engine's functions or its test assertions.")
    lines.append("")
    lines.append("Reference formulas (matching the conventions documented in each `run_meta.json`")
    lines.append("and `backend/app/services/backtest.py`, but computed here from raw data):")
    lines.append("")
    lines.append("| Quantity | Formula |")
    lines.append("|---|---|")
    lines.append("| Cumulative return | `V_final / V0 - 1` (V0 = first baseline point) |")
    lines.append("| CAGR (annualized return) | `(V_final / V0)^(252 / len(V)) - 1` |")
    lines.append("| Annualized volatility | `std(daily simple returns, ddof=1) * sqrt(252)` |")
    lines.append("| Sharpe (historical) | `mean(daily excess) * 252 / ann_vol` (rf = 0) |")
    lines.append("| Max drawdown | `min(V / cummax(V) - 1)` over the full series |")
    lines.append("| One-way turnover | `0.5 * sum_j |w_post_j - w_pre_j|` |")
    lines.append("| Transaction cost | `V_pre_i * sum_j c_j * |w_post_j - w_pre_j|` |")
    lines.append("| Post-cost value | `value_post_i = value_pre_i - cost_i` |")
    lines.append("| Period net return | `value_pre_{i+1} / value_post_i - 1` (after execution) |")
    lines.append("| Cost compounding | `net_final == gross_final - sum_i cost_i * growth_i` |")
    lines.append("")
    lines.append("Cost rates used in the cost checks:")
    lines.append("- **C2 baseline**: uniform rate implied by the period-0 establishment row")
    lines.append("  (`cost_0 = V0 * c * sum|w_post_0|` -> `c = cost_0 / V0 = 10 bps` for V0 = 1,000,000).")
    lines.append("- **Fresh case**: explicit per-ticker vector from `run_meta.json`")
    lines.append("  `inputs.cost_bps = [5, 8, 12, 6]` bps for [SPY, QQQ, GLD, AGG].")
    lines.append("")
    lines.append("### Tolerances")
    lines.append("")
    lines.append("| Check class | Tolerance | Justification |")
    lines.append("|---|---|---|")
    lines.append("| Money (`value_post == value_pre - cost`) | 0.02 abs | CSV money rounded to 4 dp -> error <= ~1e-4 |")
    lines.append("| Transaction cost | 0.01 abs | cost rounded to 4 dp; input rounding impact <= ~1e-6 |")
    lines.append("| Weight sum == 1 | 1e-5 | weights printed to ~10 significant digits |")
    lines.append("| Returns (period chain, cumulative) | 1e-4 | value rounding on ~1e6 scale -> return error ~1e-10 |")
    lines.append("| Turnover | 1e-4 | per-period recomputation |")
    lines.append("| Metrics (CAGR/vol/Sharpe/MDD) | 1e-4 | summary rounded to 6 dp; recomputed from full-precision series |")
    lines.append("| Final value | 0.01 abs | summary rounded to 2 dp |")
    lines.append("| Costs pct of capital | 1e-5 | costs rounded to 5 dp |")
    lines.append("| n_periods / structure | exact | row counts and schema |")
    lines.append("| Cost-compounding identity | 0.05 abs | sum over ~30 periods of cost (4 dp) * growth (~1-4) |")
    lines.append("")
    lines.append("## Evaluation Table")
    lines.append("")
    lines.append("| Case | Reference calculation | Actual result | Pass/Fail | Notes |")
    lines.append("|---|---|---|---|---|")
    for c in checks:
        actual = c["actual"]
        if isinstance(actual, (dict, list)):
            actual_s = json.dumps(actual, default=str)
        else:
            actual_s = str(actual)
        if len(actual_s) > 140:
            actual_s = actual_s[:137] + "..."
        verdict = "PASS" if c["pass"] else "**FAIL**"
        notes = c["notes"].replace("|", "/")
        case = c["case"].replace("|", "/")
        ref = c["reference"].replace("|", "/")
        lines.append(f"| {case} | {ref} | {actual_s} | {verdict} | {notes} |")
    lines.append("")
    lines.append("## Summary")
    lines.append("")
    lines.append(f"- Total checks: **{summary['total']}**")
    lines.append(f"- Passed: **{summary['passed']}**")
    lines.append(f"- Failed: **{summary['failed']}**")
    lines.append("")
    if summary["failed"] == 0:
        lines.append("**Verdict: ALL CHECKS PASS.** The C2 baseline and fresh-case outputs are")
        lines.append("internally consistent and reproduce the documented reference formulas")
        lines.append("within the stated tolerances. No fabricated or materially inconsistent")
        lines.append("financial results were found.")
    else:
        lines.append("**Verdict: FAILURES DETECTED** - see the rows marked FAIL above; a material")
        lines.append("failure was to be escalated to the project lead and no results modified.")
    lines.append("")
    lines.append("## Note on the cost-compounding identity")
    lines.append("")
    lines.append("The naive identity `net_final == gross_final - cumulative_costs` does not hold")
    lines.append("exactly: costs are deducted at each execution date and the residual cash keeps")
    lines.append("earning the portfolio return until the end. The exact identity is")
    lines.append("`net_final == gross_final - sum(cost_i * growth_i)`, where `growth_i` is the growth")
    lines.append("of $1 from the close of the period-i execution date to the end, measured along the")
    lines.append("cost-free gross daily curve. This property is present in the C2 baseline too; it is")
    lines.append("checked explicitly and the naive gap is reported for information only.")
    lines.append("")
    REPORT_PATH.write_text("\n".join(lines), encoding="utf-8")


if __name__ == "__main__":
    raise SystemExit(main())


