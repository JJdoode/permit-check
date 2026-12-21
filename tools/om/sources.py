"""Live source fetchers for Opportunity Monitor.

Every fetcher here hits a public endpoint that needs no account and no API key.
Each returns plain dicts plus the exact URL a reader can open to check the row.
"""

from __future__ import annotations

import datetime as dt
import json
import re
import time
from typing import Any

import requests

UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0 Safari/537.36"
)
TIMEOUT = 60


def _get(url: str, params: dict | None = None, tries: int = 3) -> requests.Response:
    last: Exception | None = None
    for attempt in range(tries):
        try:
            r = requests.get(url, params=params, headers={"User-Agent": UA}, timeout=TIMEOUT)
            if r.status_code == 200:
                return r
            last = RuntimeError(f"HTTP {r.status_code} for {r.url}")
        except Exception as exc:  # noqa: BLE001 - network flake, retried
            last = exc
        time.sleep(1.5 * (attempt + 1))
    raise RuntimeError(f"source unavailable: {last}")


def _post(url: str, payload: dict, tries: int = 3) -> requests.Response:
    last: Exception | None = None
    for attempt in range(tries):
        try:
            r = requests.post(
                url,
                json=payload,
                headers={"User-Agent": UA, "Content-Type": "application/json"},
                timeout=TIMEOUT,
            )
            if r.status_code == 200:
                return r
            last = RuntimeError(f"HTTP {r.status_code} for {url}")
        except Exception as exc:  # noqa: BLE001
            last = exc
        time.sleep(1.5 * (attempt + 1))
    raise RuntimeError(f"source unavailable: {last}")


# --------------------------------------------------------------------------- #
# Chicago building permits (Socrata open data, no key)
# --------------------------------------------------------------------------- #

CONTACT_SLOTS = range(1, 16)


def _link(value: Any) -> str:
    """Socrata link columns come back as either a string or {url, description}."""
    if isinstance(value, dict):
        return (value.get("url") or "").strip()
    if isinstance(value, str):
        return value.strip()
    return ""


def socrata_permits(metro: dict, days: int, min_cost: int, end: dt.date | None = None) -> list[dict]:
    """Pull permits from any Socrata permit dataset, driven by a field map.

    Chicago publishes the general contractor and the electrical contractor on the
    permit; most cities publish neither, so the contact list comes back empty and
    the brief says so rather than inventing a name.
    """
    pm = metro.get("permit_map")
    if not pm:
        return []

    domain = metro.get("socrata_domain")
    dataset = pm["dataset"]
    end = end or dt.date.today()
    since = (end - dt.timedelta(days=days)).isoformat()
    url = f"https://{domain}/resource/{dataset}.json"

    where = f"{pm['date_field']} > '{since}T00:00:00' AND {pm['date_field']} <= '{end.isoformat()}T23:59:59'"
    if pm.get("cost_field"):
        where += f" AND {pm['cost_field']} > {min_cost}"

    cap = pm.get("max_records", 600)
    rows: list[dict] = []
    offset = 0
    while len(rows) < cap:
        r = _get(url, {"$where": where, "$limit": 1000, "$offset": offset,
                       "$order": f"{pm['date_field']} DESC"})
        batch = r.json()
        if not batch:
            break
        rows.extend(batch)
        offset += 1000
        if len(batch) < 1000:
            break
    rows = rows[:cap]

    out = []
    for row in rows:
        contacts = []
        if pm.get("contacts"):
            for i in CONTACT_SLOTS:
                ctype = (row.get(f"contact_{i}_type") or "").strip()
                cname = (row.get(f"contact_{i}_name") or "").strip()
                if ctype and cname:
                    contacts.append(
                        {
                            "type": ctype,
                            "name": cname,
                            "city": (row.get(f"contact_{i}_city") or "").strip(),
                            "state": (row.get(f"contact_{i}_state") or "").strip(),
                        }
                    )

        if pm.get("address_parts"):
            address = " ".join(
                (row.get(f) or "").strip() for f in pm["address_parts"] if (row.get(f) or "").strip()
            )
        else:
            address = (row.get(pm.get("address_field", "")) or "").strip()

        if not address:
            continue

        cost = 0.0
        if pm.get("cost_field"):
            try:
                cost = float(row.get(pm["cost_field"]) or 0)
            except (TypeError, ValueError):
                cost = 0.0

        record_id = row.get(pm.get("id_field", ""), "")
        out.append(
            {
                "permit_number": record_id,
                "permit_type": (row.get(pm.get("type_field", "")) or "").strip(),
                "work_type": (row.get(pm.get("work_type_field", "")) or "").strip(),
                "review_type": "",
                "status": (row.get(pm.get("status_field", "")) or "").strip(),
                "issue_date": (row.get(pm["date_field"]) or "")[:10],
                "application_date": (row.get(pm.get("applied_field", "")) or "")[:10],
                "address": address,
                "ward": row.get(pm.get("district_field", "")),
                "community_area": "",
                "description": (row.get(pm.get("desc_field", "")) or "").strip(),
                "reported_cost": cost,
                "contacts": contacts,
                "contacts_published": bool(pm.get("contacts")),
                "latitude": row.get("latitude"),
                "longitude": row.get("longitude"),
                "source_url": f"https://{domain}/resource/{dataset}.json?{pm.get('id_field','')}={record_id}",
                "source_human_url": _link(row.get(pm.get("link_field", "")))
                or f"https://{domain}/d/{dataset}",
            }
        )
    return out


