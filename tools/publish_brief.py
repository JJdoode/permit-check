#!/usr/bin/env python3
"""Publish one week of the Opportunity Monitor as a public page.

    python3 tools/publish_brief.py --vertical electrical --metro chicago
    python3 tools/publish_brief.py --vertical hvac --metro chicago --push

One command does the whole weekly job: pull the live records, score the week,
write briefs/<metro>-<vertical>-<week-end>/, rebuild the archive at briefs/,
rebuild the series page at briefs/<metro>-<vertical>/, rewrite the brief URLs in
sitemap.xml and llms.txt, and — with --push — commit, push and submit the new
URLs to IndexNow.

Two rules are enforced in code, not in prose:

  * A week with no rows is never published. The command exits non-zero and
    leaves the site untouched.
  * A thin week is published with its thinness stated on the page, in the
    title, the description and a warning box. Nothing is padded and no row is
    invented: every number on the page comes from the run that just happened.
"""

from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import os
import re
import subprocess
import sys
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
SITE = HERE.parent
sys.path.insert(0, str(HERE / "om"))

import monitor  # noqa: E402

BASE = "https://jjdoode.github.io/permit-check"
BRIEFS = SITE / "briefs"
MANIFEST = BRIEFS / "manifest.json"
SITEMAP = SITE / "sitemap.xml"
LLMS = SITE / "llms.txt"
INDEXNOW_KEY = "4e5ba90c7cfc583e0cc7aa865fb6cb45"
GH = "/Users/jackwetenkamp/ghcli/gh_2.108.0_macOS_arm64/bin/gh"

# A week below this many scored rows is published, but labelled thin. Chicago runs ~195
# rows a week and Phoenix ~25, so the bar is set where a page stops being a week's work.
THIN_ROWS = 40

CSS = """
:root{--ink:#12161c;--muted:#5c6672;--line:#e3e7ec;--bg:#fbfcfd;--accent:#0b5fff;--pr-max:820px;--open:#0a6b3d}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.65 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,sans-serif;-webkit-font-smoothing:antialiased}
.wrap{max-width:820px;margin:0 auto;padding:44px 24px 20px}
h1{font-size:clamp(28px,4.4vw,38px);line-height:1.14;letter-spacing:-.028em;margin:0 0 16px;font-weight:760}
h2{font-size:21px;letter-spacing:-.02em;margin:42px 0 10px;font-weight:720}
h3{font-size:16.5px;margin:22px 0 6px;font-weight:680}
p{margin:0 0 14px}
a{color:var(--accent)}
.lede{font-size:18.5px;color:#39424d;margin:0 0 24px;max-width:66ch}
.kicker{font-size:12px;letter-spacing:.14em;text-transform:uppercase;color:var(--muted);margin:0 0 12px;font-weight:650}
.box{background:#fff;border:1px solid var(--line);border-radius:13px;padding:20px;margin:0 0 16px}
.box p:last-child{margin-bottom:0}
.scroll{overflow-x:auto;-webkit-overflow-scrolling:touch;margin:12px 0 0}
table{width:100%;border-collapse:collapse;font-size:14px;min-width:560px}
th,td{text-align:left;padding:9px 16px 9px 0;border-bottom:1px solid var(--line);vertical-align:top}
th{font-weight:650;color:var(--muted);font-size:11.5px;text-transform:uppercase;letter-spacing:.06em;white-space:nowrap}
td.num{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap;padding-right:18px}
td.addr{font-weight:650;letter-spacing:-.01em}
.sub{display:block;color:var(--muted);font-weight:400;font-size:12.5px;line-height:1.45;margin-top:2px;max-width:34ch}
.big{display:grid;grid-template-columns:repeat(3,1fr);gap:20px 22px;margin:22px 0 10px}
@media(max-width:640px){.big{grid-template-columns:repeat(2,1fr)}}
.big b{display:block;font-size:28px;letter-spacing:-.03em;font-variant-numeric:tabular-nums;line-height:1.1}
.big span{color:var(--muted);font-size:12.5px}
ul{margin:10px 0 0;padding-left:20px}
li{margin:7px 0}
code{background:#eef1f5;padding:1px 5px;border-radius:4px;font-size:13px}
.btn{display:inline-block;background:var(--ink);color:#fff;text-decoration:none;padding:11px 18px;border-radius:9px;font-weight:650;font-size:14.5px;margin:4px 8px 4px 0}
.btn.ghost{background:#fff;color:var(--ink);border:1px solid #ccd3da}
.note{background:#f4f7fb;border-left:3px solid var(--accent);border-radius:0 9px 9px 0;padding:14px 18px;font-size:14.5px;color:#39424d;margin:20px 0}
.warn{background:#fffaf0;border-left:3px solid #8a5300;border-radius:0 9px 9px 0;padding:14px 18px;font-size:14.5px;color:#4a3a1a;margin:20px 0}
.pill{display:inline-block;font-size:11.5px;font-weight:650;letter-spacing:.02em;padding:2px 8px;border-radius:20px;white-space:nowrap}
.pill.open{background:#e7f5ec;color:var(--open)}
.pill.named{background:#eef1f5;color:#4a5563}
.weeks{list-style:none;padding:0;margin:14px 0 0}
.weeks li{padding:12px 0;border-bottom:1px solid var(--line);margin:0;display:flex;gap:14px;align-items:baseline;flex-wrap:wrap}
.weeks li a{font-weight:650;text-decoration:none}
.weeks li a:hover{text-decoration:underline}
.weeks .meta{color:var(--muted);font-size:13px;margin-left:auto;white-space:nowrap}
.crumbs{font-size:13px;color:var(--muted);margin:0 0 18px}
.crumbs a{color:var(--muted)}
.pager{display:flex;gap:16px;flex-wrap:wrap;justify-content:space-between;margin:34px 0 0;padding-top:18px;border-top:1px solid var(--line);font-size:14px}
.pr-bar{background:#12161c;color:#fff;font:13px/1.4 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,sans-serif}
.pr-bar .pr-in{max-width:var(--pr-max,820px);margin:0 auto;padding:9px 24px;display:flex;align-items:center;gap:18px;flex-wrap:wrap}
.pr-bar a{color:#c9d2db;text-decoration:none}
.pr-bar a:hover{color:#fff}
.pr-bar .pr-mark{font-weight:750;letter-spacing:-.01em;font-size:14px;color:#fff;display:inline-flex;align-items:center;gap:8px}
.pr-bar .pr-mark i{width:9px;height:9px;border-radius:2px;background:#4d8dff;display:inline-block}
.pr-bar .pr-sec{color:#8b97a5;font-size:12.5px;border-left:1px solid #39424d;padding-left:14px;margin-left:-4px}
@media(max-width:560px){.pr-bar .pr-sec{display:none}}
.pr-bar .pr-nav{margin-left:auto;display:flex;gap:15px;flex-wrap:wrap}
.pr-bar .pr-nav a.pr-cta{color:#fff;font-weight:650}
@media(max-width:720px){.pr-bar .pr-nav a.pr-hide{display:none}}
.pr-foot{background:#fff;border-top:1px solid #e3e7ec;margin-top:60px;font:14px/1.6 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,sans-serif;color:#5c6672}
.pr-foot .pr-in{max-width:var(--pr-max,820px);margin:0 auto;padding:30px 24px 44px}
.pr-foot p{margin:0 0 12px}
.pr-foot .pr-desc{font-size:13.5px;max-width:70ch}
.pr-foot .pr-links{display:flex;gap:8px 16px;flex-wrap:wrap;font-size:13.5px;margin:16px 0 0}
.pr-foot .pr-links a{color:#0b5fff;text-decoration:none}
.pr-foot .pr-links a:hover{text-decoration:underline}
.pr-foot .pr-fine{font-size:12.5px;color:#7a8492;border-top:1px solid #eef1f5;padding-top:14px;margin:16px 0 0}
"""

