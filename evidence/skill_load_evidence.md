# Evidence — Skill Load & Execution Records (Stage C4, Workstream G)

Compact record of actual WorkSwarm use. Screenshots could not be captured in
this headless environment; per the C4 requirements this document records the
real operations with timestamps and tool outputs, and provides exact
instructions for capturing local screenshots.

## 1. Skill created and authored (project path)

- `skills/etf-portfolio-rebalancing/SKILL.md` (YAML frontmatter:
  `name: etf-portfolio-rebalancing` + `description: ...`)
- `skills/etf-portfolio-rebalancing/scripts/run_case.py` (modes
  optimize/backtest/compare)
- `skills/etf-portfolio-rebalancing/README.md`
- Smoke test: `run_case.py --mode backtest --tickers SPY QQQ GLD AGG
  --capital 500000 --gamma 5 --tau 2 --cost-bps 20 --end-date 2024-12-31
  --out-dir reports/_skill_smoke` → **exit 0**, wrote
  backtest_result.json / daily_values.csv / period_results.csv /
  run_meta.json / summary.csv. (Smoke dir removed after the check.)

## 2. Skill installed into the global skills directory

- Mirrored to `C:\Users\user\.jiuwenswarm\agent\workspace\skills\
  etf-portfolio-rebalancing\` (SKILL.md + README.md + scripts/run_case.py);
  `__pycache__` removed from the mirror.

## 3. Skill loaded through the WorkSwarm Skill interface

- Tool: `skill_tool(skill_name="etf-portfolio-rebalancing")`
- Result: returned the full SKILL.md (frontmatter + all 13 sections) and the
  directory tree `etf-portfolio-rebalancing/{SKILL.md, scripts/run_case.py}`
  — **load verified** (the interface can read and enumerate the Skill).

## 4. Fresh-case execution (clean context, Leader-approved plan)

- Plan approved 2026-12-11 16:15 (proposal at
  team-workspace/artifacts/docs/fresh_case_plan_proposal.md; DM approval
  recorded in the session transcript).
- Command: `.venv\Scripts\python skills\etf-portfolio-rebalancing\scripts\
  run_case.py --mode compare --tickers SPY QQQ GLD AGG --capital 2500000
  --gamma 3 --tau 2 --cost-bps 5 --cost-bps 8 --cost-bps 12 --cost-bps 6
  --end-date 2024-12-31 --sensitivity --out-dir reports/fresh_case_skill_run`
  → **exit 0**.
- Outputs: reports/fresh_case_skill_run/ (compare_result.json,
  strategies_summary.csv, summary.csv, period_results.csv, daily_values.csv,
  sensitivity.json, run_meta.json).
- 6 independent spot-checks, all PASS — see `evidence/fresh_case_run.txt`.

## 5. Regression suite

- `.venv\Scripts\python -m pytest backend/tests -q` → **88 passed, 1 warning,
  exit 0** — see `evidence/regression_suite_run.txt`.

## 6. Screenshot instructions (if screenshots are required)

The web app runs at http://127.0.0.1:8000. To capture local screenshots:

1. Start the app: `run.bat` (or `.venv\Scripts\python -m uvicorn
   backend.app.main:app --host 127.0.0.1 --port 8000`).
2. Open http://127.0.0.1:8000 in a browser, press Win+Shift+S (Snipping
   Tool) and capture: (a) the Dashboard with the "RESEARCH DEMO — NOT LIVE
   TRADING" banner; (b) the Optimize page with a completed run (weights donut
   + trade table + realized cost); (c) the Compare page with the four-strategy
   net/gross tables; (d) the project tree with
   `skills/etf-portfolio-rebalancing/SKILL.md` open in an editor.
3. Save as PNG under `evidence/screenshots/` (create the folder if missing).
4. Optionally capture the Skill load: in the WorkSwarm UI, open the Skill
   browser, select `etf-portfolio-rebalancing` and screenshot its description
   and file list.
