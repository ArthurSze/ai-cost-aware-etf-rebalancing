# Sample Data (SYNTHETIC — UI testing only)

These CSV files contain **synthetic, randomly generated price series**.
They are NOT real market data and must never be presented as investment
performance. Tickers are used only as convenient labels.

- Tickers: SPY, QQQ, IWM, EFA, GLD, AGG
- Period: 2023-01-02 to 2025-11-28 (business days)
- Generation: geometric random walk with per-asset drift/volatility and
  a shared market factor (seed 4000), starting price 100 per ETF.
- Purpose: exercise the UI, charts, upload flow and validation logic.
- Illustrative cost assumption used by dashboard demo: 10.0 bps