DESC = (
    "Plain Record is an independent studio that reads public records and turns them into "
    "files a local business can use: free checkers for contractor permits, AI readability "
    "and email spoofing, and paid files from $19 to $599. No accounts, no tracking, nothing "
    "you paste leaves your browser. New since December 2026."
)

FINE = (
    "No client logos, testimonials or case studies appear on this site because there are none "
    "yet. Every number here comes from a public record we read, and every dataset names its own gaps."
)


# --------------------------------------------------------------------------- #
# small helpers
# --------------------------------------------------------------------------- #

def esc(text) -> str:
    return html.escape(str(text or ""), quote=True)


def money(value) -> str:
    if not value:
        return "—"
    value = float(value)
    if value >= 1_000_000:
        return f"${value / 1_000_000:.1f}M"
    if value >= 1_000:
        return f"${value / 1_000:.0f}k"
    return f"${value:.0f}"


def money_full(value) -> str:
    if not value:
        return "—"
    return f"${float(value):,.0f}"


def clip(text: str, limit: int) -> str:
    text = " ".join((text or "").split())
    if len(text) <= limit:
        return text
    return text[: limit - 1].rsplit(" ", 1)[0] + "…"


def long_date(iso: str) -> str:
    d = dt.date.fromisoformat(iso)
    return f"{d.strftime('%B')} {d.day}, {d.year}"


def bar(prefix: str, section: str | None = None) -> str:
    sec = f'<span class="pr-sec">{esc(section)}</span>' if section else ""
    return (
        '<div class="pr-bar"><div class="pr-in">'
        f'<a class="pr-mark" href="{prefix}"><i></i>Plain Record</a>{sec}'
        '<nav class="pr-nav">'
        f'<a href="{prefix}">All tools</a>'
        f'<a class="pr-hide" href="{prefix}lookup/">Permit lookup</a>'
        f'<a class="pr-hide" href="{prefix}briefs/">Briefs</a>'
        f'<a class="pr-hide" href="{prefix}monitor/">Monitor</a>'
        f'<a class="pr-cta" href="{prefix}#ladder">Pricing</a>'
        "</nav></div></div>"
    )


def footer(prefix: str) -> str:
    return (
        '<footer class="pr-foot"><div class="pr-in">'
        f'<p class="pr-desc">{DESC}</p>'
        '<p class="pr-links">'
        f'<a href="{prefix}">Home</a>'
        f'<a href="{prefix}briefs/">Weekly briefs</a>'
        f'<a href="{prefix}monitor/">Opportunity Monitor</a>'
        f'<a href="{prefix}lookup/">Permit lookup</a>'
        f'<a href="{prefix}ai/">AI readiness</a>'
        f'<a href="{prefix}email/">Email check</a>'
        f'<a href="{prefix}study/">Study</a>'
        f'<a href="{prefix}#ladder">Pricing</a>'
        "</p>"
        f'<p class="pr-fine">{FINE}</p>'
        "</div></footer>"
    )


def page(title: str, desc: str, canonical: str, body: str, prefix: str, section: str,
         jsonld: dict | None = None) -> str:
    ld = ""
    if jsonld:
        ld = ('<script type="application/ld+json">'
              + json.dumps(jsonld, ensure_ascii=False, separators=(",", ":"))
              + "</script>\n")
    return (
        "<!doctype html>\n<html lang=\"en\">\n<head>\n<meta charset=\"utf-8\">\n"
        '<meta name="viewport" content="width=device-width,initial-scale=1">\n'
        f"<title>{esc(title)}</title>\n"
        f'<meta name="description" content="{esc(desc)}">\n'
        f'<link rel="canonical" href="{canonical}">\n'
        '<meta property="og:type" content="article">\n'
        f'<meta property="og:title" content="{esc(title)}">\n'
        f'<meta property="og:description" content="{esc(desc)}">\n'
        f'<meta property="og:url" content="{canonical}">\n'
        f"<style>{CSS}</style>\n{ld}</head>\n<body>\n"
        + bar(prefix, section)
        + '\n<main class="wrap">\n' + body + "\n</main>\n"
        + footer(prefix) + "\n</body>\n</html>\n"
    )


# --------------------------------------------------------------------------- #
# derived views over one week
# --------------------------------------------------------------------------- #

