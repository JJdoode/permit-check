"""Rendering for Opportunity Monitor: a one-page PDF and a full CSV."""

from __future__ import annotations

import csv
import datetime as dt
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import inch
from reportlab.platypus import (
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

INK = colors.HexColor("#14181f")
MUTED = colors.HexColor("#5c6672")
RULE = colors.HexColor("#d6dbe1")
ACCENT = colors.HexColor("#0b5fff")
BAND = colors.HexColor("#f4f6f9")
OPEN = colors.HexColor("#0a6b3d")

PAGE_W, PAGE_H = letter
MARGIN = 0.45 * inch
CONTENT_W = PAGE_W - 2 * MARGIN


def _money(value: float | None) -> str:
    if not value:
        return "—"
    if value >= 1_000_000:
        return f"${value/1_000_000:.1f}M"
    if value >= 1_000:
        return f"${value/1_000:.0f}k"
    return f"${value:.0f}"


def _short_date(iso: str) -> str:
    if not iso:
        return "—"
    try:
        d = dt.date.fromisoformat(iso[:10])
    except ValueError:
        return iso[:10]
    return d.strftime("%b %-d")


def _clip(text: str, limit: int) -> str:
    text = " ".join((text or "").split())
    if len(text) <= limit:
        return text
    return text[: limit - 1].rsplit(" ", 1)[0] + "…"


def _styles() -> dict:
    return {
        "kicker": ParagraphStyle(
            "kicker", fontName="Helvetica-Bold", fontSize=7, leading=8.5,
            textColor=ACCENT, spaceAfter=1,
        ),
        "title": ParagraphStyle(
            "title", fontName="Helvetica-Bold", fontSize=15.5, leading=17.5,
            textColor=INK, spaceAfter=1,
        ),
        "sub": ParagraphStyle(
            "sub", fontName="Helvetica", fontSize=7.6, leading=9.6,
            textColor=MUTED, spaceAfter=5,
        ),
        "stat": ParagraphStyle(
            "stat", fontName="Helvetica-Bold", fontSize=12, leading=13, textColor=INK,
        ),
        "statlabel": ParagraphStyle(
            "statlabel", fontName="Helvetica", fontSize=6, leading=7.4, textColor=MUTED,
        ),
        "cell": ParagraphStyle(
            "cell", fontName="Helvetica", fontSize=6.6, leading=7.9,
            textColor=INK, alignment=TA_LEFT,
        ),
        "cellbold": ParagraphStyle(
            "cellbold", fontName="Helvetica-Bold", fontSize=6.6, leading=7.9, textColor=INK,
        ),
        "cellmuted": ParagraphStyle(
            "cellmuted", fontName="Helvetica", fontSize=6.2, leading=7.5, textColor=MUTED,
        ),
        "head": ParagraphStyle(
            "head", fontName="Helvetica-Bold", fontSize=6, leading=7.2, textColor=MUTED,
        ),
        "note": ParagraphStyle(
            "note", fontName="Helvetica", fontSize=5.9, leading=7.4, textColor=MUTED,
        ),
        "sectionhead": ParagraphStyle(
            "sectionhead", fontName="Helvetica-Bold", fontSize=7.6, leading=9,
            textColor=INK, spaceBefore=5, spaceAfter=1,
        ),
        "sectionnote": ParagraphStyle(
            "sectionnote", fontName="Helvetica-Oblique", fontSize=6.1, leading=7.4,
            textColor=MUTED, spaceAfter=2.5,
        ),
    }


def _section(title: str, note: str, rows: list[dict], styles: dict, v: dict, brief_contacts: bool = True) -> list:
    flow: list = [Paragraph(title, styles["sectionhead"])]
    if note:
        flow.append(Paragraph(note, styles["sectionnote"]))
    if not rows:
        flow.append(Paragraph("Nothing in this lane this week.", styles["cellmuted"]))
        return flow

    header = [
        Paragraph("#", styles["head"]),
        Paragraph("OPPORTUNITY", styles["head"]),
        Paragraph("WHY IT MATCHES", styles["head"]),
        Paragraph("CALL", styles["head"]),
        Paragraph("WHEN", styles["head"]),
        Paragraph("EST. VALUE", styles["head"]),
        Paragraph("SCORE", styles["head"]),
    ]
    data = [header]
    for i, row in enumerate(rows, start=1):
        if row["kind"] == "bid":
            title_html = f"<b>{_clip(row['title'], 66)}</b>"
            meta = (
                f"{row.get('agency','').split(' > ')[-1].title()} · "
                f"{row.get('state','')} {row.get('zip') or ''}"
            ).strip()
            when = f"closes {_short_date(row.get('deadline',''))}"
            call = "Contracting office"
        elif row["kind"] == "pipeline":
            title_html = f"<b>{_clip(row['description'], 66)}</b>"
            ptype = (
                row.get("permit_type", "")
                .replace("PERMIT - ", "")
                .replace("PERMIT – ", "")
                .title()
            )
            meta = f"{_clip(row.get('address',''), 40)} · Ward {row.get('ward','?')} · {ptype}"
            when = f"issued {_short_date(row.get('issue_date',''))}"
            call = row.get("gc") or row.get("owner") or "—"
        else:
            title_html = f"<b>{_clip(row.get('legal_name',''), 66)}</b>"
            meta = f"{_clip(row.get('address',''), 40)} · {row.get('license_description','')}"
            when = f"issued {_short_date(row.get('date_issued',''))}"
            call = "Owner"

        title_cell = Paragraph(
            f"{title_html}<br/><font size=5.7 color='#5c6672'>{meta}</font>", styles["cell"]
        )
        data.append(
            [
                Paragraph(str(i), styles["cellbold"]),
                title_cell,
                Paragraph(_clip(row["reason"], 150), styles["cellmuted"]),
                Paragraph(_clip(call, 34), styles["cellmuted"]),
                Paragraph(when, styles["cellmuted"]),
                Paragraph(_money(row.get("estimated_value")), styles["cell"]),
                Paragraph(f"<b>{row['score']}</b>", styles["cell"]),
            ]
        )

    widths = [11, 150, 148, 72, 44, 40, 27]
    scale = CONTENT_W / sum(widths)
    table = Table(data, colWidths=[w * scale for w in widths], repeatRows=1)
    table.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("TOPPADDING", (0, 0), (-1, -1), 2.1),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 2.1),
                ("LEFTPADDING", (0, 0), (-1, -1), 2.2),
                ("RIGHTPADDING", (0, 0), (-1, -1), 2.2),
                ("LINEBELOW", (0, 0), (-1, 0), 0.6, INK),
                ("LINEBELOW", (0, 1), (-1, -2), 0.25, RULE),
                ("ALIGN", (5, 0), (6, -1), "RIGHT"),
            ]
        )
    )
    flow.append(table)
    return flow


