# Demonstration Checklist — Five-Minute Walkthrough

**Project:** AI-Based Cost-Aware ETF Portfolio Rebalancing System (IEDA4000H)
Use with `docs/demo_script.md`. Tick each item as it is completed.

## Pre-demo preparation

- [ ] Server starts via `run.bat` (or the uvicorn command) with no errors.
- [ ] `http://127.0.0.1:8000` opens the dashboard; top bar shows
      `RESEARCH DEMO — NOT LIVE TRADING` and `Engine: C3 wired`.
- [ ] `GET /api/health` returns `{"status":"ok",...}`.
- [ ] Optimize / Backtest / Compare pages render without console errors.
- [ ] Real data present: `data/market/*.csv` (6 tickers) + `provenance.json`.

## Segment 1 (0:00–0:40) — Problem & objective

- [ ] Dashboard visible; banner + badges pointed out.
- [ ] One-sentence financial task stated (quarterly cost-aware rebalancing).
- [ ] Research questions RQ1/RQ2/RQ3 named.
- [ ] "Offline research experiment, not live trading" stated.

## Segment 2 (0:40–1:30) — Architecture & data

- [ ] `GET /api/meta` returns engine_status all ready, market_is_real=true.
- [ ] Disclosures list shown (5 items).
- [ ] Universe/dates/price basis stated (6 ETFs, 2015-01-02..2025-12-30,
      adjusted closes).
- [ ] Sample-data labelling mentioned (synthetic, UI testing only).

## Segment 3 (1:30–2:30) — Cost-aware optimization

- [ ] Optimize page: tickers SPY QQQ IWM EFA GLD AGG, γ=2, τ=1, 10 bps,
      $1,000,000.
- [ ] Run returns 200 with solver CLARABEL.
- [ ] Target weights sum to 1; all long-only.
- [ ] Trade table shows legs, notional, one-way turnover, realized cost
      (`V·Σcᵢ|Δwᵢ|`, never scaled by τ).
- [ ] Expected return / volatility KPIs and disclosures displayed.

## Segment 4 (2:30–3:30) — Backtest & comparison

- [ ] Backtest page: cost_aware, $1M, 10 bps, γ=2, τ=1 → 31 periods.
- [ ] Net KPIs match summary.csv: CAGR 0.207292, Sharpe 0.970924,
      max DD −0.356863, final $4,296,067.33.
- [ ] Net vs gross NAV chart renders.
- [ ] Compare page: four strategies on identical dates; net/gross toggle
      works; turnover/cost table (cost_aware 5.448711 vs buy_hold 0.5).

## Segment 5 (3:30–4:20) — Sensitivity & financial checks

- [ ] Cost tab: 5/10/20/30/50 bps — turnover falls 5.53→4.31, CAGR ≈0.20.
- [ ] Gamma tab: 1/2/5/7/10 — CAGR 0.222→0.133, vol 0.229→0.137.
- [ ] Checks stated: weights sum, long-only, cost formula, signal<execution,
      no look-ahead, net=gross−costs, aligned dates.
- [ ] `docs/final_verification_report.md` referenced as independent evidence.

## Segment 6 (4:20–5:00) — Skill, fresh case, contribution

- [ ] SKILL.md shown (frontmatter name/description + 13 sections).
- [ ] `run_case.py --help` or the example command shown.
- [ ] Fresh-case outputs shown: `reports/fresh_case_skill_run/` summary +
      `run_meta.json` (SPY/QQQ/GLD/AGG, γ=3, τ=2, costs 5/8/12/6 bps, $2.5M,
      end 2024-12-31).
- [ ] `evidence/fresh_case_run.txt` shown (real commands, outputs, ≥3
      spot-checks).
- [ ] openJiuwen link stated:
      https://github.com/openJiuwen-ai/jiuwenswarm

## Fallbacks

- [ ] If the server is down: start it and re-check health before continuing.
- [ ] If an endpoint errors: show the JSON error envelope (validation, not
      fabrication) and explain the constraint that triggered it.
- [ ] If a chart does not render: confirm the page's data call succeeded;
      resize/refresh; do not claim results that are not displayed.