def socrata_permit_count(metro: dict, days: int, end: dt.date | None = None) -> int:
    """How many permits the city issued in the window, before any cost filter.

    Used only to say honestly how much of the register the brief is a slice of.
    """
    pm = metro.get("permit_map")
    domain = metro.get("socrata_domain")
    if not pm or not domain:
        return 0
    end = end or dt.date.today()
    since = (end - dt.timedelta(days=days)).isoformat()
    where = (
        f"{pm['date_field']} > '{since}T00:00:00' "
        f"AND {pm['date_field']} <= '{end.isoformat()}T23:59:59'"
    )
    r = _get(
        f"https://{domain}/resource/{pm['dataset']}.json",
        {"$select": "count(*)", "$where": where},
    )
    try:
        return int(r.json()[0]["count"])
    except (ValueError, KeyError, IndexError):
        return 0


# --------------------------------------------------------------------------- #
# Phoenix issued permits (PDD Online portal, no account, no key)
# --------------------------------------------------------------------------- #

PHX_TRADES = (
    ("ELECTRICAL", "ELECTRICAL"),
    ("PLUMBING", "PLUMBING"),
    ("MECHANICAL", "MECHANICAL"),
    ("HVAC", "MECHANICAL"),
    ("REFRIGERATION", "MECHANICAL"),
    ("ROOF", "ROOFING"),
    ("SIGN", "SIGN"),
    ("FIRE", "FIRE PROTECTION"),
    ("SPRINKLER", "FIRE PROTECTION"),
    ("POOL", "POOL"),
    ("SOLAR", "SOLAR"),
    ("DEMOLITION", "DEMOLITION"),
    ("GRADING", "SITEWORK"),
)


PHX_ADMIN_TYPES = ("TEMPORARY CERTIFICATE", "PHASED REVIEW", "PLAN REVIEW", "REVISION")


def _phx_trade(permit_type: str) -> str:
    t = (permit_type or "").upper()
    for needle, trade in PHX_TRADES:
        if needle in t:
            return trade
    return "CONTRACTOR"


def _phx_money(value: str) -> float:
    try:
        return float((value or "").replace("$", "").replace(",", "").strip() or 0)
    except ValueError:
        return 0.0


