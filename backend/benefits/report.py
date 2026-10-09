"""Build a JSON-serializable redemption checklist and a text report."""

from __future__ import annotations

import json
from datetime import date
from decimal import Decimal
from pathlib import Path

from benefits.catalog import BENEFITS, CARDS, FACTS_CHECKED, Benefit, Card
from benefits.match import PeriodScore, score_period
from benefits.parse import Txn, collect_txns
from benefits.periods import periods_for
from paths import CONFIG_DIR, OUTPUT_DIR, STATEMENTS_DIR

CENT = Decimal("0.01")


def _load_accounts(path: Path | None = None) -> dict[str, tuple[int, int]]:
    """Optional ``config/card_accounts.json``: ``{"amex-gold": {"anniversary": "01-02"}}``."""
    p = path or (CONFIG_DIR / "card_accounts.json")
    if not p.is_file():
        return {}
    raw = json.loads(p.read_text(encoding="utf-8"))
    out: dict[str, tuple[int, int]] = {}
    if not isinstance(raw, dict):
        return out
    for card_id, spec in raw.items():
        if not isinstance(spec, dict):
            continue
        ann = spec.get("anniversary")
        if not isinstance(ann, str) or "-" not in ann:
            continue
        mm, dd = ann.split("-", 1)
        try:
            out[card_id] = (int(mm), int(dd))
        except ValueError:
            continue
    return out


def infer_anniversary(txns: list[Txn], card: Card) -> tuple[int, int] | None:
    latest: date | None = None
    for t in txns:
        if t.source != card.id:
            continue
        hay = t.description.casefold()
        if any(n in hay for n in card.fee_needles):
            if latest is None or t.date > latest:
                latest = t.date
    if latest is None:
        return None
    return (latest.month, latest.day)


def coverage_for(txns: list[Txn], card_id: str, today: date) -> tuple[date, date] | None:
    dates = [t.date for t in txns if t.source == card_id]
    if not dates:
        return None
    start, end = min(dates), max(dates)
    # Keep the current period visible when the latest export is only a few weeks old.
    if end < today and (today - end).days <= 45:
        end = today
    return start, end


def _money(d: Decimal) -> float:
    return float(d.quantize(CENT))


def _period_dict(score: PeriodScore) -> dict:
    p = score.period
    return {
        "id": p.key,
        "label": p.label,
        "start": p.start.isoformat(),
        "end": p.end.isoformat(),
        "cadence": p.cadence,
        "cap": _money(score.cap),
        "used": _money(score.used),
        "eligible_spend": _money(score.eligible_spend),
        "posted_credits": _money(score.posted_credits),
        "status": score.status,
        "confidence": score.confidence,
        "open": score.open,
        "note": score.note,
        "matches": [
            {
                "date": m.date.isoformat(),
                "amount": _money(m.amount),
                "description": m.description,
                "kind": m.kind,
            }
            for m in score.matches
        ],
    }


def score_benefit(
    benefit: Benefit,
    txns: list[Txn],
    *,
    today: date,
    anniversary_md: tuple[int, int] | None,
    coverage: tuple[date, date],
) -> dict:
    cov_start, cov_end = coverage
    periods = periods_for(
        benefit.cadence,
        cov_start,
        cov_end,
        anniversary_md=anniversary_md,
        once_start=benefit.once_start,
        once_end=benefit.once_end,
    )
    scores = [score_period(benefit, p, txns, today=today) for p in periods]
    scores.sort(key=lambda s: s.period.start, reverse=True)

    used_all = sum((s.used for s in scores), Decimal("0"))
    cap_all = benefit.cap * len(scores) if scores else Decimal("0")
    missed = sum(1 for s in scores if s.status == "missed")
    partial = sum(1 for s in scores if s.status == "partial")
    hit = sum(1 for s in scores if s.status == "hit")
    return {
        "id": benefit.id,
        "name": benefit.name,
        "cadence": benefit.cadence,
        "cap": _money(benefit.cap),
        "annual_cap": _money(benefit.annual_cap) if benefit.annual_cap is not None else None,
        "detection": benefit.detection,
        "used_mode": benefit.used_mode,
        "notes": benefit.notes,
        "sources": list(benefit.sources),
        "totals": {
            "used": _money(used_all),
            "cap": _money(cap_all),
            "hit": hit,
            "partial": partial,
            "missed": missed,
            "periods": len(scores),
        },
        "years": [],
        "quarters": [],
        "periods": [_period_dict(s) for s in scores],
    }


