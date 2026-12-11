# etf-portfolio-rebalancing — Skill README

Reusable WorkSwarm Skill for the **AI-Based Cost-Aware ETF Portfolio
Rebalancing System** (IEDA4000H final-year research project).

Read `SKILL.md` for the full documentation: purpose and use cases, scope and
limitations, required inputs, optional parameters, expected outputs,
dependencies, step-by-step procedure, financial conventions, data validation,
independent verification, failure handling, reproduction steps and examples of
valid user requests.

## Quick start

From the project repository root (Python 3.12.12 venv):

```bat
.venv\Scripts\python skills\etf-portfolio-rebalancing\scripts\run_case.py --help
```

Example (fresh case, backtest mode):

```bat
.venv\Scripts\python skills\etf-portfolio-rebalancing\scripts\run_case.py ^
  --mode backtest --tickers SPY QQQ GLD AGG --capital 500000 ^
  --gamma 5 --tau 2 --cost-bps 20 --end-date 2024-12-31 ^
  --out-dir reports\fresh_case_skill_run
```

## Structure

```
etf-portfolio-rebalancing/
├── SKILL.md                # full skill documentation (13 sections)
├── README.md               # this file
└── scripts/
    └── run_case.py         # runner executing the real C1/C2 engine for a case
```

## Dependencies

- The project repository checkout (engine under `backend/app/services/` and
  bundled real historical data under `data/market/`).
- Python **3.12.12** with the pinned requirements installed
  (`requirements.txt`). No network needed to run a case.

This Skill drives an **offline historical research experiment** — it is not
live trading software and must never be presented as such.