def _phx_date(value: str) -> str:
    raw = (value or "").strip()
    if not raw:
        return ""
    for fmt in ("%m/%d/%Y %I:%M:%S %p", "%m/%d/%Y"):
        try:
            return dt.datetime.strptime(raw, fmt).date().isoformat()
        except ValueError:
            continue
    return raw[:10]


def phoenix_permits(metro: dict, days: int, min_cost: int, end: dt.date | None = None) -> list[dict]:
    """Phoenix publishes the contractor of record and their phone on each permit,
    but not the general contractor. The permit type carries the trade."""
    import csv as _csv
    import io

    portal = metro.get("portal") or "https://pddonline.phoenix.gov"
    end = end or dt.date.today()
    start = end - dt.timedelta(days=days)

    page = _get(f"{portal}/Search/IssuedPermit").text
    i = page.find('id="ddlPermitType"')
    j = page.find("</select>", i)
    types = {}
    if i != -1 and j != -1:
        for value, label in re.findall(r'<option[^>]*value="([^"]*)"[^>]*>(.*?)</option>', page[i:j], re.S):
            if value:
                types[value] = re.sub(r"\s+", " ", label).strip()

    query = {
        "PermitType": "",
        "StructureClass": "",
        "StartDate": start.strftime("%m/%d/%Y"),
        "EndDate": end.strftime("%m/%d/%Y"),
        "SortBy": "PER_ISSUE_DATE",
    }
    raw = _get(f"{portal}/Search/IssuedPermit/ExportToCSV", query).text
    rows = list(_csv.reader(io.StringIO(raw.lstrip("\ufeff"))))[2:]

    out = []
    for row in rows:
        if len(row) < 20:
            continue
        rec = {
            "Type": row[0], "Number": row[1], "Issue Date": row[2], "Status": row[3],
            "Address": row[10], "Valuation": row[17], "Owner": row[18],
            "Contractor": row[20], "Cont Phone": row[21],
        }
        cost = _phx_money(rec["Valuation"])
        if min_cost and cost < min_cost:
            continue
        address = (rec["Address"] or "").strip()
        if not address:
            continue
        permit_type = types.get(rec["Type"], rec["Type"])
        # A temporary certificate of occupancy and a phased review are administrative
        # steps on a project that already has a permit, not a second scope of work.
        if any(skip in permit_type.upper() for skip in PHX_ADMIN_TYPES):
            continue
        trade = _phx_trade(permit_type)
        contacts = []
        if (rec["Contractor"] or "").strip():
            contacts.append({
                "type": trade,
                "name": rec["Contractor"].strip(),
                "city": "",
                "state": "AZ",
                "phone": (rec["Cont Phone"] or "").strip(),
            })
        if (rec["Owner"] or "").strip():
            contacts.append({
                "type": "OWNER",
                "name": rec["Owner"].strip(),
                "city": "",
                "state": "AZ",
                "phone": "",
            })
        out.append({
            "permit_number": (rec["Number"] or "").strip(),
            "permit_type": permit_type,
            "work_type": "",
            "review_type": "",
            "status": (rec["Status"] or "").strip(),
            "issue_date": _phx_date(rec["Issue Date"]),
            "application_date": "",
            "address": address,
            "ward": "",
            "community_area": "",
            "description": f"{permit_type}. {rec['Type']}".strip(". "),
            "reported_cost": cost,
            "contacts": contacts,
            "contacts_published": True,
            "latitude": None,
            "longitude": None,
            "source_url": f"{portal}/Search/IssuedPermit",
            "source_human_url": f"{portal}/Search/IssuedPermit",
        })

    seen = set()
    unique = []
    for rec in out:
        key = (rec["address"], rec["reported_cost"], rec["permit_type"])
        if key in seen:
            continue
        seen.add(key)
        unique.append(rec)
    return unique


def phoenix_permit_count(metro: dict, days: int, end: dt.date | None = None) -> int:
    return len(phoenix_permits(metro, days, 0, end=end))


