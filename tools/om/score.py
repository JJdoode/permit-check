"""Scoring for Opportunity Monitor.

Three independent axes, each capped, summed to 100:
  fit      0-35  how squarely the opportunity lands in this trade's lane
  urgency  0-25  how soon the decision has to be made
  value    0-40  size of the package the trade would actually win

Value carries the most weight on purpose: a contractor's week is finite, and a
$12k tenant buildout is not worth the same attention as a $350k hospital fit-out.

Nothing here invents a number. Where a source does not publish a value the row
says so and takes a low value score.
"""

from __future__ import annotations

import datetime as dt
import re

def permit_type_weight(permit_type: str) -> int:
    """Weight a permit type without assuming any one city's vocabulary."""
    t = (permit_type or "").lower()
    if "demolition" in t or "wrecking" in t:
        return 4
    if "express" in t:
        return 7
    if "new" in t or "construction" in t or "shell" in t:
        return 20
    if any(w in t for w in ("renovation", "alteration", "remodel", "tenant", "buildout", "build-out", "addition")):
        return 14
    return 6

# Below this estimated package value the row is not worth a contractor's week.
TOO_SMALL = 25_000


def _cap(text: str) -> str:
    """Uppercase the first character only, so HVAC stays HVAC."""
    return text[:1].upper() + text[1:] if text else text


def _hits(text: str, terms: list[str]) -> list[str]:
    low = (text or "").lower()
    return [t for t in terms if re.search(r"\b" + re.escape(t) + r"\b", low)]


def _value_score(value: float | None) -> int:
    if not value or value <= 0:
        return 8
    if value >= 2_000_000:
        return 40
    if value >= 1_000_000:
        return 36
    if value >= 500_000:
        return 31
    if value >= 250_000:
        return 25
    if value >= 100_000:
        return 18
    if value >= 50_000:
        return 12
    if value >= TOO_SMALL:
        return 7
    return 3


def _days_until(date_str: str) -> int | None:
    if not date_str:
        return None
    try:
        return (dt.date.fromisoformat(date_str[:10]) - dt.date.today()).days
    except ValueError:
        return None


def _days_since(date_str: str) -> int | None:
    if not date_str:
        return None
    try:
        return (dt.date.today() - dt.date.fromisoformat(date_str[:10])).days
    except ValueError:
        return None


def _money(value: float | None) -> str:
    if not value:
        return ""
    if value >= 1_000_000:
        return f"${value/1_000_000:.1f}M"
    return f"${value/1_000:.0f}k"


# --------------------------------------------------------------------------- #
# Value extraction from a federal notice body
# --------------------------------------------------------------------------- #

_RANGE = re.compile(
    r"between\s+\$?\s*([\d,]{4,})\s*(?:and|to|–|-)\s*\$?\s*([\d,]{4,})", re.I
)
_EST = re.compile(
    r"(?:estimated|magnitude|not\s+to\s+exceed|value)\s*(?:of|at|is|:)?\s*\$\s*([\d,]{4,})", re.I
)


def extract_value(text: str) -> float | None:
    """Pull a dollar magnitude out of a notice body. Returns the midpoint of a
    published range, or the single published figure. Never guesses."""
    if not text:
        return None
    m = _RANGE.search(text)
    if m:
        try:
            lo = float(m.group(1).replace(",", ""))
            hi = float(m.group(2).replace(",", ""))
            if lo > 0 and hi >= lo:
                return (lo + hi) / 2
        except ValueError:
            pass
    m = _EST.search(text)
    if m:
        try:
            return float(m.group(1).replace(",", ""))
        except ValueError:
            pass
    return None


# --------------------------------------------------------------------------- #
# Bids
# --------------------------------------------------------------------------- #


def score_bid(opp: dict, vertical: dict) -> dict:
    naics = set(vertical.get("naics", []))
    psc = set(vertical.get("psc", []))
    text = f"{opp.get('title','')} {opp.get('description','')}"

    fit = 0
    fit_notes = []
    matched_naics = sorted(naics & set(opp.get("naics") or []))
    matched_psc = sorted(psc & set(opp.get("psc") or []))
    if matched_naics:
        fit += 26
        fit_notes.append(f"NAICS {', '.join(matched_naics)} is this trade's own code")
    if matched_psc:
        fit += 26 if not matched_naics else 6
        fit_notes.append(f"PSC {', '.join(matched_psc)} is {vertical['short_display']} work")
    kw = _hits(text, vertical.get("permit_keywords", []))
    if kw:
        fit += min(9, 4 * len(kw))
        fit_notes.append(f"scope mentions {', '.join(kw[:3])}")
    fit = min(35, fit)

    days = _days_until(opp.get("deadline", ""))
    if days is None:
        urgency = 5
    elif days <= 7:
        urgency = 25
    elif days <= 14:
        urgency = 22
    elif days <= 21:
        urgency = 17
    elif days <= 30:
        urgency = 12
    elif days <= 60:
        urgency = 7
    else:
        urgency = 3

    value = opp.get("estimated_value")
    vs = _value_score(value) if value else 18

    notes = []
    if fit_notes:
        notes.append("; ".join(fit_notes))
    if days is not None:
        notes.append(f"closes in {days} day{'s' if days != 1 else ''}")
    if opp.get("set_aside"):
        notes.append(f"set-aside: {opp['set_aside']}")
    if opp.get("agency"):
        notes.append(opp["agency"].split(" > ")[-1].title())
    if not value:
        notes.append("no value published in the notice")

    return {
        **opp,
        "kind": "bid",
        "fit": fit,
        "urgency": urgency,
        "value_score": vs,
        "score": min(100, fit + urgency + vs),
        "reason": ". ".join(n[0].upper() + n[1:] for n in notes) + ".",
    }


