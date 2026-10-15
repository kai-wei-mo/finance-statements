"""Finance explorer FastAPI application."""

from __future__ import annotations

import json
import os
import re
import sys
from datetime import date as date_cls
from pathlib import Path
from typing import Annotated

import pandas as pd
from fastapi import FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware

_BACKEND = Path(__file__).resolve().parent.parent
if str(_BACKEND) not in sys.path:
    sys.path.insert(0, str(_BACKEND))

from benefits.report import build_report  # noqa: E402
from data_loader import DataLoader  # noqa: E402
from explorer import aggregates as agg  # noqa: E402
from explorer.spa import mount_spa  # noqa: E402
from paths import OUTPUT_CSV, OUTPUT_DIR, STATEMENTS_DIR  # noqa: E402

DEFAULT_CSV = OUTPUT_CSV

app = FastAPI(
    title="Finance Explorer",
    description=(
        "Interactive analytics over statement.out.csv. "
        "Run: ./venv/bin/uvicorn explorer.api:app --reload --port 8000"
    ),
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

_DF: pd.DataFrame = pd.DataFrame()


@app.on_event("startup")
def _load() -> None:
    global _DF
    _DF = DataLoader(DEFAULT_CSV).load()


def _parse_list(value: str | None) -> list[str] | None:
    if value is None or value.strip() == "":
        return None
    return [p.strip() for p in value.split(",") if p.strip()]


def _parse_date(value: str | None, *, end_of_day: bool = False) -> pd.Timestamp | None:
    if not value:
        return None
    ts = pd.Timestamp(value)
    if end_of_day:
        ts = ts + pd.Timedelta(days=1) - pd.Timedelta(nanoseconds=1)
    return ts


def _filtered(
    categories: str | None,
    exclude_categories: str | None,
    start: str | None,
    end: str | None,
    month: str | None,
    merchant: str | None,
    q: str | None,
    spend_only: bool = False,
) -> pd.DataFrame:
    return agg.apply_filters(
        _DF,
        agg.FilterParams(
            categories=_parse_list(categories),
            exclude_categories=_parse_list(exclude_categories),
            start=_parse_date(start),
            end=_parse_date(end, end_of_day=True),
            month=month,
            merchant=merchant,
            q=q,
            spend_only=spend_only,
        ),
    )


FilterCats = Annotated[str | None, Query(description="Comma-separated categories to include")]
ExcludeCats = Annotated[str | None, Query(description="Comma-separated categories to exclude")]
StartQ = Annotated[str | None, Query(description="Start date YYYY-MM-DD")]
EndQ = Annotated[str | None, Query(description="End date YYYY-MM-DD")]
MonthQ = Annotated[str | None, Query(description="Month name e.g. July 2026")]
MerchantQ = Annotated[str | None, Query(description="Exact merchant/description")]
SearchQ = Annotated[str | None, Query(description="Substring search on description")]


def _image_version() -> str | None:
    raw = os.environ.get("APP_VERSION", "").strip()
    if not raw:
        return None
    body = raw[1:] if raw[:1] in {"v", "V"} else raw
    if not re.fullmatch(r"\d+\.\d+\.\d+(?:[-+][0-9A-Za-z.-]+)?", body):
        return None
    return f"v{body}"


@app.get("/healthz")
def healthz():
    return {"ok": True}


@app.get("/api/version")
def api_version():
    return {"version": _image_version()}


@app.get("/api/meta")
def api_meta():
    return agg.meta(_DF)


@app.get("/api/summary")
def api_summary(
    categories: FilterCats = None,
    exclude_categories: ExcludeCats = None,
    start: StartQ = None,
    end: EndQ = None,
    month: MonthQ = None,
    merchant: MerchantQ = None,
    q: SearchQ = None,
):
    return agg.summary(
        _filtered(categories, exclude_categories, start, end, month, merchant, q)
    )


@app.get("/api/by-category")
def api_by_category(
    categories: FilterCats = None,
    exclude_categories: ExcludeCats = None,
    start: StartQ = None,
    end: EndQ = None,
    month: MonthQ = None,
    merchant: MerchantQ = None,
    q: SearchQ = None,
):
    return {
        "rows": agg.by_category(
            _filtered(categories, exclude_categories, start, end, month, merchant, q)
        )
    }


@app.get("/api/by-merchant")
def api_by_merchant(
    categories: FilterCats = None,
    exclude_categories: ExcludeCats = None,
    start: StartQ = None,
    end: EndQ = None,
    month: MonthQ = None,
    merchant: MerchantQ = None,
    q: SearchQ = None,
    limit: int | None = Query(default=None, ge=1, le=500),
):
    return {
        "rows": agg.by_merchant(
            _filtered(categories, exclude_categories, start, end, month, merchant, q),
            limit=limit,
        )
    }


@app.get("/api/by-time")
def api_by_time(
    categories: FilterCats = None,
    exclude_categories: ExcludeCats = None,
    start: StartQ = None,
    end: EndQ = None,
    month: MonthQ = None,
    merchant: MerchantQ = None,
    q: SearchQ = None,
    bucket: agg.Bucket = Query(default="D"),
    rolling: str | None = Query(default="7,30", description="Comma-separated rolling windows (days)"),
):
    windows: list[int] | None = None
    if rolling:
        windows = [int(x) for x in rolling.split(",") if x.strip().isdigit()]
    return agg.by_time(
        _filtered(categories, exclude_categories, start, end, month, merchant, q),
        bucket=bucket,
        rolling_windows=windows,
    )


@app.get("/api/mom")
def api_mom(
    categories: FilterCats = None,
    exclude_categories: ExcludeCats = None,
    start: StartQ = None,
    end: EndQ = None,
    month: MonthQ = None,
    merchant: MerchantQ = None,
    q: SearchQ = None,
):
    # MoM needs multiple months; ignore single-month quick pick for baseline calc
    # but still honor category/merchant/search and optional date range.
    return agg.mom(
        _filtered(categories, exclude_categories, start, end, None, merchant, q)
    )


@app.get("/api/category-trends")
def api_category_trends(
    categories: FilterCats = None,
    exclude_categories: ExcludeCats = None,
    start: StartQ = None,
    end: EndQ = None,
    month: MonthQ = None,
    merchant: MerchantQ = None,
    q: SearchQ = None,
    avg_months: int = Query(default=3, ge=1, le=24),
    focus_month: str | None = Query(
        default=None,
        description="Focus Month_Name; defaults to month filter or latest",
    ),
    compare_month: str | None = Query(
        default=None,
        description="Compare Month_Name; defaults to the month before focus",
    ),
    avg_window: str | None = Query(
        default=None,
        description="Comma-separated Month_Name list for the average baseline",
    ),
):
    """Per-category current vs compare month and average-window baseline."""
    # Use category/merchant/q filters but not a tight date range so baselines exist.
    base = _filtered(categories, exclude_categories, None, None, None, merchant, q)
    focus = focus_month or month
    # Distinguish omitted (None → default trailing window) from explicit empty list.
    window: list[str] | None
    if avg_window is None:
        window = None
    else:
        window = [m.strip() for m in avg_window.split(",") if m.strip()]
    return agg.category_trends(
        base,
        focus_month=focus,
        compare_month=compare_month,
        avg_months=avg_months,
        avg_window=window,
    )


@app.get("/api/largest-charges")
def api_largest_charges(
    categories: FilterCats = None,
    exclude_categories: ExcludeCats = None,
    start: StartQ = None,
    end: EndQ = None,
    month: MonthQ = None,
    merchant: MerchantQ = None,
    q: SearchQ = None,
    n: int = Query(default=10, ge=1, le=50),
):
    return {
        "rows": agg.largest_charges(
            _filtered(categories, exclude_categories, start, end, month, merchant, q),
            n=n,
        )
    }


@app.get("/api/cumulative-mtd")
def api_cumulative_mtd(
    month: str = Query(..., description="Month_Name e.g. July 2026"),
    categories: FilterCats = None,
    exclude_categories: ExcludeCats = None,
    merchant: MerchantQ = None,
    q: SearchQ = None,
):
    filtered = _filtered(categories, exclude_categories, None, None, None, merchant, q)
    # Payroll is income, not spend, on the cumulative series.
    filtered = filtered[~agg.is_payroll(filtered["Category"])]
    return agg.cumulative_mtd(filtered, month)


@app.get("/api/overall/monthly-totals")
def api_overall_monthly_totals(
    categories: FilterCats = None,
    exclude_categories: ExcludeCats = None,
    start: StartQ = None,
    end: EndQ = None,
    merchant: MerchantQ = None,
    q: SearchQ = None,
):
    return {
        "rows": agg.overall_monthly_totals(
            _filtered(categories, exclude_categories, start, end, None, merchant, q)
        )
    }


@app.get("/api/overall/category-stack")
def api_overall_category_stack(
    categories: FilterCats = None,
    exclude_categories: ExcludeCats = None,
    start: StartQ = None,
    end: EndQ = None,
    merchant: MerchantQ = None,
    q: SearchQ = None,
):
    return agg.overall_category_stack(
        _filtered(categories, exclude_categories, start, end, None, merchant, q)
    )


@app.get("/api/overall/weekly-pnl")
def api_overall_weekly_pnl(
    categories: FilterCats = None,
    exclude_categories: ExcludeCats = None,
    start: StartQ = None,
    end: EndQ = None,
    merchant: MerchantQ = None,
    q: SearchQ = None,
):
    return {
        "rows": agg.overall_weekly_pnl(
            _filtered(categories, exclude_categories, start, end, None, merchant, q)
        )
    }


@app.get("/api/overall/top-categories")
def api_overall_top_categories(
    categories: FilterCats = None,
    exclude_categories: ExcludeCats = None,
    start: StartQ = None,
    end: EndQ = None,
    merchant: MerchantQ = None,
    q: SearchQ = None,
    n: int = Query(default=10, ge=1, le=50),
):
    return {
        "rows": agg.overall_top_categories(
            _filtered(categories, exclude_categories, start, end, None, merchant, q),
            n=n,
        )
    }


@app.get("/api/transactions")
def api_transactions(
    categories: FilterCats = None,
    exclude_categories: ExcludeCats = None,
    start: StartQ = None,
    end: EndQ = None,
    month: MonthQ = None,
    merchant: MerchantQ = None,
    q: SearchQ = None,
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=1000),
    sort: str = Query(default="date"),
    ascending: bool = Query(default=False),
):
    return agg.transactions(
        _filtered(categories, exclude_categories, start, end, month, merchant, q),
        offset=offset,
        limit=limit,
        sort=sort,
        ascending=ascending,
    )


def _has_raw_statements() -> bool:
    return any(STATEMENTS_DIR.glob("*.csv")) or any(STATEMENTS_DIR.glob("*.CSV"))


@app.get("/api/benefits")
def api_benefits(as_of: str | None = Query(default=None, description="YYYY-MM-DD")):
    """Credit-card benefit redemption checklist.

    Recomputes from raw CSVs when they are present (local pipeline). In
    Kubernetes the pod only has pipeline outputs, so this serves
    ``output/benefits.json`` from the mounted secret.
    """
    today = date_cls.fromisoformat(as_of) if as_of else date_cls.today()
    if _has_raw_statements():
        return build_report(today=today)
    cached = OUTPUT_DIR / "benefits.json"
    if cached.is_file():
        return json.loads(cached.read_text(encoding="utf-8"))
    return {
        "as_of": today.isoformat(),
        "facts_checked": None,
        "warnings": ["No benefits.json or raw statements available"],
        "cards": [],
        "summary": {"used": 0, "cap": 0},
    }


mount_spa(app)
