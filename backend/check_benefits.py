#!/usr/bin/env python3
"""Checklist of credit-card benefit redemptions vs monthly/half/annual caps.

Reads raw statement CSVs (not statement.out.csv — that file drops dining/Dunkin
credits). Writes output/benefits.json and prints a text checklist.

    cd backend
    ./venv/bin/python3 check_benefits.py
"""

from __future__ import annotations

import argparse
import sys
from datetime import date
from pathlib import Path

from benefits.report import build_report, format_report, write_json


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--statements",
        type=Path,
        default=None,
        help="Statements directory (default: paths.STATEMENTS_DIR)",
    )
    parser.add_argument(
        "--json-out",
        type=Path,
        default=None,
        help="Write JSON here (default: output/benefits.json)",
    )
    parser.add_argument("--as-of", type=str, default=None, help="YYYY-MM-DD (default: today)")
    args = parser.parse_args()
    today = date.fromisoformat(args.as_of) if args.as_of else date.today()
    report = build_report(statements_dir=args.statements, today=today)
    if not report["cards"]:
        print("No catalogued credit-card statements found.", file=sys.stderr)
        sys.exit(1)
    text = format_report(report)
    sys.stdout.write(text)
    out = write_json(report, args.json_out)
    print(f"Wrote {out}", file=sys.stderr)


if __name__ == "__main__":
    main()