# --------------------------------------------------------------------------- #
# Chicago business licences (pre-opening signal, Socrata open data)
# --------------------------------------------------------------------------- #

LICENSE_SIGNAL_TERMS = (
    "restaurant", "food", "tavern", "liquor", "grocery", "retail", "convenience",
    "coffee", "bakery", "bar", "brewery", "hotel", "gym", "fitness", "salon",
    "medical", "dental", "clinic", "day care", "child care", "laundry", "store",
)


def chicago_licenses(metro: dict, days: int, end: dt.date | None = None) -> list[dict]:
    domain = metro.get("socrata_domain")
    dataset = metro.get("licenses_dataset")
    if not domain or not dataset:
        return []

    end = end or dt.date.today()
    since = (end - dt.timedelta(days=days)).isoformat()
    url = f"https://{domain}/resource/{dataset}.json"
    where = (
        f"date_issued > '{since}T00:00:00' AND date_issued <= '{end.isoformat()}T23:59:59'"
        " AND application_type = 'ISSUE'"
    )

    rows: list[dict] = []
    offset = 0
    while True:
        r = _get(url, {"$where": where, "$limit": 1000, "$offset": offset})
        batch = r.json()
        if not batch:
            break
        rows.extend(batch)
        offset += 1000
        if len(batch) < 1000:
            break

    out = []
    for row in rows:
        desc = (row.get("license_description") or "").strip()
        if not any(term in desc.lower() for term in LICENSE_SIGNAL_TERMS):
            continue
        out.append(
            {
                "license_number": row.get("license_number"),
                "legal_name": (row.get("legal_name") or "").strip(),
                "dba": (row.get("doing_business_as_name") or "").strip(),
                "address": (row.get("address") or "").strip(),
                "license_description": desc,
                "date_issued": (row.get("date_issued") or "")[:10],
                "ward": row.get("ward"),
                "community_area_name": (row.get("community_area_name") or "").strip(),
                "source_url": (
                    "https://data.cityofchicago.org/resource/"
                    f"{dataset}.json?license_number={row.get('license_number')}"
                ),
                "source_human_url": "https://data.cityofchicago.org/d/r5kz-chrr",
            }
        )
    return out


# --------------------------------------------------------------------------- #
# SAM.gov federal contract opportunities (public search endpoint, no key)
# --------------------------------------------------------------------------- #

SAM_SEARCH = "https://sam.gov/api/prod/sgs/v1/search/"

# Notice types that carry a live opportunity. Award notices and special notices
# are history, not something a contractor can bid.
OPPORTUNITY_TYPES = {
    "solicitation",
    "combined synopsis/solicitation",
    "presolicitation",
    "sources sought",
    "request for proposal",
    "request for quotation",
    "request for information",
}


