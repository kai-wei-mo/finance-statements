"""Filter and aggregate helpers for the finance explorer API."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal

import pandas as pd

Bucket = Literal["D", "W", "M"]


def is_payroll(series: pd.Series) -> pd.Series:
    return series.str.contains("payroll", case=False, na=False)


def is_payroll_name(name: str) -> bool:
    return "payroll" in name.lower()


@dataclass
class FilterParams:
    categories: list[str] | None = None
    exclude_categories: list[str] | None = None
    start: pd.Timestamp | None = None
    end: pd.Timestamp | None = None
    month: str | None = None  # "August 2025" or None / "All months"
    merchant: str | None = None  # exact Description
    q: str | None = None  # substring search on Description
    spend_only: bool = False


def apply_filters(df: pd.DataFrame, params: FilterParams) -> pd.DataFrame:
    out = df
    if params.categories is not None:
        out = out[out["Category"].isin(params.categories)]
    if params.exclude_categories:
        out = out[~out["Category"].isin(params.exclude_categories)]
    if params.start is not None:
        out = out[out["Date"] >= params.start]
    if params.end is not None:
        out = out[out["Date"] <= params.end]
    if params.month and params.month != "All months":
        out = out[out["Month_Name"] == params.month]
    if params.merchant:
        out = out[out["Description"] == params.merchant]
    if params.q:
        out = out[out["Description"].str.contains(params.q, case=False, na=False)]
    if params.spend_only:
        out = out[out["Amount"] > 0]
    return out


def meta(df: pd.DataFrame) -> dict[str, Any]:
    if df.empty:
        return {
            "categories": [],
            "default_categories": [],
            "date_min": None,
            "date_max": None,
            "months": [],
            "merchant_count": 0,
            "row_count": 0,
        }
    categories = sorted(df["Category"].unique().tolist())
    # Include payroll in defaults so Metrics / PnL see income on load.
    # Spend charts already ignore Amount <= 0, so payroll won't appear there.
    default_categories = list(categories)
    months = sorted(df["Month_Name"].unique().tolist(), key=lambda m: pd.to_datetime(m))
    return {
        "categories": categories,
        "default_categories": default_categories,
        "date_min": df["Date"].min().strftime("%Y-%m-%d"),
        "date_max": df["Date"].max().strftime("%Y-%m-%d"),
        "months": months,
        "merchant_count": int(df["Description"].nunique()),
        "row_count": int(len(df)),
    }


def summary(df: pd.DataFrame) -> dict[str, Any]:
    if df.empty:
        return {
            "total_spend": 0.0,
            "transaction_count": 0,
            "payroll_income": 0.0,
            "pnl": 0.0,
        }
    spend = df[df["Amount"] > 0]["Amount"].sum()
    payroll = df[is_payroll(df["Category"])]["Amount"].abs().sum()
    return {
        "total_spend": float(spend),
        "transaction_count": int(len(df)),
        "payroll_income": float(payroll),
        "pnl": float(payroll - spend),
    }


def by_category(df: pd.DataFrame) -> list[dict[str, Any]]:
    spend = df[df["Amount"] > 0]
    if spend.empty:
        return []
    g = (
        spend.groupby("Category", as_index=False)
        .agg(amount=("Amount", "sum"), count=("Amount", "size"))
        .sort_values("amount", ascending=False)
    )
    return [
        {"category": r.Category, "amount": float(r.amount), "count": int(r.count)}
        for r in g.itertuples(index=False)
    ]


def by_merchant(df: pd.DataFrame, limit: int | None = None) -> list[dict[str, Any]]:
    spend = df[df["Amount"] > 0]
    if spend.empty:
        return []
    g = (
        spend.groupby("Description", as_index=False)
        .agg(amount=("Amount", "sum"), count=("Amount", "size"))
        .assign(avg=lambda x: x["amount"] / x["count"])
        .sort_values("amount", ascending=False)
    )
    if limit is not None:
        g = g.head(limit)
    return [
        {
            "merchant": r.Description,
            "amount": float(r.amount),
            "count": int(r.count),
            "avg": float(r.avg),
        }
        for r in g.itertuples(index=False)
    ]


def by_time(
    df: pd.DataFrame,
    bucket: Bucket = "D",
    rolling_windows: list[int] | None = None,
) -> dict[str, Any]:
    spend = df[df["Amount"] > 0].copy()
    if spend.empty:
        return {"points": [], "bucket": bucket}

    if bucket == "D":
        spend["period"] = spend["Date"].dt.normalize()
    elif bucket == "W":
        spend["period"] = spend["Date"].dt.to_period("W").apply(lambda r: r.start_time)
    else:
        spend["period"] = spend["Date"].dt.to_period("M").dt.to_timestamp()

    daily = spend.groupby("period", as_index=False)["Amount"].sum().sort_values("period")
    daily["cumulative"] = daily["Amount"].cumsum()

    points: list[dict[str, Any]] = []
    for r in daily.itertuples(index=False):
        pt: dict[str, Any] = {
            "date": pd.Timestamp(r.period).strftime("%Y-%m-%d"),
            "amount": float(r.Amount),
            "cumulative": float(r.cumulative),
        }
        points.append(pt)

    if rolling_windows and bucket == "D":
        s = daily.set_index("period")["Amount"]
        for w in rolling_windows:
            roll = s.rolling(w, min_periods=1).mean()
            for i, pt in enumerate(points):
                pt[f"rolling_{w}"] = float(roll.iloc[i])

    return {"points": points, "bucket": bucket}


def mom(df: pd.DataFrame) -> dict[str, Any]:
    """Month-over-month spend for the filtered scope (spend only)."""
    spend = df[df["Amount"] > 0].copy()
    if spend.empty:
        return {
            "current_month": None,
            "prior_month": None,
            "current_amount": 0.0,
            "prior_amount": 0.0,
            "delta": 0.0,
            "delta_pct": None,
        }
    by_m = spend.groupby("Month")["Amount"].sum().sort_index()
    if len(by_m) == 0:
        return {
            "current_month": None,
            "prior_month": None,
            "current_amount": 0.0,
            "prior_amount": 0.0,
            "delta": 0.0,
            "delta_pct": None,
        }
    current_period = by_m.index[-1]
    current_amount = float(by_m.iloc[-1])
    if len(by_m) < 2:
        return {
            "current_month": str(current_period),
            "prior_month": None,
            "current_amount": current_amount,
            "prior_amount": 0.0,
            "delta": current_amount,
            "delta_pct": None,
        }
    prior_period = by_m.index[-2]
    prior_amount = float(by_m.iloc[-2])
    delta = current_amount - prior_amount
    delta_pct = (delta / prior_amount * 100.0) if prior_amount else None
    return {
        "current_month": str(current_period),
        "prior_month": str(prior_period),
        "current_amount": current_amount,
        "prior_amount": prior_amount,
        "delta": float(delta),
        "delta_pct": float(delta_pct) if delta_pct is not None else None,
    }


def _pct_delta(current: float, baseline: float) -> float | None:
    if baseline == 0:
        return None if current == 0 else None
    return float((current - baseline) / baseline * 100.0)


def category_trends(
    df: pd.DataFrame,
    *,
    focus_month: str | None = None,
    compare_month: str | None = None,
    avg_months: int = 3,
    avg_window: list[str] | None = None,
) -> dict[str, Any]:
    """
    Per-category spend for a focus month vs a compare month and an average window.

    Uses the full ``df`` (already category/merchant/q filtered, but typically date-unbounded
    for fair baselines). ``focus_month`` / ``compare_month`` are ``Month_Name`` like
    ``July 2026``.     Defaults: focus = latest, compare = none (use ``avg_window`` / ``avg_months`` for
    baselines), avg window = the ``avg_months`` completed months before focus
    (or ``avg_window`` if given).
    """
    spend = df[(df["Amount"] > 0) & (~is_payroll(df["Category"]))].copy()
    if spend.empty:
        return {
            "focus_month": focus_month,
            "prior_month": compare_month,
            "avg_months": avg_months,
            "avg_window": avg_window or [],
            "rows": [],
        }

    months_sorted = sorted(spend["Month"].unique())
    if not months_sorted:
        return {
            "focus_month": focus_month,
            "prior_month": compare_month,
            "avg_months": avg_months,
            "avg_window": avg_window or [],
            "rows": [],
        }

    name_to_period: dict[str, Any] = {}
    for p in months_sorted:
        name_to_period[pd.Period(p, freq="M").strftime("%B %Y")] = p

    if focus_month and focus_month != "All months" and focus_month in name_to_period:
        focus_period = name_to_period[focus_month]
    else:
        focus_period = months_sorted[-1]

    focus_name = pd.Period(focus_period, freq="M").strftime("%B %Y")
    idx = list(months_sorted).index(focus_period)

    if compare_month and compare_month in name_to_period:
        prior_period = name_to_period[compare_month]
        prior_name = compare_month
    else:
        # No single-month compare unless explicitly requested.
        prior_period = None
        prior_name = None

    if avg_window is not None:
        window = [name_to_period[n] for n in avg_window if n in name_to_period]
        window_names = [pd.Period(p, freq="M").strftime("%B %Y") for p in window]
    else:
        window = list(months_sorted[max(0, idx - avg_months) : idx])
        window_names = [pd.Period(p, freq="M").strftime("%B %Y") for p in window]

    monthly = (
        spend.groupby(["Month", "Category"], as_index=False)["Amount"]
        .sum()
        .rename(columns={"Amount": "amount"})
    )

    focus_map = {
        r.Category: float(r.amount)
        for r in monthly[monthly["Month"] == focus_period].itertuples(index=False)
    }
    prior_map: dict[str, float] = {}
    if prior_period is not None:
        prior_map = {
            r.Category: float(r.amount)
            for r in monthly[monthly["Month"] == prior_period].itertuples(index=False)
        }

    avg_map: dict[str, float] = {}
    if window:
        win = monthly[monthly["Month"].isin(window)]
        # Average over the N months in the window (missing month = 0 for that category)
        cats = set(win["Category"].unique()) | set(focus_map)
        for cat in cats:
            total = float(win.loc[win["Category"] == cat, "amount"].sum())
            avg_map[cat] = total / len(window)

    all_cats = sorted(set(focus_map) | set(prior_map) | set(avg_map), key=lambda c: -focus_map.get(c, 0.0))
    rows: list[dict[str, Any]] = []
    for cat in all_cats:
        current = focus_map.get(cat, 0.0)
        prior = prior_map.get(cat, 0.0) if prior_period is not None else None
        avg = avg_map.get(cat, 0.0) if window else None
        vs_prior = (current - prior) if prior is not None else None
        vs_avg = (current - avg) if avg is not None else None
        rows.append(
            {
                "category": cat,
                "current": current,
                "prior": prior,
                "avg": avg,
                "vs_prior": vs_prior,
                "vs_prior_pct": _pct_delta(current, prior) if prior is not None else None,
                "vs_avg": vs_avg,
                "vs_avg_pct": _pct_delta(current, avg) if avg is not None else None,
                "direction_prior": (
                    "up" if vs_prior is not None and vs_prior > 0 else "down" if vs_prior is not None and vs_prior < 0 else "flat"
                ),
                "direction_avg": (
                    "up" if vs_avg is not None and vs_avg > 0 else "down" if vs_avg is not None and vs_avg < 0 else "flat"
                ),
            }
        )

    return {
        "focus_month": focus_name,
        "prior_month": prior_name,
        "avg_months": len(window_names) if window_names else avg_months,
        "avg_window": window_names,
        "rows": rows,
    }


def largest_charges(df: pd.DataFrame, n: int = 10) -> list[dict[str, Any]]:
    charges = df[df["Amount"] > 0].nlargest(n, "Amount")
    out: list[dict[str, Any]] = []
    for r in charges.itertuples(index=False):
        out.append(
            {
                "date": pd.Timestamp(r.Date).strftime("%Y-%m-%d"),
                "description": r.Description,
                "category": r.Category,
                "amount": float(r.Amount),
            }
        )
    return out


def cumulative_mtd(df: pd.DataFrame, month_name: str) -> dict[str, Any]:
    month_data = df[df["Month_Name"] == month_name]
    if month_data.empty:
        return {"month": month_name, "points": []}
    period = month_data["Date"].dt.to_period("M").iloc[0]
    start = period.start_time.normalize()
    end = period.end_time.normalize()
    idx = pd.date_range(start, end, freq="D")
    daily = (
        month_data.groupby(month_data["Date"].dt.normalize(), sort=True)["Amount"]
        .sum()
        .reindex(idx, fill_value=0.0)
    )
    # Match visualizer: use spend-positive amounts for cumulative spend view
    spend_daily = daily.clip(lower=0)
    cumulative = spend_daily.cumsum()
    return {
        "month": month_name,
        "points": [
            {
                "date": d.strftime("%Y-%m-%d"),
                "amount": float(spend_daily.loc[d]),
                "cumulative": float(cumulative.loc[d]),
            }
            for d in idx
        ],
    }


def overall_monthly_totals(df: pd.DataFrame) -> list[dict[str, Any]]:
    expenses = df[(~is_payroll(df["Category"])) & (df["Amount"] > 0)]
    if expenses.empty:
        return []
    g = expenses.groupby("Month")["Amount"].sum().sort_index()
    return [{"month": str(m), "amount": float(a)} for m, a in g.items()]


def overall_category_stack(df: pd.DataFrame) -> dict[str, Any]:
    expenses = df[(~is_payroll(df["Category"])) & (df["Amount"] > 0)]
    if expenses.empty:
        return {"months": [], "categories": [], "series": {}}
    pivot = (
        expenses.groupby(["Month", "Category"])["Amount"]
        .sum()
        .unstack(fill_value=0)
        .sort_index()
    )
    months = [str(m) for m in pivot.index]
    categories = list(pivot.columns)
    series = {cat: [float(v) for v in pivot[cat].tolist()] for cat in categories}
    return {"months": months, "categories": categories, "series": series}


def overall_weekly_pnl(df: pd.DataFrame) -> list[dict[str, Any]]:
    work = df.copy()
    work["YearWeek"] = work["Date"].dt.to_period("W").apply(lambda r: r.start_time)
    weekly_income = work[is_payroll(work["Category"])].groupby("YearWeek")["Amount"].sum()
    weekly_expenses = work[~is_payroll(work["Category"])].groupby("YearWeek")["Amount"].sum()
    weekly = pd.concat([weekly_income, weekly_expenses], axis=1, keys=["Income", "Expenses"]).fillna(0)
    weekly["Income"] = weekly["Income"].abs()
    weekly["PnL"] = weekly["Income"] - weekly["Expenses"]
    weekly["CumulativePnL"] = weekly["PnL"].cumsum()
    weekly = weekly[weekly.index >= pd.Timestamp("2024-08-21")]
    return [
        {
            "week": pd.Timestamp(idx).strftime("%Y-%m-%d"),
            "income": float(row.Income),
            "expenses": float(row.Expenses),
            "pnl": float(row.PnL),
            "cumulative_pnl": float(row.CumulativePnL),
        }
        for idx, row in weekly.iterrows()
    ]


def overall_top_categories(df: pd.DataFrame, n: int = 10) -> list[dict[str, Any]]:
    expenses = df[(~is_payroll(df["Category"])) & (df["Amount"] > 0)]
    if expenses.empty:
        return []
    g = expenses.groupby("Category")["Amount"].sum().sort_values(ascending=False).head(n)
    return [{"category": cat, "amount": float(amt)} for cat, amt in g.items()]


def transactions(
    df: pd.DataFrame,
    *,
    offset: int = 0,
    limit: int = 100,
    sort: str = "date",
    ascending: bool = False,
) -> dict[str, Any]:
    sort_map = {
        "date": "Date",
        "amount": "Amount",
        "category": "Category",
        "description": "Description",
    }
    col = sort_map.get(sort, "Date")
    ordered = df.sort_values(col, ascending=ascending)
    total = len(ordered)
    page = ordered.iloc[offset : offset + limit]
    rows = [
        {
            "date": pd.Timestamp(r.Date).strftime("%Y-%m-%d"),
            "description": r.Description,
            "category": r.Category,
            "amount": float(r.Amount),
        }
        for r in page.itertuples(index=False)
    ]
    return {"total": total, "offset": offset, "limit": limit, "rows": rows}