def render_pdf(brief: dict, path: Path, max_rows: int = 12) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    styles = _styles()
    v = brief["vertical"]
    m = brief["metro"]
    s = brief["summary"]

    doc = SimpleDocTemplate(
        str(path), pagesize=letter,
        leftMargin=MARGIN, rightMargin=MARGIN,
        topMargin=MARGIN, bottomMargin=0.35 * inch,
        title=f"Opportunity Monitor — {m['label']} {v['short']}",
        author="Opportunity Monitor",
        subject=f"Weekly brief, week of {brief['window_label']}",
    )

    story: list = []
    story.append(Paragraph("OPPORTUNITY MONITOR · WEEKLY BRIEF", styles["kicker"]))
    story.append(
        Paragraph(
            f"{m['label']} {v['label'].lower()} — week of {brief['window_label']}",
            styles["title"],
        )
    )
    story.append(
        Paragraph(
            f"Every row is a live public record pulled {brief['generated_label']}. "
            f"{s['total']} scored opportunities: {s['bids']} formal solicitations and "
            f"{s['pipeline']} projects entering construction, {s['open_packages']} of them with the "
            f"{v['short_display']} package still open. Full list, with source URLs, in the CSV.",
            styles["sub"],
        )
    )

    stat_cells = [
        ("OPPORTUNITIES", str(s["total"])),
        ("CONSTRUCTION VALUE", _money(s["construction_value"])),
        (f"{v['short_display'].upper()} PACKAGE VALUE (EST.)", _money(s["package_value"])),
        ("PACKAGES STILL OPEN", str(s["open_packages"])),
        ("SOLICITATIONS CLOSING <14D", str(s["closing_soon"])),
    ]
    stat_table = Table(
        [[Paragraph(val, styles["stat"]) for _, val in stat_cells],
         [Paragraph(lbl, styles["statlabel"]) for lbl, _ in stat_cells]],
        colWidths=[CONTENT_W / len(stat_cells)] * len(stat_cells),
    )
    stat_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), BAND),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 5),
                ("RIGHTPADDING", (0, 0), (-1, -1), 3),
                ("TOPPADDING", (0, 0), (0, 0), 4),
                ("BOTTOMPADDING", (0, 1), (-1, 1), 4),
                ("TOPPADDING", (0, 1), (-1, 1), 0),
                ("LINEAFTER", (0, 0), (-2, -1), 0.4, colors.white),
            ]
        )
    )
    story.append(stat_table)

    bids = [r for r in brief["rows"] if r["kind"] == "bid"]
    pipeline = [r for r in brief["rows"] if r["kind"] == "pipeline"]
    preopening = [r for r in brief["rows"] if r["kind"] == "preopening"]

    bid_slots = min(3, max(2, max_rows // 4))
    pipe_slots = max_rows - bid_slots

    story += _section(
        "BID NOW — formal solicitations and early notices with a deadline",
        "Federal notices open to bid, filtered to this trade's NAICS and PSC codes and to the metro's states.",
        bids[:bid_slots],
        styles,
        v,
    )
    story += _section(
        "CHASE NOW — projects entering construction",
        (
            f"Permits issued in the window. 'Package still open' means no {v['short_display']} contractor is named on the permit yet."
            if brief.get("contacts_published", True)
            else "Permits issued in the window. This city does not publish the contractor on the permit, so treat each row as a project to qualify, not a confirmed opening."
        ),
        pipeline[:pipe_slots],
        styles,
        v,
        brief.get("contacts_published", True),
    )

    if preopening:
        story.append(
            Paragraph(
                f"<b>Also in the CSV:</b> {len(preopening)} new business licences in the window with no "
                f"construction permit at the same address — a weaker signal, useful for calling ahead of a fit-out.",
                styles["note"],
            )
        )

    if brief.get("awards"):
        story.append(Paragraph("WHO IS WINNING THIS WORK IN THIS METRO", styles["sectionhead"]))
        award_rows = []
        for a in brief["awards"][:3]:
            award_rows.append(
                [
                    Paragraph(_clip(a["recipient"], 44), styles["cell"]),
                    Paragraph(_money(a["amount"]), styles["cell"]),
                    Paragraph(_clip(a["description"], 92), styles["cellmuted"]),
                    Paragraph(_clip(a["agency"] or "", 34), styles["cellmuted"]),
                ]
            )
        at = Table(
            award_rows,
            colWidths=[CONTENT_W * 0.34, CONTENT_W * 0.08, CONTENT_W * 0.41, CONTENT_W * 0.17],
        )
        at.setStyle(
            TableStyle(
                [
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("TOPPADDING", (0, 0), (-1, -1), 1.8),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 1.8),
                    ("LEFTPADDING", (0, 0), (-1, -1), 2.5),
                    ("LINEBELOW", (0, 0), (-1, -2), 0.25, RULE),
                    ("ALIGN", (1, 0), (1, -1), "RIGHT"),
                ]
            )
        )
        story.append(at)
        story.append(
            Paragraph(
                "Federal awards in this trade and metro over the last 12 months, from USAspending. "
                "It shows who already holds the agency relationships.",
                styles["note"],
            )
        )

    story.append(Spacer(1, 4))
    story.append(
        Paragraph("<b>Sources and licence.</b> " + " ".join(brief["source_notes"]), styles["note"])
    )
    story.append(
        Paragraph(
            f"<b>How to read the score.</b> Fit 0-35 (does the scope land in this trade), "
            f"urgency 0-25 (how soon you must act), value 0-40 (size of the package you would win). "
            f"Estimated package value is published construction cost times "
            f"{int(v['share_of_cost']*100)}%, the midpoint of the trade's normal share. "
            f"{v['share_note']} It is an estimate, not a bid.",
            styles["note"],
        )
    )

    doc.build(story)
    return path


CSV_FIELDS = [
    "rank", "kind", "score", "fit", "urgency", "value_score",
    "title", "reason", "estimated_value", "reported_cost",
    "deadline", "posted_or_issued", "address", "ward",
    "buyer_or_agency", "gc", "trade_contractor", "package_status",
    "permit_number", "solicitation_number", "source", "source_url", "source_page",
]


def render_csv(brief: dict, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=CSV_FIELDS, extrasaction="ignore")
        writer.writeheader()
        for i, row in enumerate(brief["rows"], start=1):
            if row["kind"] == "bid":
                title = row.get("title", "")
                when = row.get("deadline", "")
                address = f"{row.get('state','')} {row.get('zip') or ''}".strip()
                buyer = row.get("agency", "")
                permit = ""
                sol = row.get("solicitation_number") or ""
                source = "SAM.gov federal contract opportunities"
            elif row["kind"] == "pipeline":
                title = row.get("description", "")
                when = row.get("issue_date", "")
                address = row.get("address", "")
                buyer = row.get("owner", "")
                permit = row.get("permit_number", "")
                sol = ""
                source = "City of Chicago building permits"
            else:
                title = f"{row.get('legal_name','')} — {row.get('license_description','')}"
                when = row.get("date_issued", "")
                address = row.get("address", "")
                buyer = row.get("legal_name", "")
                permit = ""
                sol = ""
                source = "City of Chicago business licences"

            writer.writerow(
                {
                    "rank": i,
                    "kind": row["kind"],
                    "score": row["score"],
                    "fit": row["fit"],
                    "urgency": row["urgency"],
                    "value_score": row["value_score"],
                    "title": title,
                    "reason": row["reason"],
                    "estimated_value": row.get("estimated_value") or "",
                    "reported_cost": row.get("reported_cost") or "",
                    "deadline": row.get("deadline", ""),
                    "posted_or_issued": when,
                    "address": address,
                    "ward": row.get("ward", ""),
                    "buyer_or_agency": buyer,
                    "gc": row.get("gc", ""),
                    "trade_contractor": row.get("trade_contractor", ""),
                    "package_status": row.get("package_status", ""),
                    "permit_number": permit,
                    "solicitation_number": sol,
                    "source": source,
                    "source_url": row.get("source_url", ""),
                    "source_page": row.get("source_human_url", "") or row.get("source_url", ""),
                }
            )
    return path