def sam_opportunities(
    vertical: dict, metro: dict, max_pages: int = 6, today: dt.date | None = None
) -> list[dict]:
    states = metro.get("sam_states") or [metro.get("sam_state") or ""]
    states = {s.strip().upper() for s in states if s}
    seen: dict[str, dict] = {}

    def pull(params: dict) -> None:
        for page in range(max_pages):
            query = dict(params)
            query.update(
                {
                    "index": "opp",
                    "page": page,
                    "size": 100,
                    "sort": "-modifiedDate",
                    "is_active": "true",
                }
            )
            r = _get(SAM_SEARCH, query)
            results = r.json().get("_embedded", {}).get("results", [])
            for item in results:
                seen[item["_id"]] = item
            if len(results) < 100:
                break

    for naics in vertical.get("naics", []):
        pull({"naics": naics})
    for psc in vertical.get("psc", []):
        pull({"psc": psc})

    today = today or dt.date.today()
    out = []
    for item in seen.values():
        pop = (item.get("placeOfPerformance") or [{}])[0]
        if (pop.get("state") or "").strip().upper() not in states:
            continue

        notice_type = ((item.get("type") or {}).get("value") or "").strip()
        if notice_type.lower() not in OPPORTUNITY_TYPES:
            continue

        response_raw = item.get("responseDate") or item.get("responseDateActual") or ""
        deadline = None
        if response_raw:
            try:
                deadline = dt.date.fromisoformat(response_raw[:10])
            except ValueError:
                deadline = None
        if deadline and deadline < today:
            continue

        publish_raw = item.get("publishDate") or item.get("originalPublishDate") or ""
        posted = None
        if publish_raw:
            try:
                posted = dt.date.fromisoformat(publish_raw[:10])
            except ValueError:
                posted = None
        if posted and (today - posted).days > 120:
            continue

        desc = ""
        if item.get("descriptions"):
            desc = item["descriptions"][0].get("content") or ""
        desc = _strip_html(desc)

        org = item.get("organizationHierarchy") or []
        agency = " > ".join(o.get("name", "") for o in org if o.get("name"))

        out.append(
            {
                "notice_id": item["_id"],
                "title": (item.get("title") or "").strip(),
                "solicitation_number": item.get("cleanSolicitationNumber") or item.get("solicitationNumber"),
                "type": ((item.get("type") or {}).get("value") or ""),
                "set_aside": ((item.get("solicitation") or {}).get("setAside") or {}).get("value", ""),
                "posted": posted.isoformat() if posted else "",
                "deadline": deadline.isoformat() if deadline else "",
                "agency": agency,
                "zip": pop.get("zip"),
                "state": (pop.get("state") or "").strip(),
                "naics": [n.get("code") for n in (item.get("naics") or []) if n.get("code")],
                "psc": [p.get("code") for p in (item.get("psc") or []) if p.get("code")],
                "description": desc[:1200],
                "source_url": f"https://sam.gov/opp/{item['_id']}/view",
                "source_human_url": f"https://sam.gov/opp/{item['_id']}/view",
            }
        )
    return out


def _strip_html(text: str) -> str:
    import html
    import re

    text = re.sub(r"<[^>]+>", " ", text)
    text = html.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


# --------------------------------------------------------------------------- #
# USAspending federal award history (documented API, no key)
# --------------------------------------------------------------------------- #

USASPENDING = "https://api.usaspending.gov/api/v2/search/spending_by_award/"


def usaspending_awards(
    vertical: dict, metro: dict, months: int = 12, limit: int = 10, end: dt.date | None = None
) -> list[dict]:
    place = metro.get("usaspending_place")
    if not place:
        return []
    end = end or dt.date.today()
    start = end - dt.timedelta(days=months * 31)
    payload = {
        "filters": {
            "award_type_codes": ["A", "B", "C", "D"],
            "naics_codes": vertical.get("naics", []),
            "place_of_performance_locations": [place],
            "time_period": [{"start_date": start.isoformat(), "end_date": end.isoformat()}],
        },
        "fields": [
            "Award ID",
            "Recipient Name",
            "Award Amount",
            "Description",
            "Start Date",
            "End Date",
            "Awarding Agency",
            "generated_internal_id",
        ],
        "limit": limit,
        "page": 1,
        "sort": "Award Amount",
        "order": "desc",
    }
    r = _post(USASPENDING, payload)
    results = r.json().get("results", [])
    out = []
    for row in results:
        out.append(
            {
                "award_id": row.get("Award ID"),
                "recipient": (row.get("Recipient Name") or "").strip(),
                "amount": float(row.get("Award Amount") or 0),
                "description": (row.get("Description") or "").strip()[:200],
                "start": row.get("Start Date"),
                "end": row.get("End Date"),
                "agency": row.get("Awarding Agency"),
                "source_url": (
                    "https://www.usaspending.gov/award/"
                    + (row.get("generated_internal_id") or "").replace("CONT_AWD_", "")
                ),
                "source_human_url": (
                    "https://www.usaspending.gov/award/"
                    + (row.get("generated_internal_id") or "").replace("CONT_AWD_", "")
                ),
            }
        )
    return out
