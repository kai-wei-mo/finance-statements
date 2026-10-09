#!/usr/bin/env python3
"""
Read all CSV files from statements/, normalize to date/price/description/category,
and write output/statement.out.csv sorted by date then description.

After categorize/sort:

1. **Replacements** — each subdirectory of ``statements/replacements/`` that contains
   ``targets.csv``: every target row must match a statement row (same date, price,
   description, category); those rows are removed. If ``replacement.csv`` exists in the
   same directory, its rows are appended. If it is absent, the bundle is delete-only.
   Missing target rows cause exit with an error.

2. **Refunds** — each ``statements/refunds/*.csv``: same strict match-and-delete as
   before (no replacement file).

Output is written only after both steps succeed.

Paths come from ``paths.py`` (override with FINANCES_*_DIR env vars).
"""

from __future__ import annotations

import csv
import html
import json
import sys
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

from paths import (
    CATEGORY_MAP_PATH,
    OUTPUT_CSV as OUTPUT_PATH,
    RENAME_MAP_PATH,
    REFUNDS_DIR,
    REPLACEMENTS_DIR,
    STATEMENTS_DIR,
)

# Skip card-payment / transfer noise (case-insensitive substring match).
C1_SKIP_DESCRIPTION_SUBSTRINGS = (
    "capital one mobile pymt",
    "capital one autopay pymt",
    "capital one member fee",
)
CHASE_CREDIT_SKIP_IF_DESCRIPTION_CONTAINS = "payment thank you"
USBANK_SKIP_DESCRIPTION_SUBSTRINGS = (
    "internet payment thank you",
    "payment thank you",
)
# Case-insensitive substring: row is skipped (no JSON entry needed).
AMEX_SKIP_DESCRIPTION_SUBSTRINGS = (
    "mobile payment - thank you",
    "autopay payment - thank you",
    "amex dining credit",
)
# Dropped from every source (case-insensitive substring on cleaned description).
GLOBAL_DESCRIPTION_SKIP_SUBSTRINGS = (
    "american express transfer",
    "robinhood",
    "real time transfer",
)

# Values allowed in description_categories.json (output may also use "foo" for unmapped rows).
CANONICAL_CATEGORIES = frozenset(
    {
        "payroll",
        "beauty/cosmetic/fashion",
        "entertainment",
        "grocery",
        "restaurant",
        "food delivery",
        "health/fitness",
        "housing/rent/furniture",
        "shopping/retail",
        "transportation",
        "subscriptions",
    }
)


@dataclass(frozen=True)
class Row:
    date: datetime  # date only, midnight
    price: Decimal
    description: str
    category: str
    sort_description: str  # normalized for within-day sort
    payroll_source: bool = False  # chase-debit CREDIT; keep payroll category after renames


def _parse_decimal(s: str) -> Decimal | None:
    s = (s or "").strip()
    if not s:
        return None
    s = s.replace(",", "")
    try:
        return Decimal(s)
    except InvalidOperation:
        return None


def _parse_mmddyyyy(s: str) -> datetime | None:
    s = (s or "").strip()
    if not s:
        return None
    for fmt in ("%m/%d/%Y", "%m/%d/%y"):
        try:
            return datetime.strptime(s, fmt).replace(hour=0, minute=0, second=0, microsecond=0)
        except ValueError:
            continue
    return None


def _parse_iso_date(s: str) -> datetime | None:
    s = (s or "").strip()
    if not s:
        return None
    for fmt in ("%Y-%m-%d", "%Y/%m/%d"):
        try:
            return datetime.strptime(s, fmt).replace(hour=0, minute=0, second=0, microsecond=0)
        except ValueError:
            continue
    return None


def _clean_description(s: str) -> str:
    s = (s or "").strip().strip('"')
    return html.unescape(s)


def _skip_global_noise_description(desc: str) -> bool:
    """Shared noise: Amex↔bank transfers, broker sweeps, etc."""
    dcf = desc.casefold()
    return any(s in dcf for s in GLOBAL_DESCRIPTION_SKIP_SUBSTRINGS)


def _stem_key(path: Path) -> tuple[str, str]:
    """Return (first_hyphen_segment_lower, full_stem_lower) for routing."""
    stem = path.stem.lower()
    first = stem.split("-", 1)[0] if stem else ""
    return first, stem


