"""Fetch real historical daily adjusted close prices for the confirmed ETF
universe (2015-01-01 to 2025-12-31) from Yahoo Finance (yfinance).

Outputs:
  data/market/{TICKER}.csv       Date + Close (adjusted close)
  data/market/provenance.json    retrieval metadata, tickers, period, settings

The confirmed research configuration requires real market data for the six
ETFs. This script is the transparent retrieval path; if a ticker is
unavailable the script reports it and does NOT substitute anything silently.
"""
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend.app.core.config import MARKET_DIR, SAMPLE_TICKERS  # noqa: E402

TICKERS = SAMPLE_TICKERS
START = "2015-01-01"
END = "2025-12-31"


def fetch_ticker(ticker: str) -> pd.DataFrame:
    import yfinance as yf

    t = yf.Ticker(ticker)
    hist = t.history(start=START, end=END, auto_adjust=True)
    if hist is None or hist.empty:
        return pd.DataFrame()
    out = pd.DataFrame({"Date": hist.index.strftime("%Y-%m-%d"), "Close": hist["Close"].round(6)})
    return out


def main() -> None:
    MARKET_DIR.mkdir(parents=True, exist_ok=True)
    results: dict[str, dict] = {}
    frames: dict[str, pd.DataFrame] = {}

    for tk in TICKERS:
        df = fetch_ticker(tk)
        if df.empty:
            results[tk] = {"fetched": False, "rows": 0, "note": "no data returned by provider"}
            print(f"{tk}: NO DATA")
            continue
        df.to_csv(MARKET_DIR / f"{tk}.csv", index=False)
        parsed = pd.to_datetime(df["Date"])
        missing = int(df["Close"].isna().sum())
        results[tk] = {
            "fetched": True,
            "rows": len(df),
            "start": parsed.min().strftime("%Y-%m-%d"),
            "end": parsed.max().strftime("%Y-%m-%d"),
            "missing_close": missing,
        }
        frames[tk] = df.set_index(pd.to_datetime(df["Date"]))["Close"]
        print(f"{tk}: {len(df)} rows, {results[tk]['start']} -> {results[tk]['end']}")

    if frames:
        matrix = pd.concat(frames, axis=1).sort_index()
        common = matrix.dropna(how="any")
        provenance = {
            "provider": "Yahoo Finance via yfinance",
            "retrieval_utc": datetime.now(timezone.utc).isoformat(),
            "tickers": TICKERS,
            "period_requested": {"start": START, "end": END},
            "price_type": "daily adjusted close (auto_adjust=True: splits + dividends)",
            "per_ticker": results,
            "alignment": {
                "n_tickers_with_data": len(frames),
                "common_date_rows": int(len(common)),
                "full_matrix_rows": int(len(matrix)),
                "note": "Engine aligns on common trading dates (inner join) — see docs/financial_decisions.md",
            },
            "limitations": [
                "Yahoo Finance is a free, unofficial source; verify against a licensed feed before any real use.",
                "Holidays/session differences between ETFs create non-common dates that are excluded from alignment.",
            ],
        }
        (MARKET_DIR / "provenance.json").write_text(json.dumps(provenance, indent=2), encoding="utf-8")

        total_missing = sum(v.get("missing_close", 0) for v in results.values())
        print("\nSUMMARY: tickers_with_data=%d common_rows=%d total_missing=%d" % (len(frames), len(common), total_missing))
        print("provenance written to data/market/provenance.json")

        if len(frames) < len(TICKERS):
            print("\nLIMITATION: some tickers are unavailable. A justified adjustment is required "
                  "before using this universe; see provenance and report to the user.")


if __name__ == "__main__":
    main()
