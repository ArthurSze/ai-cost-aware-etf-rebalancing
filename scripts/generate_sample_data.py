"""Standalone script to (re)generate the synthetic sample data set.

Usage:
    python scripts/generate_sample_data.py

The sample CSVs are SYNTHETIC, generated for UI testing only. They are
clearly labelled in data/sample/README.md and must never be presented as
real market data.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend.app.services.demo_data import ensure_sample_data  # noqa: E402

if __name__ == "__main__":
    created = ensure_sample_data()
    if created:
        print("Created sample files:", ", ".join(created))
    else:
        print("Sample files already exist — nothing to do.")