def parse_chase_credit(path: Path) -> list[Row]:
    rows: list[Row] = []
    with path.open(newline="", encoding="utf-8", errors="replace") as f:
        reader = csv.DictReader(f)
        for raw in reader:
            if not raw:
                continue
            d = _parse_mmddyyyy(raw.get("Transaction Date", "") or "")
            if d is None:
                continue
            amt = _parse_decimal(raw.get("Amount", "") or "")
            if amt is None:
                continue
            desc = _clean_description(raw.get("Description", "") or "")
            if CHASE_CREDIT_SKIP_IF_DESCRIPTION_CONTAINS in desc.casefold():
                continue
            if _skip_global_noise_description(desc):
                continue
            rows.append(
                Row(
                    date=d,
                    price=amt,
                    description=desc,
                    category="foo",
                    sort_description=desc.casefold(),
                )
            )
    return rows


def parse_chase_debit(path: Path) -> list[Row]:
    rows: list[Row] = []
    with path.open(newline="", encoding="utf-8", errors="replace") as f:
        reader = csv.DictReader(f)
        for raw in reader:
            if not raw:
                continue
            details = (raw.get("Details") or "").strip().upper()
            desc = _clean_description(raw.get("Description", "") or "")
            # Primary rule is still CREDIT-only, but keep rent-, gym-, and bill-related DEBITs.
            desc_cf = desc.casefold()
            if (
                details != "CREDIT"
                and "locations proper" not in desc_cf
                and "horizon-fund-nt" not in desc_cf
                and "official checks" not in desc_cf
                and "withdrawal" not in desc_cf
                and "ffc south loop" not in desc_cf
                and not (desc_cf.startswith("att") and "payment" in desc_cf)
            ):
                continue
            d = _parse_mmddyyyy(raw.get("Posting Date", "") or "")
            if d is None:
                continue
            amt = _parse_decimal(raw.get("Amount", "") or "")
            if amt is None:
                continue
            if _skip_global_noise_description(desc):
                continue
            is_payroll_row = details == "CREDIT"
            rows.append(
                Row(
                    date=d,
                    price=amt,
                    description=desc,
                    category="payroll" if is_payroll_row else "foo",
                    sort_description=desc.casefold(),
                    payroll_source=is_payroll_row,
                )
            )
    return rows


def parse_amex(path: Path) -> list[Row]:
    """
    Amex exports: purchases typically positive, credits/payments negative.
    Align with Chase cards: spend negative, credits positive.
    """
    rows: list[Row] = []
    with path.open(newline="", encoding="utf-8", errors="replace") as f:
        reader = csv.DictReader(f)
        for raw in reader:
            if not raw:
                continue
            d = _parse_mmddyyyy(raw.get("Date", "") or "")
            if d is None:
                continue
            amt = _parse_decimal(raw.get("Amount", "") or "")
            if amt is None:
                continue
            desc = _clean_description(raw.get("Description", "") or "")
            dcf = desc.casefold()
            if _skip_global_noise_description(desc):
                continue
            if any(s in dcf for s in AMEX_SKIP_DESCRIPTION_SUBSTRINGS):
                continue
            rows.append(
                Row(
                    date=d,
                    price=-amt,
                    description=desc,
                    category="foo",
                    sort_description=desc.casefold(),
                )
            )
    return rows


def parse_c1(path: Path) -> list[Row]:
    """Capital One: Debit column = spend, Credit column = payment/refund."""
    rows: list[Row] = []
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
            dcf = desc.casefold()
            if _skip_global_noise_description(desc):
                continue
            if any(s in dcf for s in C1_SKIP_DESCRIPTION_SUBSTRINGS):
                continue
            rows.append(
                Row(
                    date=d,
                    price=price,
                    description=desc,
                    category="foo",
                    sort_description=desc.casefold(),
                )
            )
    return rows


def parse_usbank(path: Path) -> list[Row]:
    """
    US Bank credit export: Date (YYYY-MM-DD), Transaction (CREDIT/DEBIT), Name, Memo, Amount.
    Amounts are signed like Chase credit (negative = spend); zero-amount rows are skipped.
    """
    rows: list[Row] = []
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
            dcf = desc.casefold()
            if _skip_global_noise_description(desc):
                continue
            dcf_norm = " ".join(dcf.split())
            if any(s in dcf_norm for s in USBANK_SKIP_DESCRIPTION_SUBSTRINGS):
                continue
            rows.append(
                Row(
                    date=d,
                    price=amt,
                    description=desc,
                    category="foo",
                    sort_description=desc.casefold(),
                )
            )
    return rows


