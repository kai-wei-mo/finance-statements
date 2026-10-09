"""Match statement rows to a benefit and score each period."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from benefits.catalog import Benefit
from benefits.parse import Txn
from benefits.periods import Period, in_period

CENT = Decimal("0.01")
HIT_EPS = Decimal("0.005")


@dataclass(frozen=True)
class Match:
    date: date
    amount: Decimal
    description: str
    kind: str  # credit | spend


@dataclass(frozen=True)
class PeriodScore:
    period: Period
    cap: Decimal
    used: Decimal
    eligible_spend: Decimal
    posted_credits: Decimal
    status: str  # hit | partial | missed | in_progress
    confidence: str  # posted | inferred
    open: bool
    matches: tuple[Match, ...]
    note: str = ""


def _hay(desc: str) -> str:
    return desc.casefold()


def _has_any(hay: str, needles: tuple[str, ...]) -> bool:
    if not needles:
        return False
    return any(n.casefold() in hay for n in needles if n)


def _excluded(hay: str, needles: tuple[str, ...]) -> bool:
    return _has_any(hay, needles)


def is_credit_match(txn: Txn, benefit: Benefit) -> bool:
    if txn.amount <= 0:
        return False
    hay = _hay(txn.description)
    if not _has_any(hay, benefit.credit_needles):
        return False
    return not _excluded(hay, benefit.credit_exclude_needles)


def is_spend_desc(txn: Txn, benefit: Benefit) -> bool:
    """Eligible spend/refund by description (any sign). Credits are matched first."""
    hay = _hay(txn.description)
    if not _has_any(hay, benefit.spend_needles):
        return False
    return not _excluded(hay, benefit.spend_exclude_needles)


def collect_matches(txns: list[Txn], benefit: Benefit, period: Period) -> tuple[list[Match], Decimal, Decimal]:
    credits: list[Match] = []
    spends: list[Match] = []
    posted = Decimal("0")
    spend = Decimal("0")
    for t in txns:
        if t.source != benefit.card:
            continue
        if not in_period(t.date, period):
            continue
        if benefit.credit_needles and is_credit_match(t, benefit):
            credits.append(
                Match(date=t.date, amount=t.amount, description=t.description, kind="credit")
            )
            posted += t.amount
        elif benefit.spend_needles and is_spend_desc(t, benefit):
            amt = -t.amount  # spend increases eligible; refunds decrease it
            kind = "spend" if amt >= 0 else "refund"
            spends.append(
                Match(date=t.date, amount=amt, description=t.description, kind=kind)
            )
            spend += amt
    matches = credits + spends
    matches.sort(key=lambda m: (m.date, m.kind, m.description), reverse=True)
    return matches, posted.quantize(CENT), spend.quantize(CENT)


def _used_amount(benefit: Benefit, posted: Decimal, spend: Decimal) -> tuple[Decimal, str, str]:
    """Return (used, confidence, extra note)."""
    if benefit.used_mode == "posted":
        return posted, "posted", ""
    if benefit.used_mode == "full_if_any_spend":
        if spend > 0:
            note = (
                f"Gold leftover Uber spend {spend} this period — treating Uber Cash as fully used "
                f"(cash is applied in-app before the card is charged)."
            )
            return benefit.cap, "inferred", note
        note = (
            "No leftover Uber charges on this card. Either the $10 was unused, or a ride "
            "was fully covered by Uber Cash (no statement line)."
        )
        return Decimal("0.00"), "inferred", note
    # min_spend — checkout discount lower bound
    used = min(benefit.cap, max(Decimal("0.00"), spend))
    note = (
        f"Checkout discount is not a statement line. Inferring used = min(cap, net eligible spend) "
        f"= {used} (eligible spend {spend})."
    )
    return used.quantize(CENT), "inferred", note


def score_period(
    benefit: Benefit,
    period: Period,
    txns: list[Txn],
    *,
    today: date,
) -> PeriodScore:
    matches, posted, spend = collect_matches(txns, benefit, period)
    used, confidence, extra = _used_amount(benefit, posted, spend)
    cap = benefit.cap
    open_period = period.end >= today
    if used + HIT_EPS >= cap:
        status = "hit"
    elif used > 0:
        status = "partial"
    elif open_period:
        status = "in_progress"
    else:
        status = "missed"
    note = extra
    if benefit.notes and not note:
        note = ""
    return PeriodScore(
        period=period,
        cap=cap,
        used=used,
        eligible_spend=spend,
        posted_credits=posted,
        status=status,
        confidence=confidence,
        open=open_period,
        matches=tuple(matches[:40]),
        note=note,
    )
