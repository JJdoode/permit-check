import json, sys, urllib.request, urllib.error, ssl, re, time

UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"

def get(url, timeout=25, headers=None):
    h = {"User-Agent": UA, "Accept": "*/*"}
    if headers: h.update(headers)
    req = urllib.request.Request(url, headers=h)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            body = r.read()
            return r.status, body, dict(r.headers)
    except urllib.error.HTTPError as e:
        return e.code, e.read()[:2000], dict(e.headers or {})
    except Exception as e:
        return 0, str(e).encode(), {}

TARGETS = [
    ("chicago_dps_bids", "https://www.chicago.gov/city/en/depts/dps/provdrs/bid.html"),
    ("chicago_dps_contracts", "https://www.chicago.gov/city/en/depts/dps/provdrs/contracts.html"),
    ("chicago_pbc", "https://www.pbcchicago.com/content/opportunities/index.asp"),
    ("chicago_park_bids", "https://www.chicagoparkdistrict.com/bids"),
    ("cha_bids", "https://www.thecha.org/business-opportunities"),
    ("cook_county_bids", "https://www.cookcountyil.gov/agency/procurement"),
    ("illinois_cpo", "https://www.illinois.gov/cpo/suppliers/bulletin.html"),
    ("illinois_bulletin2", "https://www.illinois.gov/cpo/bulletin"),
    ("illinois_higher_ed", "https://www.procure.stateuniv.state.il.us/"),
    ("illinois_cdb", "https://cdb.illinois.gov/"),
    ("illinois_tollway", "https://www.illinoistollway.com/doing-business/contracting"),
    ("idot_procurement", "https://idot.illinois.gov/doing-business/procurements/index.html"),
    ("cta_bids", "https://www.transitchicago.com/business/"),
    ("cps_procurement", "https://www.cps.edu/procurement/"),
    ("bidnet_il", "https://www.bidnetdirect.com/illinois"),
    ("bonfire_cook", "https://cookcounty.bonfirehub.com/opportunities"),
    ("bonfire_cha", "https://thecha.bonfirehub.com/opportunities"),
    ("bonfire_cps", "https://cps.bonfirehub.com/opportunities"),
    ("bonfire_metra", "https://metra.bonfirehub.com/opportunities"),
    ("bonfire_illinois", "https://illinois.bonfirehub.com/opportunities"),
    ("chicago_legistar", "https://chicago.legistar.com/Calendar.aspx"),
    ("chicago_plan_commission", "https://www.chicago.gov/city/en/depts/dcd/supp_info/plan-commission.html"),
    ("chicago_zba", "https://www.chicago.gov/city/en/depts/dcd/supp_info/zoning_board_of_appeals.html"),
    ("chicago_permits_api", "https://data.cityofchicago.org/resource/ydr8-5enu.json?$limit=1"),
    ("chicago_licenses_api", "https://data.cityofchicago.org/resource/r5kz-chrr.json?$limit=1"),
]

out = []
for name, url in TARGETS:
    st, body, hdrs = get(url)
    txt = body.decode("utf-8", "ignore")
    out.append({
        "name": name, "url": url, "status": st, "bytes": len(body),
        "ctype": hdrs.get("Content-Type", ""),
        "title": (re.search(r"<title[^>]*>(.*?)</title>", txt, re.S | re.I).group(1).strip()[:90] if re.search(r"<title[^>]*>(.*?)</title>", txt, re.S | re.I) else ""),
        "final": hdrs.get("X-Final-Url", ""),
    })
    print(f"{st:>4} {len(body):>8}  {name:28} {out[-1]['title'][:60]}", flush=True)

json.dump(out, open("probe_results.json", "w"), indent=1)