def parse_bilt(path: Path) -> list[Row]:
    """
    Bilt manual export: Date (MM/DD/YYYY), Description, Amount.
    Amounts are signed like Chase credit (negative = spend); zero-amount rows are skipped.
    """
    rows: list[Row] = []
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
            if _skip_global_noise_description(desc):
                continue
            rows.append(
                Row(
                    date=d,
                    price=amt,
                    description=desc,
                    category="foo",
                    sort_description=desc.casefold(),
                )
            )
    return rows


def load_rows_for_file(path: Path) -> list[Row]:
    first, stem = _stem_key(path)
    if stem == "chase-debit":
        return parse_chase_debit(path)
    if first == "chase":
        return parse_chase_credit(path)
    if first == "amex":
        return parse_amex(path)
    if first == "c1":
        return parse_c1(path)
    if first == "bilt":
        return parse_bilt(path)
    if first == "usbank":
        return parse_usbank(path)
    raise ValueError(f"Unsupported statement file (no parser): {path.name}")


def collect_all_rows() -> list[Row]:
    if not STATEMENTS_DIR.is_dir():
        raise FileNotFoundError(f"Statements directory not found: {STATEMENTS_DIR}")
    paths = sorted(
        p
        for p in STATEMENTS_DIR.iterdir()
        if p.is_file() and p.suffix.lower() in (".csv",)
    )
    if not paths:
        return []
    out: list[Row] = []
    for p in paths:
        out.extend(load_rows_for_file(p))
    return out


def sort_key(r: Row) -> tuple[datetime, str]:
    return (r.date, r.sort_description)


def load_description_rename_rules(path: Path) -> dict[str, list[str]]:
    if not path.is_file():
        return {}
    with path.open(encoding="utf-8") as f:
        raw = json.load(f)
    if not isinstance(raw, dict):
        raise ValueError(f"{path} must be a JSON object (canonical name -> list of substrings)")
    out: dict[str, list[str]] = {}
    for canonical, needles in raw.items():
        if not isinstance(canonical, str) or not canonical.strip():
            continue
        if not isinstance(needles, list):
            raise ValueError(f"{path}: value for {canonical!r} must be a list of strings")
        cleaned: list[str] = []
        for n in needles:
            if isinstance(n, str) and n.strip():
                cleaned.append(n.strip())
        if cleaned:
            out[canonical.strip()] = cleaned
    return out


def _longest_matching_needle_for_rule(description: str, needles: list[str]) -> tuple[int, str]:
    """
    For one canonical's needle list, return (length, needle) of the longest needle
    that appears as a case-insensitive substring of description. (0, "") if none.
    """
    hay = description.casefold()
    best_len = 0
    best_needle = ""
    for needle in needles:
        ncf = needle.casefold()
        if not ncf:
            continue
        if ncf not in hay:
            continue
        L = len(needle)
        if L > best_len or (L == best_len and needle < best_needle):
            best_len = L
            best_needle = needle
    return best_len, best_needle


def _rename_hits(description: str, rules: dict[str, list[str]]) -> list[tuple[str, int, str]]:
    """Each matching rule as (canonical, longest_needle_len, longest_needle)."""
    hits: list[tuple[str, int, str]] = []
    for canonical, needles in rules.items():
        L, needle = _longest_matching_needle_for_rule(description, needles)
        if L > 0:
            hits.append((canonical, L, needle))
    return hits


def _choose_canonical_by_longest_needle(hits: list[tuple[str, int, str]]) -> str:
    """Prefer longest matching needle; tie-break by canonical name (case-insensitive)."""
    return max(hits, key=lambda h: (h[1], h[0].casefold()))[0]


