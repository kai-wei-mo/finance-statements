"""Calendar / anniversary period helpers for benefit checklists."""

from __future__ import annotations

import calendar
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Iterator

from benefits.catalog import Cadence


@dataclass(frozen=True)
class Period:
    key: str
    label: str
    start: date
    end: date  # inclusive
    cadence: str


def month_end(year: int, month: int) -> date:
    return date(year, month, calendar.monthrange(year, month)[1])


def iter_months(coverage_start: date, coverage_end: date) -> Iterator[Period]:
    y, m = coverage_start.year, coverage_start.month
    last = (coverage_end.year, coverage_end.month)
    while (y, m) <= last:
        start = date(y, m, 1)
        end = month_end(y, m)
        yield Period(
            key=f"{y:04d}-{m:02d}",
            label=start.strftime("%b %Y"),
            start=start,
            end=end,
            cadence="month",
        )
        if m == 12:
            y, m = y + 1, 1
        else:
            m += 1


def iter_halves(coverage_start: date, coverage_end: date) -> Iterator[Period]:
    y = coverage_start.year
    # H1 = Jan–Jun, H2 = Jul–Dec
    start_half = 1 if coverage_start.month <= 6 else 2
    end_y, end_half = coverage_end.year, (1 if coverage_end.month <= 6 else 2)
    hy, hh = y, start_half
    while (hy, hh) <= (end_y, end_half):
        if hh == 1:
            start, end, key, label = date(hy, 1, 1), date(hy, 6, 30), f"{hy}-H1", f"H1 {hy} (Jan–Jun)"
        else:
            start, end, key, label = date(hy, 7, 1), date(hy, 12, 31), f"{hy}-H2", f"H2 {hy} (Jul–Dec)"
        yield Period(key=key, label=label, start=start, end=end, cadence="half")
        if hh == 1:
            hh = 2
        else:
            hy, hh = hy + 1, 1


def iter_years(coverage_start: date, coverage_end: date) -> Iterator[Period]:
    for y in range(coverage_start.year, coverage_end.year + 1):
        yield Period(
            key=str(y),
            label=str(y),
            start=date(y, 1, 1),
            end=date(y, 12, 31),
            cadence="year",
        )


def anniversary_date(year: int, month: int, day: int) -> date:
    return date(year, month, min(day, calendar.monthrange(year, month)[1]))


def iter_anniversary_years(
    coverage_start: date,
    coverage_end: date,
    anniversary_md: tuple[int, int],
) -> Iterator[Period]:
    month, day = anniversary_md
    # Anniversary year that contains coverage_start.
    y = coverage_start.year
    start = anniversary_date(y, month, day)
    if start > coverage_start:
        start = anniversary_date(y - 1, month, day)
    while start <= coverage_end:
        nxt = anniversary_date(start.year + 1, month, day)
        end = nxt - timedelta(days=1)
        yield Period(
            key=f"{start.isoformat()}",
            label=f"{start.isoformat()} → {end.isoformat()}",
            start=start,
            end=end,
            cadence="anniversary_year",
        )
        start = nxt


def once_period(start: date, end: date) -> Period:
    return Period(
        key=f"{start.isoformat()}_{end.isoformat()}",
        label=f"{start.isoformat()} → {end.isoformat()}",
        start=start,
        end=end,
        cadence="once",
    )


def every_4y_period(coverage_start: date, coverage_end: date) -> Period:
    return Period(
        key=f"4y-{coverage_start.year}-{coverage_end.year}",
        label=f"{coverage_start.isoformat()} → {coverage_end.isoformat()} (4-year window)",
        start=coverage_start,
        end=coverage_end,
        cadence="every_4_years",
    )


def periods_for(
    cadence: Cadence,
    coverage_start: date,
    coverage_end: date,
    *,
    anniversary_md: tuple[int, int] | None = None,
    once_start: date | None = None,
    once_end: date | None = None,
) -> list[Period]:
    if cadence == "month":
        return list(iter_months(coverage_start, coverage_end))
    if cadence == "half":
        return list(iter_halves(coverage_start, coverage_end))
    if cadence == "year":
        return list(iter_years(coverage_start, coverage_end))
    if cadence == "anniversary_year":
        if not anniversary_md:
            return []
        return list(iter_anniversary_years(coverage_start, coverage_end, anniversary_md))
    if cadence == "once":
        if not once_start or not once_end:
            return []
        # Only include if it overlaps coverage.
        if once_end < coverage_start or once_start > coverage_end:
            return []
        return [once_period(once_start, once_end)]
    if cadence == "every_4_years":
        return [every_4y_period(coverage_start, coverage_end)]
    return []


def in_period(d: date, p: Period) -> bool:
    return p.start <= d <= p.end