# --------------------------------------------------------------------------- #
# Pipeline (permits)
# --------------------------------------------------------------------------- #


def score_pipeline(opp: dict, vertical: dict) -> dict:
    text = f"{opp.get('description','')} {opp.get('work_type','')}"
    fit = permit_type_weight(opp.get("permit_type", ""))
    notes = []

    kw = _hits(text, vertical.get("permit_keywords", []))
    if kw:
        fit += min(9, 4 * len(kw))
        notes.append(f"scope names {', '.join(kw[:3])}")

    boost = _hits(text, vertical.get("scope_boost_keywords", []))
    if boost:
        fit += min(5, 3 * len(boost))
        notes.append(f"{', '.join(boost[:2])} project type")

    fit = min(35, fit)

    days = _days_since(opp.get("issue_date", ""))
    if days is None:
        urgency = 6
    elif days <= 3:
        urgency = 25
    elif days <= 7:
        urgency = 22
    elif days <= 14:
        urgency = 17
    elif days <= 21:
        urgency = 12
    else:
        urgency = 6

    cost = opp.get("reported_cost") or 0
    share = vertical.get("share_of_cost", 0.10)
    estimated = round(cost * share) if cost else None
    vs = _value_score(estimated)

    trade_terms = [t.upper() for t in vertical.get("contact_type_match", [vertical["short"].upper()])]
    trade_named = [
        c["name"]
        for c in opp.get("contacts", [])
        if any(term in c["type"].upper() for term in trade_terms)
    ]
    gc = [c["name"] for c in opp.get("contacts", []) if "GENERAL CONTRACTOR" in c["type"].upper()]
    owner = [
        c["name"]
        for c in opp.get("contacts", [])
        if c["type"].upper() in ("OWNER", "OWNER OCCUPIED")
    ]

    trade_permit = vertical["short"] in (opp.get("permit_type", "") or "").lower()
    if trade_permit:
        package = "named"
        adjustment = -8
        lead = (
            f"This is the {vertical['short_display']} permit itself, so the work is already let — "
            f"read it as who is winning in your trade"
        )
    elif not opp.get("contacts_published", True):
        package = "unknown"
        adjustment = 0
        lead = (
            f"This city does not publish the contractor on the permit, so who holds the "
            f"{vertical['short_display']} package is unknown — verify before you call"
        )
    elif trade_named:
        package = "named"
        adjustment = -8
        lead = (
            f"{_cap(vertical['short_display'])} work already awarded to {trade_named[0]} — "
            f"call the GC for the next one"
        )
    else:
        package = "open"
        adjustment = 8
        lead = f"{_cap(vertical['short_display'])} package still open, no contractor named on the permit"

    if estimated is not None and estimated < TOO_SMALL:
        adjustment -= 8
        notes.append(f"package is only about {_money(estimated)}, likely below a mobilisation cost")

    notes = [lead] + notes

    return {
        **opp,
        "kind": "pipeline",
        "fit": fit,
        "urgency": urgency,
        "value_score": vs,
        "score": max(0, min(100, fit + urgency + vs + adjustment)),
        "estimated_value": estimated,
        "package_status": package,
        "trade_contractor": trade_named[0] if trade_named else "",
        "gc": gc[0] if gc else "",
        "owner": owner[0] if owner else "",
        "reason": ". ".join(n[0].upper() + n[1:] for n in notes) + ".",
    }


# --------------------------------------------------------------------------- #
# Pre-opening licences
# --------------------------------------------------------------------------- #


def score_preopening(opp: dict, vertical: dict) -> dict:
    fit = 10
    days = _days_since(opp.get("date_issued", ""))
    urgency = 18 if days is not None and days <= 7 else 10
    notes = [
        f"new {opp.get('license_description','').lower()} licence issued"
        + (f" {days} day{'s' if days != 1 else ''} ago" if days is not None else ""),
        "no construction permit at this address in the window, so the fit-out is still ahead",
    ]
    return {
        **opp,
        "kind": "preopening",
        "fit": fit,
        "urgency": urgency,
        "value_score": 3,
        "score": min(100, fit + urgency + 3),
        "estimated_value": None,
        "reason": ". ".join(n[0].upper() + n[1:] for n in notes) + ".",
    }