def build_report(
    *,
    statements_dir: Path | None = None,
    today: date | None = None,
    accounts_path: Path | None = None,
) -> dict:
    today = today or date.today()
    txns = collect_txns(statements_dir or STATEMENTS_DIR)
    accounts = _load_accounts(accounts_path)
    present = sorted({t.source for t in txns} & set(CARDS))
    cards_out: list[dict] = []
    warnings: list[str] = []

    for card_id in present:
        card = CARDS[card_id]
        cov = coverage_for(txns, card_id, today)
        if cov is None:
            continue
        ann = accounts.get(card_id) or infer_anniversary(txns, card)
        if ann is None and any(
            b.card == card_id and b.cadence == "anniversary_year" for b in BENEFITS
        ):
            warnings.append(
                f"{card.name}: no annual-fee row and no config/card_accounts.json "
                f"anniversary; anniversary-year benefits are skipped."
            )
        benefits_out = []
        for b in BENEFITS:
            if b.card != card_id:
                continue
            if b.cadence == "anniversary_year" and ann is None:
                continue
            scored = score_benefit(b, txns, today=today, anniversary_md=ann, coverage=cov)
            if not scored["periods"]:
                continue
            benefits_out.append(scored)
        used = sum(Decimal(str(b["totals"]["used"])) for b in benefits_out)
        cap = sum(Decimal(str(b["totals"]["cap"])) for b in benefits_out)
        cards_out.append(
            {
                "id": card.id,
                "name": card.name,
                "annual_fee": _money(card.annual_fee),
                "recurring_annual_value": _money(card.recurring_annual_value),
                "notes": card.notes,
                "anniversary": f"{ann[0]:02d}-{ann[1]:02d}" if ann else None,
                "coverage_start": cov[0].isoformat(),
                "coverage_end": cov[1].isoformat(),
                "totals": {"used": _money(used), "cap": _money(cap)},
                "benefits": benefits_out,
            }
        )

    skipped_stems = sorted({t.source for t in txns} - set(CARDS) - {"chase-debit"})
    if skipped_stems:
        warnings.append(
            "No use-it-or-lose-it credits catalogued for: " + ", ".join(skipped_stems)
        )

    return {
        "as_of": today.isoformat(),
        "facts_checked": FACTS_CHECKED.isoformat(),
        "warnings": warnings,
        "cards": cards_out,
        "summary": {
            "used": _money(sum(Decimal(str(c["totals"]["used"])) for c in cards_out)),
            "cap": _money(sum(Decimal(str(c["totals"]["cap"])) for c in cards_out)),
        },
    }


def _bar(used: float, cap: float, width: int = 16) -> str:
    if cap <= 0:
        return " " * width
    frac = max(0.0, min(1.0, used / cap))
    filled = round(frac * width)
    return "█" * filled + "░" * (width - filled)


def _status_tag(status: str) -> str:
    return {
        "hit": "HIT",
        "partial": "PARTIAL",
        "missed": "MISSED",
        "in_progress": "OPEN",
    }.get(status, status.upper())


def format_report(report: dict) -> str:
    lines: list[str] = []
    lines.append(
        f"Credit-card benefit redemptions  as of {report['as_of']}  "
        f"(issuer facts checked {report['facts_checked']})"
    )
    s = report["summary"]
    lines.append(
        f"Across tracked windows: ${s['used']:.2f} / ${s['cap']:.2f} captured"
    )
    for w in report.get("warnings") or []:
        lines.append(f"WARNING: {w}")
    lines.append("")
    for card in report["cards"]:
        lines.append(
            f"{card['name']}  annual fee ${card['annual_fee']:.0f}  "
            f"recurring credits ${card['recurring_annual_value']:.0f}/yr"
            + (f"  anniversary {card['anniversary']}" if card["anniversary"] else "")
        )
        lines.append(f"  {card['notes']}")
        lines.append(
            f"  captured in statement window: "
            f"${card['totals']['used']:.2f} / ${card['totals']['cap']:.2f}"
        )
        lines.append("")
        for b in card["benefits"]:
            t = b["totals"]
            lines.append(
                f"  {b['name']}  ${b['cap']:.2f}/{b['cadence']}"
                + (f"  (${b['annual_cap']:.0f}/yr)" if b["annual_cap"] else "")
                + f"  [{b['detection']}]"
            )
            if b["notes"]:
                lines.append(f"    {b['notes']}")
            for p in b["periods"]:
                conf = "" if p["confidence"] == "posted" else f"  ({p['confidence']})"
                spend_bit = ""
                if p["eligible_spend"]:
                    spend_bit = f"  eligible spend ${p['eligible_spend']:.2f}"
                elif p["posted_credits"] and p["confidence"] == "posted":
                    spend_bit = f"  credits ${p['posted_credits']:.2f}"
                lines.append(
                    f"      {p['label']:<22} {_bar(p['used'], p['cap'])}  "
                    f"${p['used']:.2f} / ${p['cap']:.2f}  {_status_tag(p['status'])}"
                    f"{conf}{spend_bit}"
                )
            lines.append("")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def write_json(report: dict, path: Path | None = None) -> Path:
    out = path or (OUTPUT_DIR / "benefits.json")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return out