def apply_description_renames(rows: list[Row], rules: dict[str, list[str]]) -> list[Row]:
    if not rules:
        return rows
    out: list[Row] = []
    for r in rows:
        hits = _rename_hits(r.description, rules)
        if not hits:
            out.append(r)
            continue
        chosen = _choose_canonical_by_longest_needle(hits)
        if len(hits) > 1:
            detail = ", ".join(f"{c!r} (needle {n!r}, len={L})" for c, L, n in hits)
            print(
                "WARNING: description matches multiple rename rules; "
                f"using longest needle -> {chosen!r}. original={r.description!r} | {detail}",
                file=sys.stderr,
            )
        new_desc = chosen
        out.append(
            Row(
                date=r.date,
                price=r.price,
                description=new_desc,
                category=r.category,
                sort_description=new_desc.casefold(),
                payroll_source=r.payroll_source,
            )
        )
    return out


def load_description_categories(path: Path) -> dict[str, str]:
    if not path.is_file():
        raise FileNotFoundError(f"Category map not found: {path}")
    with path.open(encoding="utf-8") as f:
        raw = json.load(f)
    if not isinstance(raw, dict):
        raise ValueError(f"{path} must be a JSON object (canonical name -> category string)")
    out: dict[str, str] = {}
    for k, v in raw.items():
        if not isinstance(k, str) or not isinstance(v, str):
            raise ValueError(f"{path}: keys and values must be strings")
        k, v = k.strip(), v.strip()
        if not k:
            continue
        if v not in CANONICAL_CATEGORIES:
            raise ValueError(f"{path}: unknown category for {k!r}: {v!r}")
        out[k] = v
    return out


def assert_rename_and_category_keys_match(
    rename_rules: dict[str, list[str]], category_map: dict[str, str]
) -> None:
    rk = set(rename_rules.keys())
    ck = set(category_map.keys())
    if rk == ck:
        return
    only_rename = sorted(rk - ck, key=str.casefold)
    only_cat = sorted(ck - rk, key=str.casefold)
    msg = [
        "description_renames.json and description_categories.json must have identical key sets.",
    ]
    if only_rename:
        msg.append(f"Only in description_renames.json ({len(only_rename)}): {only_rename[:30]!r}")
        if len(only_rename) > 30:
            msg.append("...")
    if only_cat:
        msg.append(f"Only in description_categories.json ({len(only_cat)}): {only_cat[:30]!r}")
        if len(only_cat) > 30:
            msg.append("...")
    raise SystemExit("\n".join(msg))


def apply_row_categories(rows: list[Row], category_map: dict[str, str]) -> list[Row]:
    out: list[Row] = []
    for r in rows:
        if r.payroll_source:
            cat = "payroll"
        elif r.description in category_map:
            cat = category_map[r.description]
        else:
            cat = "foo"
        out.append(
            Row(
                date=r.date,
                price=r.price,
                description=r.description,
                category=cat,
                sort_description=r.sort_description,
                payroll_source=r.payroll_source,
            )
        )
    return out


def _parse_refund_csv_row(
    cells: list[str], source: Path, line_no: int
) -> tuple[str, Decimal, str, str]:
    """One refund row: (date YYYY-MM-DD, price, description, category)."""
    if len(cells) < 4:
        raise SystemExit(f"{source}:{line_no}: expected at least 4 columns, got {cells!r}")
    date_raw = cells[0].strip()
    dt = _parse_iso_date(date_raw) or _parse_mmddyyyy(date_raw)
    if dt is None:
        raise SystemExit(f"{source}:{line_no}: bad date {date_raw!r}")
    price = _parse_decimal(cells[1].strip())
    if price is None:
        raise SystemExit(f"{source}:{line_no}: bad amount {cells[1]!r}")
    desc = _clean_description(cells[2])
    cat = cells[3].strip()
    return (dt.strftime("%Y-%m-%d"), price, desc, cat)


def _load_refund_csv(path: Path) -> list[tuple[str, Decimal, str, str]]:
    rows: list[tuple[str, Decimal, str, str]] = []
    with path.open(newline="", encoding="utf-8", errors="replace") as f:
        reader = csv.reader(f)
        for line_no, raw in enumerate(reader, start=1):
            if not raw or all(not (c or "").strip() for c in raw):
                continue
            if len(raw) >= 4 and raw[0].strip().lower() == "date" and "description" in raw[2].lower():
                continue
            rows.append(_parse_refund_csv_row(raw, path, line_no))
    return rows


def _row_matches_refund_tuple(r: Row, t: tuple[str, Decimal, str, str]) -> bool:
    ds, amt, desc, cat = t
    return r.date.strftime("%Y-%m-%d") == ds and r.price == amt and r.description == desc and r.category == cat


