"""Issuer benefit catalog (amounts, cadence, how each credit shows up).

Facts checked 2026-08-16 against issuer pages:

- Amex Gold: https://www.americanexpress.com/us/credit-cards/card/gold-card/
- Chase Sapphire Preferred: https://creditcards.chase.com/rewards-credit-cards/sapphire/preferred
- Capital One Venture X: https://www.capitalone.com/learn-grow/more-than-money/all-about-venture-x/

Prime Visa (chase-amzn) is cash-back, not use-it-or-lose-it statement credits.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Literal

Cadence = Literal["month", "half", "year", "anniversary_year", "every_4_years", "once"]
Detection = Literal["statement_credit", "eligible_spend", "checkout_discount"]
# How to turn matched rows into a "used" dollar amount.
#
# posted            — sum of statement-credit lines (Dunkin, dining, Resy, GE)
# full_if_any_spend — Uber Cash: leftover Gold Uber charges mean the $10 was
#                     already applied in-app (cash comes off first)
# min_spend         — checkout discounts not on the statement; lower bound is
#                     min(cap, net portal/app spend)
UsedMode = Literal["posted", "full_if_any_spend", "min_spend"]


@dataclass(frozen=True)
class Card:
    id: str  # statement filename stem
    name: str
    annual_fee: Decimal
    recurring_annual_value: Decimal
    fee_needles: tuple[str, ...]
    notes: str = ""


@dataclass(frozen=True)
class Benefit:
    id: str
    card: str
    name: str
    cadence: Cadence
    cap: Decimal
    detection: Detection
    used_mode: UsedMode
    annual_cap: Decimal | None = None
    credit_needles: tuple[str, ...] = ()
    spend_needles: tuple[str, ...] = ()
    spend_exclude_needles: tuple[str, ...] = ()
    credit_exclude_needles: tuple[str, ...] = ()
    notes: str = ""
    sources: tuple[str, ...] = ()
    once_start: date | None = None
    once_end: date | None = None


CARDS: dict[str, Card] = {
    "amex-gold": Card(
        id="amex-gold",
        name="Amex Gold",
        annual_fee=Decimal("325"),
        recurring_annual_value=Decimal("424"),
        fee_needles=("renewal membership fee", "annual membership fee"),
        notes=(
            "Recurring credits: $120 Uber Cash + $120 dining + $100 Resy + $84 Dunkin' "
            "= $424/year. Monthly/semi-annual leftovers do not roll over."
        ),
    ),
    "chase-sapphire-preferred": Card(
        id="chase-sapphire-preferred",
        name="Chase Sapphire Preferred",
        annual_fee=Decimal("95"),
        recurring_annual_value=Decimal("100"),
        fee_needles=("annual membership fee",),
        notes=(
            "Recurring: $100 Chase Travel hotel credit per anniversary year. "
            "Also: complimentary Apple TV for 12 months if activated by 2026-12-31 ($156), "
            "DashPass / DoorDash $10 in-app, and up to $120 Global Entry / TSA PreCheck / NEXUS every 4 years."
        ),
    ),
    "c1-venturex": Card(
        id="c1-venturex",
        name="Capital One Venture X",
        annual_fee=Decimal("395"),
        recurring_annual_value=Decimal("300"),
        fee_needles=("capital one member fee",),
        notes=(
            "$300 Capital One Travel credit per anniversary year (applied at portal "
            "checkout, not as a statement line). 10,000 anniversary miles (~$100) "
            "do not appear on the CSV. Global Entry/TSA PreCheck is up to $120 / 4 years."
        ),
    ),
}

_AMEX = "https://www.americanexpress.com/us/credit-cards/card/gold-card/"
_CSP = "https://creditcards.chase.com/rewards-credit-cards/sapphire/preferred"
_VX = "https://www.capitalone.com/learn-grow/more-than-money/all-about-venture-x/"

BENEFITS: tuple[Benefit, ...] = (
    Benefit(
        id="gold-uber-cash",
        card="amex-gold",
        name="Uber Cash",
        cadence="month",
        cap=Decimal("10.00"),
        annual_cap=Decimal("120.00"),
        detection="eligible_spend",
        used_mode="full_if_any_spend",
        spend_needles=("uber",),
        spend_exclude_needles=("uber one", "uber pass", "uber cash"),
        notes=(
            "Up to $10/month loaded into Uber when Gold is on the account. Applied "
            "in the Uber app, so it does not post as an Amex credit. Leftover Gold "
            "Uber/Eats charges in a month usually mean the full $10 was already used; "
            "a $0 month is unused or a ride fully covered by cash."
        ),
        sources=(_AMEX,),
    ),
    Benefit(
        id="gold-dining",
        card="amex-gold",
        name="Dining Credit",
        cadence="month",
        cap=Decimal("10.00"),
        annual_cap=Decimal("120.00"),
        detection="statement_credit",
        used_mode="posted",
        credit_needles=("amex dining credit",),
        spend_needles=("grubhub", "seamless", "five guys", "cheesecake factory", "goldbelly", "wine.com", "buffalo wild", "wonder"),
        notes=(
            "Up to $10/month statement credit at Grubhub/Seamless, Buffalo Wild Wings, "
            "Five Guys, The Cheesecake Factory, and Wonder. Enrollment required. "
            "Does not roll over."
        ),
        sources=(_AMEX,),
    ),
    Benefit(
        id="gold-resy",
        card="amex-gold",
        name="Resy Credit",
        cadence="half",
        cap=Decimal("50.00"),
        annual_cap=Decimal("100.00"),
        detection="statement_credit",
        used_mode="posted",
        credit_needles=("amex resy credit",),
        notes=(
            "Up to $50 Jan–Jun and $50 Jul–Dec at participating U.S. Resy restaurants. "
            "Enrollment required. Unused half does not roll to the next."
        ),
        sources=(_AMEX,),
    ),
    Benefit(
        id="gold-dunkin",
        card="amex-gold",
        name="Dunkin'",
        cadence="month",
        cap=Decimal("7.00"),
        annual_cap=Decimal("84.00"),
        detection="statement_credit",
        used_mode="posted",
        credit_needles=("amex dunkin",),
        spend_needles=("dunkin",),
        spend_exclude_needles=("amex dunkin",),
        notes=(
            "Up to $7/month at U.S. Dunkin' when paying with Gold. Enrollment required. "
            "Partial months (e.g. $3.50 / $7.00) count as partial."
        ),
        sources=(_AMEX,),
    ),
    Benefit(
        id="gold-uber-one",
        card="amex-gold",
        name="Uber One (limited-time)",
        cadence="once",
        cap=Decimal("96.00"),
        annual_cap=Decimal("96.00"),
        detection="statement_credit",
        used_mode="posted",
        credit_needles=("uber pass",),
        spend_needles=("uber one",),
        once_start=date(2026, 1, 1),
        once_end=date(2026, 10, 30),
        notes=(
            "Limited-time statement credit of up to $96 for an annual Uber One "
            "membership (enroll by 2026-10-30). Posts as UBER PASS / UBER ONE."
        ),
        sources=(_AMEX,),
    ),
    Benefit(
        id="csp-hotel",
        card="chase-sapphire-preferred",
        name="Chase Travel hotel credit",
        cadence="anniversary_year",
        cap=Decimal("100.00"),
        annual_cap=Decimal("100.00"),
        detection="statement_credit",
        used_mode="posted",
        credit_needles=("chase travel", "hotel credit"),
        spend_needles=("chase travel",),
        notes=(
            "Up to $100 statement credit per account anniversary year for prepaid "
            "hotels booked through Chase Travel. Posts as a statement credit "
            "(not an at-checkout discount)."
        ),
        sources=(_CSP,),
    ),
    Benefit(
        id="csp-doordash",
        card="chase-sapphire-preferred",
        name="DoorDash non-restaurant $10",
        cadence="month",
        cap=Decimal("10.00"),
        annual_cap=Decimal("120.00"),
        detection="checkout_discount",
        used_mode="min_spend",
        spend_needles=("doordash", "dashpass", "dashmart"),
        notes=(
            "With complimentary DashPass, up to $10 off one qualifying non-restaurant "
            "DoorDash order per calendar month. This is an in-app discount, so the "
            "CSV only shows leftover DoorDash spend on this card (a lower bound)."
        ),
        sources=(_CSP,),
    ),
    Benefit(
        id="csp-apple-tv",
        card="chase-sapphire-preferred",
        name="Apple TV (complimentary year)",
        cadence="once",
        cap=Decimal("156.00"),
        annual_cap=Decimal("156.00"),
        detection="statement_credit",
        used_mode="posted",
        credit_needles=("apple tv", "appletv", "complimentary apple"),
        spend_needles=("apple tv", "appletv", "apple.com/bill", "itunes.com/bill"),
        once_start=date(2026, 6, 15),
        once_end=date(2026, 12, 31),
        notes=(
            "One year of complimentary Apple TV ($156) if activated in Chase by 2026-12-31. "
            "This is a subscription, not a statement credit — a $0 row means it was not charged "
            "to this card (either unused, or already free off-statement). If you already pay "
            "Apple One, Chase applies a $7.50/month discount instead."
        ),
        sources=(_CSP,),
    ),
    Benefit(
        id="csp-global-entry",
        card="chase-sapphire-preferred",
        name="Global Entry / TSA PreCheck / NEXUS",
        cadence="every_4_years",
        cap=Decimal("120.00"),
        detection="statement_credit",
        used_mode="posted",
        credit_needles=("global entry", "tsa precheck", "precheck", "nexus"),
        spend_needles=("trusted traveler", "global entry", "tsa precheck", "uscustoms", "nexus"),
        notes=(
            "One statement credit of up to $120 every four years for a Global Entry, TSA PreCheck, "
            "or NEXUS application fee charged to this card. Posts in 1–2 billing cycles. "
            "Must be purchased directly from DHS/TSA/CBP (not a third-party service)."
        ),
        sources=(_CSP,),
    ),
    Benefit(
        id="vx-travel",
        card="c1-venturex",
        name="Capital One Travel credit",
        cadence="anniversary_year",
        cap=Decimal("300.00"),
        annual_cap=Decimal("300.00"),
        detection="checkout_discount",
        used_mode="min_spend",
        spend_needles=("cot*", "cot*flt", "cot*htl", "cot*car"),
        notes=(
            "$300 per anniversary year, applied as a Capital One Travel checkout "
            "discount (not a statement credit). COT*FLT / COT*HTL / COT*CAR are "
            "portal bookings; used amount is inferred as min($300, net portal spend) "
            "and can understate if the discount already reduced the charge."
        ),
        sources=(_VX,),
    ),
    Benefit(
        id="vx-global-entry",
        card="c1-venturex",
        name="Global Entry / TSA PreCheck",
        cadence="every_4_years",
        cap=Decimal("120.00"),
        detection="statement_credit",
        used_mode="posted",
        credit_needles=("global entry benefit",),
        spend_needles=("uscustoms", "trusted traveler", "trustedtraveler", "global entry", "tsa precheck"),
        spend_exclude_needles=("global entry benefit",),
        notes="Up to $120 statement credit every four years.",
        sources=(_VX,),
    ),
)

FACTS_CHECKED = date(2026, 8, 16)