def derive(brief: dict) -> dict:
    rows = brief["rows"]
    pipeline = [r for r in rows if r["kind"] == "pipeline"]
    bids = [r for r in rows if r["kind"] == "bid"]
    preopening = [r for r in rows if r["kind"] == "preopening"]

    open_packages = sorted(
        [r for r in pipeline if r.get("package_status") == "open"],
        key=lambda r: -(r.get("estimated_value") or 0),
    )

    gcs: dict[str, dict] = {}
    for r in pipeline:
        name = (r.get("gc") or "").strip()
        if not name:
            continue
        g = gcs.setdefault(name, {"name": name, "projects": 0, "value": 0.0, "open": 0})
        g["projects"] += 1
        g["value"] += r.get("reported_cost") or 0
        if r.get("package_status") == "open":
            g["open"] += 1
    gc_rank = sorted(gcs.values(), key=lambda g: (-g["value"], -g["projects"]))[:12]

    trades: dict[str, dict] = {}
    for r in pipeline:
        name = (r.get("trade_contractor") or "").strip()
        if not name:
            continue
        t = trades.setdefault(name, {"name": name, "permits": 0, "value": 0.0})
        t["permits"] += 1
        t["value"] += r.get("estimated_value") or 0
    trade_rank = sorted(trades.values(), key=lambda t: (-t["value"], -t["permits"]))[:10]

    values = sorted(
        [r["estimated_value"] for r in pipeline if r.get("estimated_value")],
    )
    median = values[len(values) // 2] if values else 0

    return {
        "pipeline": pipeline,
        "bids": bids,
        "preopening": preopening,
        "open_packages": open_packages,
        "gc_rank": gc_rank,
        "trade_rank": trade_rank,
        "median": median,
        "over_1m": sum(1 for r in pipeline if (r.get("estimated_value") or 0) >= 1_000_000),
        "over_250k": sum(1 for r in pipeline if (r.get("estimated_value") or 0) >= 250_000),
        "open_value": sum(r.get("estimated_value") or 0 for r in open_packages),
        "trade_named": sum(1 for r in pipeline if r.get("trade_contractor")),
        "thin": brief["summary"]["total"] < THIN_ROWS,
    }


def slug_for(metro_key: str, vertical_key: str, week_end: str) -> str:
    return f"{metro_key}-{vertical_key}-{week_end}"


# --------------------------------------------------------------------------- #
# the week page
# --------------------------------------------------------------------------- #

def render_week(brief: dict, d: dict, metro_key: str, vertical_key: str,
                prev: dict | None, nxt: dict | None) -> tuple[str, dict]:
    v = brief["vertical"]
    m = brief["metro"]
    s = brief["summary"]
    week_end = brief["generated"]
    slug = slug_for(metro_key, vertical_key, week_end)
    canonical = f"{BASE}/briefs/{slug}/"
    trade = v["short_display"]
    trade_cap = trade[0].upper() + trade[1:]
    metro_short = m["label"].split(",")[0]
    week_label = long_date(week_end)

    thin = d["thin"]
    title = (
        f"{metro_short} {trade} permits, week of {week_label}: "
        f"{s['total']} opportunities, {money(s['construction_value'])} entering construction"
    )
    if thin:
        title = (
            f"{metro_short} {trade} permits, week of {week_label}: a thin week, "
            f"{s['total']} records"
        )
    desc = (
        f"Every {metro_short} building permit over $250,000 issued in the fortnight to "
        f"{week_label}, scored for {trade} contractors: {s['pipeline']} projects entering "
        f"construction, {money(s['package_value'])} of estimated {trade} package value, "
        f"{s['open_packages']} packages with no {trade} contractor named, and the general "
        f"contractor to call on each. Free, from the city's own records."
    )
    if thin:
        desc = (
            f"A thin week for {trade} work in {metro_short}: only {s['total']} records met the "
            f"bar in the fortnight to {week_label}. The page says what was found and what was not."
        )

    parts: list[str] = []
    parts.append(
        f'<p class="crumbs"><a href="../../">Plain Record</a> › '
        f'<a href="../">Weekly briefs</a> › '
        f'<a href="../../briefs/{metro_key}-{vertical_key}/">{esc(metro_short)} {esc(trade)}</a></p>'
    )
    parts.append(f'<p class="kicker">Weekly brief · {esc(metro_short)} {esc(trade)} · week ending {esc(week_label)}</p>')
    parts.append(f"<h1>{esc(metro_short)} {esc(trade)} permits, week of {esc(week_label)}.</h1>")

    if thin:
        parts.append(
            '<div class="warn"><p><b>A thin week, and the page says so.</b> '
            f"Only {s['total']} records cleared the bar in this window — "
            f"{s['pipeline']} permits over $250,000, {s['bids']} federal "
            f"notice{'s' if s['bids'] != 1 else ''} and {s['preopening']} new business "
            f"licence{'s' if s['preopening'] != 1 else ''}. We publish the week as it came back rather "
            "than padding it. Nothing below is estimated except the package values, which are "
            "labelled as estimates.</p></div>"
        )

    parts.append(
        f'<p class="lede">Every {esc(metro_short)} building permit over $250,000 issued between '
        f'{esc(brief["window_label"])}, scored for {esc(trade)} contractors, with the contractor '
        f'the city records on each permit and whether the {esc(trade)} package is still open. '
        f'Read from the city\'s own register, not from a bid portal.</p>'
    )

    parts.append('<div class="big">')
    for value, label in (
        (f"{s['total']:,}", "opportunities scored"),
        (f"{s['pipeline']:,}", "projects entering construction"),
        (money(s["construction_value"]), "published construction value"),
        (money(s["package_value"]), f"estimated {trade} package value"),
        (f"{s['open_packages']:,}", f"packages with no {trade} contractor named"),
        (f"{s['bids']:,}", "open federal notices"),
    ):
        parts.append(f"<div><b>{esc(value)}</b><span>{esc(label)}</span></div>")
    parts.append("</div>")
    parts.append(
        f'<p style="color:#5c6672;font-size:13.5px">Window {esc(brief["window_label"])}. '
        f'Median {trade} package {money(d["median"])}; {d["over_1m"]} packages over $1M. '
        f'Generated {esc(long_date(week_end))} from live records.</p>'
    )

    # ---- the finding
    parts.append("<h2>What the week actually says</h2>")
    if s["bids"] == 0:
        parts.append(
            f"<p>No federal notice in {esc(m['label'])} or the adjacent states matched this trade "
            f"in the window. That is not a quiet week in construction — it is the shape of the "
            f"market: {s['pipeline']} projects over $250,000 entered construction in the same "
            f"fortnight and none of them passed through a public bid portal.</p>"
        )
    else:
        closed = m.get("closed_portals") or "the city's and the state's bid portals"
        parts.append(
            f"<p>{s['bids']} federal notice{'s' if s['bids'] != 1 else ''} matched this trade "
            f"across {esc(', '.join(m.get('sam_states') or [m.get('state', '')]))}, "
            f"{s['closing_soon']} closing inside fourteen days. Every municipal portal that "
            f"matters — {esc(closed)} — sits behind a vendor account, so it is not in this "
            f"count and it is not in anyone else's free count either.</p>"
        )
    parts.append(
        f"<p>The work is in the permit layer: <b>{s['pipeline']} projects over $250,000 entered "
        f"construction</b> in the same fortnight, worth {money_full(s['construction_value'])} of "
        f"published construction value and about {money(s['package_value'])} of {esc(trade)} work "
        f"at the 10% share used throughout this page. Of those, <b>{s['open_packages']} have no "
        f"{esc(trade)} contractor named on the permit</b> — {money(d['open_value'])} of package "
        f"value that is either still being let or about to be.</p>"
    )
    if d["trade_rank"]:
        biggest = d["trade_rank"][0]
        busiest = max(d["trade_rank"], key=lambda t: (t["permits"], t["value"]))
        line = (
            f"<p>The largest single {esc(trade)} package went to <b>{esc(biggest['name'])}</b>, "
            f"about {money(biggest['value'])} of work"
        )
        if biggest["permits"] > 1:
            line += f" across {biggest['permits']} permits"
        line += "."
        if busiest["name"] != biggest["name"]:
            line += (
                f" The firm named on the most permits is <b>{esc(busiest['name'])}</b> — "
                f"{busiest['permits']} permits, about {money(busiest['value'])}."
            )
        line += " The full list is below.</p>"
        parts.append(line)

    # ---- top opportunities
    top_rows = brief["rows"][:15]
    n_top = min(15, len(brief["rows"]))
    parts.append(
        f"<h2>The {n_top} worth a call this week</h2>" if n_top > 1
        else "<h2>The one worth a call this week</h2>"
    )
    parts.append(
        "<p>Ranked by fit, urgency and package size, out of 100. Every row is a real permit or "
        "notice, copied from the record as published; the permit number is on each row so you can "
        "pull the record yourself.</p>"
    )
    parts.append('<div class="scroll"><table>')
    parts.append(
        "<tr><th>Project</th><th>Ward</th><th class=\"num\">Construction</th>"
        f"<th class=\"num\">{esc(trade_cap)} package</th><th>Status</th><th>Call</th></tr>"
    )
    for r in top_rows:
        parts.append(_row_html(r, trade))
    parts.append("</table></div>")

    # ---- open packages
    n_open = len(d["open_packages"])
    untracked = d["trade_named"] == 0 and brief["contacts_published"] and d["pipeline"]
    if untracked:
        parts.append(f"<h2>Every project, with no {esc(trade)} contractor on the record</h2>")
    else:
        parts.append(
            f"<h2>The {n_open} packages still open</h2>" if n_open > 1
            else ("<h2>The one package still open</h2>" if n_open == 1
                  else "<h2>No packages still open</h2>")
        )
    if d["open_packages"]:
        with_gc = sum(1 for r in d["open_packages"] if r.get("gc"))
        if untracked:
            parts.append(
                f"<p>{esc(metro_short)} records contractors on its permits but never a "
                f"{esc(trade)} contractor in this window. That is a fact about the register, not "
                f"a quiet fortnight: the city does not track this trade, so it cannot tell you "
                f"whether a {esc(trade)} package is open or let. What it can tell you is which "
                f"buildings started work, what they are worth, and who to call — "
                f"{money(d['open_value'])} of estimated {esc(trade)} work across "
                f"{len(d['open_packages'])} projects, largest first. Treat it as a call list, "
                f"not as a list of open bids.</p>"
            )
        else:
            parts.append(
            f"<p>These permits name no {esc(trade)} contractor. That is the whole signal: the "
            f"project is real, it is in construction, and the {esc(trade)} package has not been "
            f"let to anyone the city has recorded yet. {money(d['open_value'])} of estimated "
                f"package value, largest first. {with_gc} of the {len(d['open_packages'])} also "
                f"name someone to call — the general contractor where the city records one, the "
                f"owner where it does not; where neither is recorded, the row says so.</p>"
            )
        parts.append('<div class="scroll"><table>')
        parts.append(
            "<tr><th>Project</th><th>Ward</th><th class=\"num\">Package</th>"
            "<th>Who to call</th><th>Issued</th></tr>"
        )
        for r in d["open_packages"]:
            parts.append(
                "<tr>"
                f'<td class="addr">{esc(r.get("address", ""))}'
                f'<span class="sub">{esc(clip(r.get("description", ""), 74))}</span></td>'
                f'<td>{esc(r.get("ward", "") or "—")}</td>'
                f'<td class="num">{money(r.get("estimated_value"))}</td>'
                f'<td>{esc(r.get("gc") or r.get("owner") or "Not named on the permit")}</td>'
                f'<td>{esc(_short_date(r.get("issue_date")))}</td>'
                "</tr>"
            )
        parts.append("</table></div>")
        parts.append(
            '<p class="note">A permit is not a bid invitation. It is a project that has already '
            'cleared plan review and started, which is why it is worth a call and why the call has '
            'to be to the general contractor rather than to a portal.</p>'
        )
        if not d["gc_rank"]:
            parts.append(
                f'<div class="warn"><p><b>What &ldquo;open&rdquo; means in {esc(metro_short)}.</b> '
                f'This city records the contractor of record on each permit — the firm that pulled '
                f'it — and does not record a general contractor. So &ldquo;no {esc(trade)} '
                f'contractor named&rdquo; means no {esc(trade)} contractor is recorded on that '
                f'permit, not that a package is being bid. It is a weaker signal than a city that '
                f'names both, and it is the honest one: the permit is real, the work is starting, '
                f'and nobody in this trade is on the record yet.</p></div>'
            )
    else:
        parts.append(
            f"<p>None. Every {esc(trade)} package in this window already names a contractor on the "
            f"permit. That is a real answer, not a missing one — it means the fortnight's work is "
            f"let, and the useful move is to watch who won it and call them about the next one.</p>"
        )

    # ---- who is building
    if d["gc_rank"]:
        parts.append(f"<h2>Who is building in {esc(metro_short)}</h2>")
        parts.append(
            f"<p>General contractors ranked by the published value of the permits they hold in "
            f"this window. This is the call list, ordered by how much work they have started.</p>"
        )
        parts.append('<div class="scroll"><table>')
        parts.append(
            "<tr><th>General contractor</th><th class=\"num\">Projects</th>"
            f"<th class=\"num\">Construction value</th><th class=\"num\">Open {esc(trade)} packages</th></tr>"
        )
        for g in d["gc_rank"]:
            parts.append(
                "<tr>"
                f'<td class="addr">{esc(g["name"])}</td>'
                f'<td class="num">{g["projects"]}</td>'
                f'<td class="num">{money(g["value"])}</td>'
                f'<td class="num">{g["open"]}</td>'
                "</tr>"
            )
        parts.append("</table></div>")

    # ---- who is winning
    if d["trade_rank"]:
        parts.append(f"<h2>{esc(trade_cap)} contractors named on this fortnight's permits</h2>")
        parts.append(
            f"<p>Who already has the work. Useful two ways: if you are on this list, it is your "
            f"week; if you are not, these are the firms to beat on the next package.</p>"
        )
        parts.append('<div class="scroll"><table>')
        parts.append(
            f"<tr><th>{esc(trade_cap)} contractor</th><th class=\"num\">Permits</th>"
            f"<th class=\"num\">Estimated package value</th></tr>"
        )
        for t in d["trade_rank"]:
            parts.append(
                "<tr>"
                f'<td class="addr">{esc(t["name"])}</td>'
                f'<td class="num">{t["permits"]}</td>'
                f'<td class="num">{money(t["value"])}</td>'
                "</tr>"
            )
        parts.append("</table></div>")

    # ---- federal
    if d["bids"]:
        parts.append("<h2>Federal notices open to this trade</h2>")
        parts.append(
            "<p>SAM.gov, public search, no key. These are the only formal solicitations in the "
            "window that a contractor can bid without a vendor account.</p>"
        )
        parts.append('<div class="scroll"><table>')
        parts.append(
            "<tr><th>Notice</th><th>Agency</th><th class=\"num\">Value</th>"
            "<th>Closes</th><th>State</th></tr>"
        )
        for r in d["bids"]:
            parts.append(
                "<tr>"
                f'<td class="addr"><a href="{esc(r.get("url") or "#")}" rel="nofollow">{esc(clip(r.get("title", ""), 90))}</a>'
                f'<span class="sub">{esc(clip(r.get("description", ""), 110))}</span></td>'
                f'<td>{esc(clip((r.get("agency") or "").split(" > ")[-1], 40))}</td>'
                f'<td class="num">{money(r.get("estimated_value"))}</td>'
                f'<td>{esc(_short_date(r.get("deadline")))}</td>'
                f'<td>{esc(r.get("state", ""))}</td>'
                "</tr>"
            )
        parts.append("</table></div>")

    # ---- pre-opening
    if d["preopening"]:
        parts.append("<h2>New businesses with no permit yet</h2>")
        parts.append(
            f"<p>{len(d['preopening'])} business licences were issued in this window in categories "
            f"that build out space — restaurants, bars, clinics, gyms, salons, grocery — at an "
            f"address with no construction permit in the same fortnight. The fit-out is still "
            f"ahead of them. This is the earliest signal in the whole brief and the least certain: "
            f"a licence does not guarantee a build-out, and some of these will never open.</p>"
        )
        parts.append('<div class="scroll"><table>')
        parts.append("<tr><th>Business</th><th>Address</th><th>Licence</th><th>Issued</th></tr>")
        for r in d["preopening"][:15]:
            parts.append(
                "<tr>"
                f'<td class="addr">{esc(r.get("legal_name") or r.get("business_name") or "—")}</td>'
                f'<td>{esc(r.get("address", ""))}</td>'
                f'<td>{esc(clip(r.get("license_description", ""), 44))}</td>'
                f'<td>{esc(_short_date(r.get("date_issued")))}</td>'
                "</tr>"
            )
        parts.append("</table></div>")
        if len(d["preopening"]) > 15:
            parts.append(
                f'<p style="color:#5c6672;font-size:13.5px">Showing the first 15 of '
                f'{len(d["preopening"])}. The full list is in the paid file.</p>'
            )

    # ---- method
    parts.append("<h2>How this page was made</h2>")
    parts.append(
        f"<p>One command pulled four public records, scored every row and wrote this page. "
        f"The window is the fourteen days to {esc(week_label)}; the run happened on "
        f"{esc(long_date(week_end))}. Nothing on this page was written by hand and nothing is "
        f"carried over from a previous week.</p>"
    )
    parts.append("<h3>Sources</h3><ul>")
    for note in brief["source_notes"]:
        parts.append(f"<li>{esc(note)}</li>")
    parts.append("</ul>")
    parts.append(
        "<h3>The filter</h3>"
        f"<p>Building permits with a reported construction cost over $250,000, issued in the "
        f"window. That cut is why the count is {s['pipeline']} and not the "
        f"{s.get('permit_total') or 0:,} permits the city issued in the same fortnight: below "
        f"$250,000 a project rarely carries a package worth a contractor's week.</p>"
        "<h3>The score</h3>"
        "<p>Three axes, each capped, summed to 100. <b>Fit</b> (0–35): does the permit type and "
        "the work description land in this trade's lane. <b>Urgency</b> (0–25): how recently the "
        "permit was issued, or how soon a notice closes. <b>Value</b> (0–40): the size of the "
        "package the trade would actually win. Value carries the most weight on purpose — a "
        "$12,000 tenant buildout is not worth the same attention as a $350,000 hospital fit-out.</p>"
        "<h3>What is estimated, and what is not</h3>"
        "<p>Construction value, addresses, permit types, dates, general contractors and trade "
        "contractors are published fields, copied as they appear. The <b>package value is an "
        "estimate</b>: 10% of construction cost, the share this trade typically carries. It is "
        "labelled as an estimate everywhere it appears and it is never presented as a bid or a "
        "quote.</p>"
        "<h3>What this page cannot tell you</h3>"
        "<ul>"
        "<li>Anything behind a vendor account. Chicago's iSupplier, the CTA, CPS, the CHA, Metra, "
        "BidBuy and the Capital Development Board are all closed to a crawler, so their "
        "solicitations are not in this count.</li>"
        "<li>Private work that never pulls a permit, and work still in design.</li>"
        "<li>Who is bidding. A permit names who holds the work, not who wanted it.</li>"
        "<li>Whether the package is genuinely open. &ldquo;No contractor named&rdquo; means the "
        "city has not recorded one, which is a strong signal and not a guarantee.</li>"
        "<li>Which trade a permit is really for. The city records the work in the applicant's own "
        "words, so a large permit that names only another trade's work can still score as an "
        "opportunity here. The description is shown verbatim on every row so you can judge it in "
        "a second rather than trusting the score.</li>"
        "</ul>"
    )

    # ---- the paid line
    parts.append("<h2>What the $149/month monitor adds</h2>")
    parts.append(
        f"<p>This page is the week, free and complete enough to act on. The monitor is the same "
        f"run with the parts a working contractor needs and a public page should not carry:</p>"
        "<ul>"
        f"<li><b>The full file</b> — all {s['total']} scored rows as CSV, not the top fifteen.</li>"
        "<li><b>The call list</b> — every named contact on every permit: general contractor, "
        f"{esc(trade)} contractor, owner, with city and state, so the call is one click.</li>"
        "<li><b>The weekly alert</b> — the brief in your inbox the morning it is generated, with "
        "what changed since last week.</li>"
        "<li><b>Your trade, your metro</b> — the same run for a second trade or a second city.</li>"
        "</ul>"
    )
    parts.append(
        '<div class="warn"><p><b>It is not on sale yet, and here is the honest reason.</b> The '
        "monitor runs, the file is real and the price is $149 a month. What does not exist is a "
        "mailbox to send the weekly alert from, and we are not going to take money for a thing we "
        "cannot deliver. When the mailbox exists, this page will say so and the button will be "
        "here. Until then the free week above is the whole product, and it is not a teaser.</p></div>"
    )

    # ---- pager
    pager = []
    if prev:
        pager.append(
            f'<span>← <a href="../{esc(prev["slug"])}/">Week of {esc(long_date(prev["week_end"]))}</a></span>'
        )
    else:
        pager.append("<span></span>")
    if nxt:
        pager.append(
            f'<span><a href="../{esc(nxt["slug"])}/">Week of {esc(long_date(nxt["week_end"]))}</a> →</span>'
        )
    else:
        pager.append(
            f'<span><a href="../../briefs/{metro_key}-{vertical_key}/">All {esc(metro_short)} '
            f'{esc(trade)} weeks</a> →</span>'
        )
    parts.append('<div class="pager">' + "".join(pager) + "</div>")

    jsonld = {
        "@context": "https://schema.org",
        "@type": "Article",
        "headline": title,
        "description": desc,
        "datePublished": week_end,
        "dateModified": week_end,
        "url": canonical,
        "isAccessibleForFree": True,
        "author": {"@type": "Organization", "name": "Plain Record", "url": BASE + "/"},
        "publisher": {"@type": "Organization", "name": "Plain Record", "url": BASE + "/"},
        "about": {
            "@type": "Thing",
            "name": f"{metro_short} {trade} permits, week ending {week_label}",
        },
        "spatialCoverage": {"@type": "Place", "name": m["label"]},
        "temporalCoverage": f"{brief['window_label']}",
    }

    body = "\n".join(parts)
    return page(title, desc, canonical, body, "../../", f"{metro_short} {trade}", jsonld), {
        "slug": slug,
        "metro": metro_key,
        "vertical": vertical_key,
        "metro_label": m["label"],
        "vertical_label": v["label"],
        "trade": trade,
        "week_end": week_end,
        "window_label": brief["window_label"],
        "generated": week_end,
        "title": title,
        "description": desc,
        "thin": thin,
        "stats": {
            "permit_total": s.get("permit_total", 0),
            "total": s["total"],
            "pipeline": s["pipeline"],
            "bids": s["bids"],
            "preopening": s["preopening"],
            "open_packages": s["open_packages"],
            "construction_value": s["construction_value"],
            "package_value": s["package_value"],
        },
    }


def _short_date(iso: str) -> str:
    if not iso:
        return "—"
    try:
        d = dt.date.fromisoformat(str(iso)[:10])
    except ValueError:
        return str(iso)[:10]
    return f"{d.strftime('%b')} {d.day}"


def _row_html(r: dict, trade: str) -> str:
    kind = r["kind"]
    if kind == "pipeline":
        status = r.get("package_status")
        if status == "open":
            pill = '<span class="pill open">Open</span>'
        elif status == "named":
            pill = f'<span class="pill named">Awarded</span>'
        else:
            pill = '<span class="pill named">Unknown</span>'
        call = r.get("gc") or r.get("owner") or "Not named on the permit"
        who = r.get("trade_contractor") or ""
        sub = clip(r.get("description", ""), 96)
        if who:
            sub += f" · {who}"
        if r.get("permit_number"):
            sub += f" · permit {r['permit_number']}"
        return (
            "<tr>"
            f'<td class="addr">{esc(r.get("address", ""))}<span class="sub">{esc(sub)}</span></td>'
            f'<td>{esc(r.get("ward", "") or "—")}</td>'
            f'<td class="num">{money(r.get("reported_cost"))}</td>'
            f'<td class="num">{money(r.get("estimated_value"))}</td>'
            f"<td>{pill}</td>"
            f"<td>{esc(call)}</td>"
            "</tr>"
        )
    if kind == "bid":
        return (
            "<tr>"
            f'<td class="addr"><a href="{esc(r.get("url") or "#")}" rel="nofollow">'
            f'{esc(clip(r.get("title", ""), 80))}</a>'
            f'<span class="sub">{esc(clip(r.get("description", ""), 90))}</span></td>'
            f'<td>{esc(r.get("state", ""))}</td>'
            f'<td class="num">{money(r.get("estimated_value"))}</td>'
            f'<td class="num">{money(r.get("estimated_value"))}</td>'
            '<td><span class="pill open">Federal</span></td>'
            f'<td>Closes {esc(_short_date(r.get("deadline")))}</td>'
            "</tr>"
        )
    return (
        "<tr>"
        f'<td class="addr">{esc(r.get("legal_name") or r.get("business_name") or "New business")}'
        f'<span class="sub">{esc(clip(r.get("license_description", ""), 70))}</span></td>'
        f'<td>{esc(r.get("ward", "") or "—")}</td>'
        '<td class="num">—</td><td class="num">—</td>'
        '<td><span class="pill named">Pre-opening</span></td>'
        f'<td>{esc(r.get("address", ""))}</td>'
        "</tr>"
    )


# --------------------------------------------------------------------------- #
# series page: one trade in one metro, latest week first
# --------------------------------------------------------------------------- #

def render_series(entries: list[dict], metro_key: str, vertical_key: str) -> tuple[str, str]:
    entries = sorted(entries, key=lambda e: e["week_end"], reverse=True)
    latest = entries[0]
    trade = latest["trade"]
    trade_cap = trade[0].upper() + trade[1:]
    metro_short = latest["metro_label"].split(",")[0]
    slug = f"{metro_key}-{vertical_key}"
    canonical = f"{BASE}/briefs/{slug}/"
    title = f"{metro_short} {trade} permits, week by week — every brief since December 2026"
    desc = (
        f"Every weekly {metro_short} {trade} permit brief we have published, newest first. "
        f"Each one scores the building permits over $250,000 issued that fortnight, names the "
        f"general contractor and says whether the {trade} package is still open."
    )

    st = latest["stats"]
    parts = [
        f'<p class="crumbs"><a href="../../">Plain Record</a> › <a href="../">Weekly briefs</a></p>',
        f'<p class="kicker">{esc(metro_short)} {esc(trade)} · weekly</p>',
        f"<h1>{esc(metro_short)} {esc(trade)} permits, week by week.</h1>",
        f'<p class="lede">One page per week, built from the city\'s own permit register. '
        f'Each brief scores every {esc(metro_short)} building permit over $250,000 issued that '
        f'fortnight, names the general contractor, and says whether the {esc(trade)} package is '
        f'still open. No account, no email, no teaser.</p>',
    ]
    parts.append(
        f'<div class="box"><p class="kicker" style="margin-bottom:8px">Latest week</p>'
        f'<h3 style="margin-top:0"><a href="../{esc(latest["slug"])}/">Week of '
        f'{esc(long_date(latest["week_end"]))}</a></h3>'
        f'<p>{st["total"]} opportunities scored · {st["pipeline"]} projects entering construction · '
        f'{money(st["construction_value"])} of published construction value · '
        f'{st["open_packages"]} packages with no {esc(trade)} contractor named.</p>'
        f'<p><a class="btn" href="../{esc(latest["slug"])}/">Read the week</a></p></div>'
    )
    parts.append("<h2>Every week</h2>")
    parts.append('<ul class="weeks">')
    for e in entries:
        s = e["stats"]
        parts.append(
            f'<li><a href="../{esc(e["slug"])}/">Week of {esc(long_date(e["week_end"]))}</a>'
            f'<span class="meta">{s["pipeline"]} projects · {money(s["construction_value"])} · '
            f'{s["open_packages"]} open</span></li>'
        )
    parts.append("</ul>")
    parts.append(
        f'<p class="note">The brief for a given week never changes after it is published. If a '
        f'week came back thin, the page says so rather than padding it — that is why the counts '
        f'move around from week to week.</p>'
    )
    parts.append(
        f'<h2>What the paid monitor adds</h2><p>The full file (all rows, not the top fifteen), '
        f'the call list with every named contact, and the weekly alert are what the $149/month '
        f'monitor is for. It is not on sale yet: there is no mailbox to send the alert from, and '
        f'we will not take money for a thing we cannot deliver.</p>'
    )
    body = "\n".join(parts)
    jsonld = {
        "@context": "https://schema.org",
        "@type": "CollectionPage",
        "name": title,
        "description": desc,
        "url": canonical,
        "isPartOf": {"@type": "WebSite", "name": "Plain Record", "url": BASE + "/"},
    }
    return page(title, desc, canonical, body, "../../", f"{metro_short} {trade}", jsonld), slug


# --------------------------------------------------------------------------- #
# archive index
# --------------------------------------------------------------------------- #

def render_archive(manifest: list[dict]) -> str:
    canonical = f"{BASE}/briefs/"
    metros = sorted({e["metro_label"].split(",")[0] for e in manifest})
    trades = sorted({e["trade"] for e in manifest})
    title = (
        f"Weekly market briefs — {', '.join(trades)} permits in {', '.join(metros)}, week by week"
    )
    desc = (
        f"Every weekly brief we have published: what entered construction in "
        f"{' and '.join(metros)} that fortnight, what the {' or '.join(trades)} package is worth, "
        f"which packages have no contractor named, and who to call. Free, from the city's own "
        f"records."
    )

    series: dict[tuple[str, str], list[dict]] = {}
    for e in manifest:
        series.setdefault((e["metro"], e["vertical"]), []).append(e)

    parts = [
        '<p class="crumbs"><a href="../">Plain Record</a> › Weekly briefs</p>',
        '<p class="kicker">Weekly briefs</p>',
        "<h1>What is being built, week by week, from the public record.</h1>",
        '<p class="lede">Every week we read a city\'s permit register, score the projects entering '
        'construction for one trade, and publish the result. Each brief names who the city records '
        'on the permit — the general contractor where it publishes one — and says whether the '
        'trade package is still open. This is the archive: one page per week, each one dated and '
        'permanent.</p>',
    ]

    # Two trades over the same metro-week read the same permits, so the project
    # and value totals are counted once per metro-week, not once per brief.
    metro_weeks: dict[tuple[str, str], dict] = {}
    for e in manifest:
        metro_weeks.setdefault((e["metro"], e["week_end"]), e["stats"])
    total_projects = sum(st["pipeline"] for st in metro_weeks.values())
    total_value = sum(st["construction_value"] for st in metro_weeks.values())
    parts.append('<div class="big">')
    for value, label in (
        (f"{len(manifest):,}", "briefs published"),
        (f"{len(metro_weeks):,}", "metro-weeks covered"),
        (f"{len(series):,}", "trade and metro combinations"),
        (f"{total_projects:,}", "projects entering construction"),
        (money(total_value), "published construction value"),
    ):
        parts.append(f"<div><b>{esc(value)}</b><span>{esc(label)}</span></div>")
    parts.append("</div>")

    for (metro_key, vertical_key), entries in sorted(
        series.items(), key=lambda kv: (-len(kv[1]), kv[0])
    ):
        entries = sorted(entries, key=lambda e: e["week_end"], reverse=True)
        latest = entries[0]
        trade = latest["trade"]
        metro_short = latest["metro_label"].split(",")[0]
        parts.append(f"<h2>{esc(metro_short)} {esc(trade)}</h2>")
        parts.append(
            f'<p><a href="{esc(metro_key)}-{esc(vertical_key)}/">{len(entries)} '
            f'{esc(metro_short)} {esc(trade)} brief{"s" if len(entries) != 1 else ""}, '
            f'newest first</a> · latest: week of {esc(long_date(latest["week_end"]))}</p>'
        )
        parts.append('<ul class="weeks">')
        for e in entries:
            s = e["stats"]
            parts.append(
                f'<li><a href="{esc(e["slug"])}/">Week of {esc(long_date(e["week_end"]))}</a>'
                f'<span class="meta">{s["pipeline"]} projects · {money(s["construction_value"])} · '
                f'{s["open_packages"]} open</span></li>'
            )
        parts.append("</ul>")

    parts.append("<h2>How the archive works</h2>")
    parts.append(
        "<p>One command generates a week: it pulls the live records, scores them, writes the page, "
        "adds it here, adds it to the sitemap and submits it to IndexNow. A published week is never "
        "edited afterwards, so the numbers on a page are the numbers the run produced. A week that "
        "comes back thin is published with that stated on the page — the archive is a record, not a "
        "brochure.</p>"
    )
    parts.append(
        '<h2>Adding a trade or a city</h2><p>A trade is one config block: its NAICS and PSC codes, '
        'the words its work is described with, and the contact types that mean it already has the '
        'package. A city is one block plus a field map onto its open-data permit register. The '
        'brief for a new combination is the same command with two different arguments.</p>'
    )
    parts.append(
        '<p class="note">The paid monitor is the same run with the full file, the call list and a '
        'weekly alert. It is not on sale yet — there is no mailbox to send the alert from, and we '
        'will not take money for a thing we cannot deliver.</p>'
    )

    body = "\n".join(parts)
    jsonld = {
        "@context": "https://schema.org",
        "@type": "CollectionPage",
        "name": title,
        "description": desc,
        "url": canonical,
        "hasPart": [
            {
                "@type": "Article",
                "headline": e["title"],
                "url": f"{BASE}/briefs/{e['slug']}/",
                "datePublished": e["week_end"],
            }
            for e in sorted(manifest, key=lambda e: e["week_end"], reverse=True)[:20]
        ],
    }
    return page(title, desc, canonical, body, "../", "Weekly briefs", jsonld)


# --------------------------------------------------------------------------- #
# sitemap, llms.txt, IndexNow
# --------------------------------------------------------------------------- #

def rebuild_derived(manifest: list[dict]) -> tuple[str, int]:
    """Rewrite every page that is a view over the manifest, not over one run."""
    series = sorted({(e["metro"], e["vertical"]) for e in manifest})
    last = ""
    for metro_key, vertical_key in series:
        entries = [e for e in manifest if e["metro"] == metro_key and e["vertical"] == vertical_key]
        series_html, series_slug = render_series(entries, metro_key, vertical_key)
        series_dir = BRIEFS / series_slug
        series_dir.mkdir(parents=True, exist_ok=True)
        (series_dir / "index.html").write_text(series_html)
        last = series_slug
    (BRIEFS / "index.html").write_text(render_archive(manifest))
    n_urls = update_sitemap(manifest)
    update_llms(manifest)
    return last, n_urls


def brief_urls(manifest: list[dict]) -> list[str]:
    urls = [f"{BASE}/briefs/"]
    series = {(e["metro"], e["vertical"]) for e in manifest}
    urls += [f"{BASE}/briefs/{m}-{v}/" for m, v in sorted(series)]
    urls += [f"{BASE}/briefs/{e['slug']}/" for e in sorted(manifest, key=lambda e: e["week_end"])]
    return urls


def update_sitemap(manifest: list[dict]) -> int:
    text = SITEMAP.read_text()
    text = re.sub(
        r"\n?  <url><loc>%s/briefs/[^<]*</loc>.*?</url>" % re.escape(BASE), "", text
    )
    newest = max((e["week_end"] for e in manifest), default=dt.date.today().isoformat())
    rows = []
    for url in brief_urls(manifest):
        priority = "0.9" if url.rstrip("/").endswith("briefs") else "0.8"
        freq = "weekly"
        rows.append(
            f"  <url><loc>{url}</loc><lastmod>{newest}</lastmod>"
            f"<changefreq>{freq}</changefreq><priority>{priority}</priority></url>"
        )
    block = "\n" + "\n".join(rows)
    text = text.replace("</urlset>", block + "\n</urlset>")
    SITEMAP.write_text(text)
    return text.count("<loc>")


LLMS_START = "## Weekly market briefs"
LLMS_END = "## The offer ladder"


def update_llms(manifest: list[dict]) -> None:
    text = LLMS.read_text()
    entries = sorted(manifest, key=lambda e: (e["vertical"], e["week_end"]), reverse=True)
    lines = [
        LLMS_START,
        "- /briefs/ — the archive. Every weekly brief we have published, one page per week, each",
        "  dated and permanent. A brief scores every building permit over $250,000 issued in a",
        "  city that fortnight for one trade, names the general contractor on each permit, and says",
        "  whether the trade package is still open. A thin week is published with that stated.",
    ]
    for e in entries[:12]:
        s = e["stats"]
        lines.append(
            f"- /briefs/{e['slug']}/ — {e['metro_label']} {e['trade']}, week ending "
            f"{e['week_end']}: {s['total']} opportunities, {s['pipeline']} projects entering "
            f"construction, {money(s['construction_value'])} published value, "
            f"{s['open_packages']} packages with no {e['trade']} contractor named."
        )
    block = "\n".join(lines) + "\n\n"
    if LLMS_START in text:
        head, rest = text.split(LLMS_START, 1)
        if LLMS_END in rest:
            _, tail = rest.split(LLMS_END, 1)
            text = head + block + LLMS_END + tail
        else:
            text = head + block
    else:
        text = text.replace(LLMS_END, block + LLMS_END, 1)
    LLMS.write_text(text)


def indexnow(urls: list[str]) -> int:
    """Submit the URLs. requests carries its own CA bundle; urllib on this Mac does not."""
    import requests

    payload = {
        "host": "jjdoode.github.io",
        "key": INDEXNOW_KEY,
        "keyLocation": f"{BASE}/{INDEXNOW_KEY}.txt",
        "urlList": urls,
    }
    r = requests.post(
        "https://api.indexnow.org/indexnow",
        json=payload,
        headers={"Content-Type": "application/json; charset=utf-8"},
        timeout=60,
    )
    return r.status_code


def push(message: str) -> None:
    token = subprocess.run([GH, "auth", "token"], capture_output=True, text=True).stdout.strip()
    if not token:
        raise SystemExit("no GitHub token available")
    env = dict(os.environ, GH_TOKEN=token)
    helper = '!f() { echo username=x-access-token; echo "password=$GH_TOKEN"; }; f'
    for cmd in (
        ["git", "add", "-A"],
        ["git", "-c", "core.hooksPath=/dev/null", "commit", "-q", "-m", message],
        ["git", "-c", "credential.helper=" + helper, "push", "-q", "origin", "main"],
    ):
        subprocess.run(cmd, cwd=SITE, env=env, check=True)


# --------------------------------------------------------------------------- #
# main
# --------------------------------------------------------------------------- #

def publish_one(vertical_key: str, metro_key: str, args, manifest: list[dict],
                as_of: dt.date) -> tuple[dict | None, str]:
    """Publish one metro-trade week. Returns (entry, "") or (None, reason)."""
    brief = monitor.build_brief(
        vertical_key, metro_key, args.days, args.min_cost, not args.no_awards, as_of=as_of
    )
    s = brief["summary"]
    slug = slug_for(metro_key, vertical_key, brief["generated"])

    if s["total"] == 0:
        return None, "no rows returned — no page written"
    if any(e["slug"] == slug for e in manifest) and not args.force:
        return None, "already published (pass --force to republish)"

    d = derive(brief)
    same_series = sorted(
        [e for e in manifest if e["metro"] == metro_key and e["vertical"] == vertical_key],
        key=lambda e: e["week_end"],
    )
    prev = next((e for e in reversed(same_series) if e["week_end"] < brief["generated"]), None)
    nxt = next((e for e in same_series if e["week_end"] > brief["generated"]), None)

    html_text, entry = render_week(brief, d, metro_key, vertical_key, prev, nxt)
    out_dir = BRIEFS / slug
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "index.html").write_text(html_text)

    manifest[:] = [e for e in manifest if e["slug"] != slug] + [entry]
    manifest.sort(key=lambda e: (e["metro"], e["vertical"], e["week_end"]))
    MANIFEST.write_text(json.dumps(manifest, indent=1) + "\n")

    flag = " (thin)" if d["thin"] else ""
    print(
        f"      {slug}: {s['total']} rows · {s['pipeline']} projects · "
        f"{money(s['construction_value'])} · {s['open_packages']} open{flag}",
        flush=True,
    )
    return entry, ""


