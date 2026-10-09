#!/usr/bin/env python3
"""
Financial visualizer for finances2 combined statement.

Reads ``output/statement.out.csv`` (date, price, description, category), converts
``price`` to the legacy ``Amount`` convention (positive = spend), then runs the
same monthly and overall charts as the original finances visualizer.

**Output:** PNG files are written to ``output/visualizations/``.

Run from ``finances2/backend``: ``./venv/bin/python3 visualizer.py``
Optionally: ``python3 visualizer.py /path/to/statement.csv``

Interactive explorer (FastAPI + React)::

    ./venv/bin/uvicorn explorer.api:app --reload --port 8000
    # then from finances2/frontend: npm install && npm run dev
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

# Writable Matplotlib config (avoids failures when ~/.matplotlib is not writable).
_script_dir = Path(__file__).resolve().parent
_mpl_dir = _script_dir / ".mplconfig"
_mpl_dir.mkdir(parents=True, exist_ok=True)
os.environ.setdefault("MPLCONFIGDIR", str(_mpl_dir))

import matplotlib

matplotlib.use("Agg")

from data_loader import DataLoader
from monthly_visualizer import MonthlyVisualizer
from overall_visualizer import OverallVisualizer
from paths import OUTPUT_CSV, VISUALIZATIONS_DIR


def main() -> None:
    default_csv = OUTPUT_CSV
    csv_path = Path(sys.argv[1]).expanduser() if len(sys.argv) > 1 else default_csv
    output_dir = VISUALIZATIONS_DIR
    output_dir.mkdir(parents=True, exist_ok=True)

    loader = DataLoader(csv_path)
    df = loader.load()
    if df.empty:
        print("No data loaded, aborting.")
        return

    monthly_viz = MonthlyVisualizer(str(output_dir))
    overall_viz = OverallVisualizer(str(output_dir))

    months = sorted(df["Month"].unique())
    print(f"Found {len(months)} months: {[str(m) for m in months]}")
    for month in months:
        monthly_viz.create(str(month), df)

    overall_viz.create(df)
    print("All visualizations complete.")
    print(f"Charts directory: {output_dir.resolve()}")


if __name__ == "__main__":
    main()
