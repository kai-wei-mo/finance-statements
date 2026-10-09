"""Load raw statement rows for benefit matching.

Unlike ``combine_statements.parse_*``, this keeps dining / Dunkin / Resy /
Global Entry credits and annual-fee lines. Card payments are still dropped.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

from combine_statements import (
    _clean_description,
    _parse_decimal,
    _parse_iso_date,
    _parse_mmddyyyy,
    _stem_key,
)
from paths import STATEMENTS_DIR

# Payments / transfers only — do not skip benefit credits.
PAYMENT_SKIP_SUBSTRINGS = (
    "mobile payment - thank you",
    "autopay payment - thank you",
    "payment thank you",
    "capital one mobile pymt",
    "capital one autopay pymt",
    "internet payment thank you",
    "american express transfer",
    "robinhood",
    "real time transfer",
)


@dataclass(frozen=True)
class Txn:
    date: date
    # Same sign convention as combine_statements: negative = spend, positive = credit.
    amount: Decimal
    description: str
    source: str  # statement stem, e.g. amex-gold


def _is_payment(desc: str) -> bool:
    dcf = desc.casefold()
    return any(s in dcf for s in PAYMENT_SKIP_SUBSTRINGS)


def _as_date(dt: datetime) -> date:
    return dt.date()


def parse_chase_credit(path: Path, source: str) -> list[Txn]:
    rows: list[Txn] = []
    with path.open(newline="", encoding="utf-8", errors="replace") as f:
        reader = csv.DictReader(f)
        for raw in reader:
            if not raw:
                continue
            d = _parse_mmddyyyy(raw.get("Transaction Date", "") or "")
            if d is None:
                continue
            amt = _parse_decimal(raw.get("Amount", "") or "")
            if amt is None or amt == 0:
                continue
            desc = _clean_description(raw.get("Description", "") or "")
            if _is_payment(desc):
                continue
            rows.append(Txn(date=_as_date(d), amount=amt, description=desc, source=source))
    return rows


def parse_amex(path: Path, source: str) -> list[Txn]:
    rows: list[Txn] = []
    with path.open(newline="", encoding="utf-8", errors="replace") as f:
        reader = csv.DictReader(f)
        for raw in reader:
            if not raw:
                continue
            d = _parse_mmddyyyy(raw.get("Date", "") or "")
            if d is None:
                continue
            amt = _parse_decimal(raw.get("Amount", "") or "")
            if amt is None or amt == 0:
                continue
            desc = _clean_description(raw.get("Description", "") or "")
            if _is_payment(desc):
                continue
            rows.append(Txn(date=_as_date(d), amount=-amt, description=desc, source=source))
    return rows


def parse_c1(path: Path, source: str) -> list[Txn]:
    rows: list[Txn] = []
    with path.open(newline="", encoding="utf-8", errors="replace") as f:
        reader = csv.DictReader(f)
        for raw in reader:
            if not raw:
                continue
            d = _parse_iso_date(raw.get("Transaction Date", "") or "")
            if d is None:
                continue
            debit = _parse_decimal(raw.get("Debit", "") or "")
            credit = _parse_decimal(raw.get("Credit", "") or "")
            if debit is not None and debit != 0:
                price = -debit
            elif credit is not None and credit != 0:
                price = credit
            else:
                continue
            desc = _clean_description(raw.get("Description", "") or "")
            if _is_payment(desc):
                continue
            rows.append(Txn(date=_as_date(d), amount=price, description=desc, source=source))
    return rows


def parse_bilt(path: Path, source: str) -> list[Txn]:
    rows: list[Txn] = []
    with path.open(newline="", encoding="utf-8", errors="replace") as f:
        reader = csv.DictReader(f)
        for raw in reader:
            if not raw:
                continue
            d = _parse_mmddyyyy(raw.get("Date", "") or "")
            if d is None:
                continue
            amt = _parse_decimal(raw.get("Amount", "") or "")
            if amt is None or amt == 0:
                continue
            desc = _clean_description(raw.get("Description", "") or "")
            if _is_payment(desc):
                continue
            rows.append(Txn(date=_as_date(d), amount=amt, description=desc, source=source))
    return rows


def parse_usbank(path: Path, source: str) -> list[Txn]:
    rows: list[Txn] = []
    with path.open(newline="", encoding="utf-8", errors="replace") as f:
        reader = csv.DictReader(f)
        for raw in reader:
            if not raw:
                continue
            d = _parse_iso_date(raw.get("Date", "") or "")
            if d is None:
                continue
            amt = _parse_decimal(raw.get("Amount", "") or "")
            if amt is None or amt == 0:
                continue
            desc = _clean_description(raw.get("Name", "") or "")
            if _is_payment(desc):
                continue
            rows.append(Txn(date=_as_date(d), amount=amt, description=desc, source=source))
    return rows


def load_txns_for_file(path: Path) -> list[Txn]:
    first, stem = _stem_key(path)
    if stem == "chase-debit":
        return []
    if first == "chase":
        return parse_chase_credit(path, stem)
    if first == "amex":
        return parse_amex(path, stem)
    if first == "c1":
        return parse_c1(path, stem)
    if first == "bilt":
        return parse_bilt(path, stem)
    if first == "usbank":
        return parse_usbank(path, stem)
    return []


def collect_txns(statements_dir: Path | None = None) -> list[Txn]:
    root = statements_dir or STATEMENTS_DIR
    if not root.is_dir():
        return []
    paths = sorted(
        p for p in root.iterdir() if p.is_file() and p.suffix.lower() == ".csv"
    )
    out: list[Txn] = []
    for p in paths:
        out.extend(load_txns_for_file(p))
    return out