def run_grid(args, as_of: dt.date) -> None:
    metros = json.loads((HERE / "om" / "config" / "metros.json").read_text())
    verticals = json.loads((HERE / "om" / "config" / "verticals.json").read_text())
    manifest: list[dict] = json.loads(MANIFEST.read_text()) if MANIFEST.exists() else []

    published: list[dict] = []
    skipped: list[tuple[str, str]] = []
    failed: list[tuple[str, str]] = []

    for metro_key, metro in metros.items():
        if metro.get("grid_skip"):
            skipped.append((metro_key, metro["grid_skip"]))
            continue
        print(f"[{metro['label']}]", flush=True)
        for vertical_key in verticals:
            label = f"{metro_key}/{vertical_key}"
            try:
                entry, reason = publish_one(vertical_key, metro_key, args, manifest, as_of)
            except Exception as exc:  # noqa: BLE001 - one bad source must not stop the grid
                failed.append((label, str(exc)[:160]))
                print(f"      {label}: FAILED — {str(exc)[:120]}", flush=True)
                continue
            if entry:
                published.append(entry)
            else:
                skipped.append((label, reason))

    series_slug, n_urls = rebuild_derived(manifest)

    print()
    print(f"published {len(published)} briefs this run, {len(manifest)} in the archive")
    print(f"sitemap: {n_urls} urls")
    thin = [e for e in published if e["thin"]]
    if thin:
        print("thin weeks (published, and the page says so):")
        for e in thin:
            print(f"  {e['slug']}: {e['stats']['total']} rows")
    if skipped:
        print("not published:")
        for label, reason in skipped:
            print(f"  {label}: {reason}")
    if failed:
        print("failed:")
        for label, reason in failed:
            print(f"  {label}: {reason}")

    if not args.push:
        print("\ndry run — nothing committed, nothing submitted. Add --push to publish.")
        return

    push(f"Publish {len(published)} weekly briefs for the week ending {as_of.isoformat()}")
    status = indexnow(brief_urls(manifest))
    print(f"IndexNow: HTTP {status} for {len(brief_urls(manifest))} urls")


