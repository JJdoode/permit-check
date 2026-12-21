#!/usr/bin/env python3
"""Opportunity Monitor — a weekly, scored feed of the public opportunities a
specific kind of business should bid on or chase.

    python3 monitor.py --vertical electrical --metro chicago

Writes a one-page PDF and a full CSV into ./out/.
Every row comes from a live public record fetched at run time, and every row
carries the URL of the record it came from.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
from pathlib import Path

import render
import score
import sources

HERE = Path(__file__).resolve().parent
CONFIG = HERE / "config"

SAM_NOTE = (
    "Federal contract opportunities: SAM.gov public search endpoint, no key, "
    "US federal procurement data (public domain)."
)
USASPENDING_NOTE = (
    "Federal awards: USAspending.gov documented API, no key, public domain."
)


def permit_note(metro: dict) -> str:
    pm = metro.get("permit_map") or {}
    terms = metro.get("permits_terms", "published as open data")
    if metro.get("source") == "phoenix_portal":
        return (
            f"Building permits: {metro['label']} PDD Online issued-permit search "
            f"(pddonline.phoenix.gov), no account, no key, {terms}."
        )
    return (
        f"Building permits: {metro['label']} open data (dataset {pm.get('dataset')}), "
        f"no key, {terms}."
    )


def licence_note(metro: dict) -> str:
    return (
        f"Business licences: {metro['label']} open data "
        f"(dataset {metro.get('licenses_dataset')}), no key, same terms."
    )


def load_config(name: str) -> dict:
    return json.loads((CONFIG / name).read_text())


def _addr_key(address: str) -> str:
    """Street number + first street token, enough to match a licence to a permit."""
    parts = re.findall(r"[A-Za-z0-9]+", (address or "").upper())
    if len(parts) < 2:
        return ""
    return f"{parts[0]}|{parts[1]}"


def build_brief(
    vertical_key: str,
    metro_key: str,
    days: int,
    min_cost: int,
    with_awards: bool,
    as_of: dt.date | None = None,
) -> dict:
    verticals = load_config("verticals.json")
    metros = load_config("metros.json")
    if vertical_key not in verticals:
        sys.exit(f"unknown vertical '{vertical_key}'. known: {', '.join(verticals)}")
    if metro_key not in metros:
        sys.exit(f"unknown metro '{metro_key}'. known: {', '.join(metros)}")

    vertical = verticals[vertical_key]
    metro = metros[metro_key]

    print(f"[1/4] {metro['label']} building permits, last {days} days over ${min_cost:,} …", flush=True)
    if metro.get("source") == "phoenix_portal":
        permits = sources.phoenix_permits(metro, days, min_cost, end=as_of)
        permit_total = sources.phoenix_permit_count(metro, days, end=as_of)
    else:
        permits = sources.socrata_permits(metro, days, min_cost, end=as_of)
        permit_total = sources.socrata_permit_count(metro, days, end=as_of)
    print(f"      {len(permits)} permits over ${min_cost:,} of {permit_total} issued", flush=True)

    print(f"[2/4] {metro['label']} business licences, last {days} days …", flush=True)
    licences = sources.chicago_licenses(metro, days, end=as_of)
    print(f"      {len(licences)} new licences in signal categories", flush=True)

    print(f"[3/4] SAM.gov federal opportunities for {vertical['short']} …", flush=True)
    bids = sources.sam_opportunities(vertical, metro, today=as_of)
    print(f"      {len(bids)} open notices in {metro['state']}", flush=True)

    awards = []
    if with_awards:
        print(f"[4/4] USAspending award history, last 12 months …", flush=True)
        try:
            awards = sources.usaspending_awards(vertical, metro, end=as_of)
            print(f"      {len(awards)} awards", flush=True)
        except Exception as exc:  # noqa: BLE001 - a sidebar is not worth failing the brief
            print(f"      skipped: {exc}", flush=True)

    # Drop pre-opening licences that already have a permit at the same address.
    permit_keys = {_addr_key(p["address"]) for p in permits}
    licences = [l for l in licences if _addr_key(l["address"]) not in permit_keys]

    rows = []
    for b in bids:
        b["estimated_value"] = score.extract_value(b.get("description", ""))
        rows.append(score.score_bid(b, vertical))
    rows += [score.score_pipeline(p, vertical) for p in permits]
    rows += [score.score_preopening(l, vertical) for l in licences]

    rows.sort(key=lambda r: (-r["score"], r.get("deadline") or "9999", r.get("issue_date") or ""))

    construction_value = sum(p.get("reported_cost") or 0 for p in permits)
    package_value = sum(r.get("estimated_value") or 0 for r in rows if r["kind"] == "pipeline")
    open_packages = sum(1 for r in rows if r["kind"] == "pipeline" and r.get("package_status") == "open")
    closing_soon = sum(
        1
        for r in rows
        if r["kind"] == "bid"
        and r.get("deadline")
        and 0 <= score._days_until(r["deadline"]) <= 14
    )

    today = as_of or dt.date.today()
    start = today - dt.timedelta(days=days)
    window_label = f"{start.strftime('%b %-d')}–{today.strftime('%b %-d, %Y')}"

    notes = []
    if permits:
        notes.append(permit_note(metro))
    if licences:
        notes.append(licence_note(metro))
    if bids:
        notes.append(SAM_NOTE)
    if awards:
        notes.append(USASPENDING_NOTE)

    return {
        "vertical": vertical,
        "metro": metro,
        "generated": today.isoformat(),
        "generated_label": today.strftime("%B %-d, %Y"),
        "window_label": window_label,
        "days": days,
        "rows": rows,
        "awards": awards,
        "source_notes": notes,
        "contacts_published": bool((metro.get("permit_map") or {}).get("contacts")),
        "value_published": bool((metro.get("permit_map") or {}).get("cost_field")),
        "summary": {
            "permit_total": permit_total,
            "total": len(rows),
            "pipeline": sum(1 for r in rows if r["kind"] == "pipeline"),
            "bids": sum(1 for r in rows if r["kind"] == "bid"),
            "preopening": sum(1 for r in rows if r["kind"] == "preopening"),
            "construction_value": construction_value,
            "package_value": package_value,
            "open_packages": open_packages,
            "closing_soon": closing_soon,
        },
    }


def main() -> None:
    ap = argparse.ArgumentParser(description="Generate a weekly opportunity brief.")
    ap.add_argument("--vertical", default="electrical", help="trade key from config/verticals.json")
    ap.add_argument("--metro", default="chicago", help="metro key from config/metros.json")
    ap.add_argument("--days", type=int, default=14, help="look-back window in days")
    ap.add_argument("--min-cost", type=int, default=250_000, help="minimum reported construction cost")
    ap.add_argument("--top", type=int, default=12, help="rows on the one-page PDF")
    ap.add_argument("--out", default="out", help="output directory")
    ap.add_argument("--no-awards", action="store_true", help="skip the USAspending sidebar")
    ap.add_argument(
        "--as-of",
        default="",
        help="last day of the window, YYYY-MM-DD (default: today). Makes a run reproducible.",
    )
    args = ap.parse_args()

    as_of = dt.date.fromisoformat(args.as_of) if args.as_of else None
    brief = build_brief(
        args.vertical, args.metro, args.days, args.min_cost, not args.no_awards, as_of=as_of
    )

    out = Path(args.out)
    stamp = (as_of or dt.date.today()).isoformat()
    stem = f"opportunity-monitor-{args.metro}-{args.vertical}-{stamp}"
    pdf_path = render.render_pdf(brief, out / f"{stem}.pdf", max_rows=args.top)
    csv_path = render.render_csv(brief, out / f"{stem}.csv")

    pages = pdf_path.read_bytes().count(b"/Type /Page") - pdf_path.read_bytes().count(b"/Type /Pages")
    if pages != 1:
        sys.exit(f"brief rendered to {pages} pages; lower --top (currently {args.top})")

    s = brief["summary"]
    print()
    print(f"  {s['total']} opportunities scored")
    print(f"  {s['pipeline']} projects entering construction, {s['open_packages']} with the package still open")
    print(f"  {s['bids']} open formal solicitations, {s['closing_soon']} closing within 14 days")
    print(f"  ${s['construction_value']:,.0f} of published construction value")
    print(f"  ${s['package_value']:,.0f} of estimated {brief['vertical']['short_display']} package value")
    print()
    print(f"  PDF  {pdf_path}")
    print(f"  CSV  {csv_path}")


if __name__ == "__main__":
    main()