def _row_from_statement_tuple(t: tuple[str, Decimal, str, str]) -> Row:
    """Build a Row from a (date, price, description, category) tuple (e.g. replacement.csv)."""
    ds, price, desc, cat = t
    d = _parse_iso_date(ds) or _parse_mmddyyyy(ds)
    if d is None:
        raise SystemExit(f"replacement row: bad date {ds!r}")
    return Row(
        date=d,
        price=price,
        description=desc,
        category=cat,
        sort_description=desc.casefold(),
        payroll_source=False,
    )


def apply_replacement_bundles(rows: list[Row], replacements_root: Path) -> list[Row]:
    """
    Each child directory of replacements_root with a ``targets.csv``:
    remove every target row from ``rows`` (must exist or error). If ``replacement.csv``
    exists, append those rows; if absent, delete-only for that bundle.
    """
    if not replacements_root.is_dir():
        return rows
    remaining: list[Row] = list(rows)
    for subdir in sorted(p for p in replacements_root.iterdir() if p.is_dir()):
        targets_path = subdir / "targets.csv"
        if not targets_path.is_file():
            continue
        wanted = _load_refund_csv(targets_path)
        if not wanted:
            continue
        for want in wanted:
            idx = next(
                (i for i, r in enumerate(remaining) if _row_matches_refund_tuple(r, want)),
                None,
            )
            if idx is None:
                ds, p, d, c = want
                raise SystemExit(
                    f"Replacement bundle {subdir.name}: no matching statement row for "
                    f"date={ds} price={p} description={d!r} category={c!r}"
                )
            remaining.pop(idx)
        repl_path = subdir / "replacement.csv"
        if repl_path.is_file():
            for tup in _load_refund_csv(repl_path):
                remaining.append(_row_from_statement_tuple(tup))
    return remaining


def apply_refund_deletions(rows: list[Row], refunds_dir: Path) -> list[Row]:
    """
    For each *.csv in refunds_dir (sorted by name): every row in that file must
    match exactly one remaining combined row (date, price, description, category);
    those rows are removed. If any row in a refund file has no match, exit with error.
    """
    if not refunds_dir.is_dir():
        return rows
    paths = sorted(p for p in refunds_dir.iterdir() if p.is_file() and p.suffix.lower() == ".csv")
    if not paths:
        return rows
    remaining: list[Row] = list(rows)
    for path in paths:
        wanted = _load_refund_csv(path)
        if not wanted:
            continue
        for want in wanted:
            idx = next(
                (i for i, r in enumerate(remaining) if _row_matches_refund_tuple(r, want)),
                None,
            )
            if idx is None:
                ds, p, d, c = want
                raise SystemExit(
                    f"Refund reconciliation failed: {path.name}\n"
                    f"  No matching row in combined statement for: "
                    f"date={ds} price={p} description={d!r} category={c!r}"
                )
            remaining.pop(idx)
    return remaining


def log_uncategorized_foo_rows(rows: list[Row]) -> None:
    """After categorization, print every row still labeled foo (stderr)."""
    foo_rows = [r for r in rows if r.category == "foo"]
    n = len(foo_rows)
    print(f"Uncategorized (foo): {n} row(s)", file=sys.stderr)
    for r in foo_rows:
        print(
            f"  {r.date.strftime('%Y-%m-%d')}\t{r.price}\t{r.description}",
            file=sys.stderr,
        )


def main() -> None:
    rules = load_description_rename_rules(RENAME_MAP_PATH)
    categories = load_description_categories(CATEGORY_MAP_PATH)
    assert_rename_and_category_keys_match(rules, categories)
    rows = collect_all_rows()
    rows = apply_description_renames(rows, rules)
    rows = apply_row_categories(rows, categories)
    rows.sort(key=sort_key)
    rows = apply_replacement_bundles(rows, REPLACEMENTS_DIR)
    rows.sort(key=sort_key)
    rows = apply_refund_deletions(rows, REFUNDS_DIR)
    rows.sort(key=sort_key)
    log_uncategorized_foo_rows(rows)
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT_PATH.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["date", "price", "description", "category"])
        for r in rows:
            w.writerow([r.date.strftime("%Y-%m-%d"), str(r.price), r.description, r.category])


if __name__ == "__main__":
    main()