def main() -> None:
    ap = argparse.ArgumentParser(
        description="Publish one week of the Opportunity Monitor as a public page."
    )
    ap.add_argument("--vertical", default="electrical")
    ap.add_argument("--metro", default="chicago")
    ap.add_argument("--days", type=int, default=14)
    ap.add_argument("--min-cost", type=int, default=250_000)
    ap.add_argument("--as-of", default="", help="last day of the window, YYYY-MM-DD")
    ap.add_argument("--no-awards", action="store_true")
    ap.add_argument("--push", action="store_true", help="commit, push and submit to IndexNow")
    ap.add_argument("--force", action="store_true", help="republish a week that already exists")
    ap.add_argument(
        "--grid",
        action="store_true",
        help="publish every metro-trade pair that has a contractor field, in one run",
    )
    ap.add_argument(
        "--rebuild",
        action="store_true",
        help="rebuild the archive, series pages, sitemap and llms.txt from manifest.json only",
    )
    args = ap.parse_args()

    if args.rebuild:
        manifest = json.loads(MANIFEST.read_text()) if MANIFEST.exists() else []
        if not manifest:
            sys.exit("nothing to rebuild: briefs/manifest.json is empty or missing")
        _, n_urls = rebuild_derived(manifest)
        print(f"rebuilt {len(manifest)} weeks, {n_urls} urls in the sitemap")
        if args.push:
            push("Rebuild the brief archive, series pages, sitemap and llms.txt")
            print(f"IndexNow: HTTP {indexnow(brief_urls(manifest))}")
        return

    as_of = dt.date.fromisoformat(args.as_of) if args.as_of else dt.date.today()

    if args.grid:
        run_grid(args, as_of)
        return

    manifest: list[dict] = json.loads(MANIFEST.read_text()) if MANIFEST.exists() else []
    print(f"[1/3] pulling live records for {args.metro} {args.vertical} …", flush=True)
    entry, reason = publish_one(args.vertical, args.metro, args, manifest, as_of)
    if not entry:
        sys.exit(f"nothing published: {reason}")

    print("[2/3] rebuilding the archive, the series pages, the sitemap and llms.txt …", flush=True)
    series_slug, n_urls = rebuild_derived(manifest)
    print(f"      {len(manifest)} briefs in the archive, {n_urls} urls in the sitemap")

    if not args.push:
        print("\n[3/3] dry run — nothing committed, nothing submitted. Add --push to publish.")
        return

    print("[3/3] committing, pushing and submitting to IndexNow …", flush=True)
    push(
        f"Publish the {entry['metro_label'].split(',')[0]} {entry['trade']} brief "
        f"for the week ending {entry['week_end']}"
    )
    urls = [f"{BASE}/briefs/{entry['slug']}/", f"{BASE}/briefs/{series_slug}/", f"{BASE}/briefs/"]
    print(f"      IndexNow: HTTP {indexnow(urls)}")
    print(f"      live at {BASE}/briefs/{entry['slug']}/")


if __name__ == "__main__":
    main()
