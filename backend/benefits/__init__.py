"""Credit-card benefit redemption tracker.

Separate from ``combine_statements.py``: the combined ledger strips dining /
Dunkin credits (and similar noise), so this package reads raw statement CSVs.
"""

from benefits.report import build_report

__all__ = ["build_report"]
