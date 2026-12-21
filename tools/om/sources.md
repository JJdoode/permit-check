# Source registry

Every source below was tested by hand on **2026-12-20** from this machine. The
"verified" column means a live request returned real rows that day, not that a
page exists.

Rule applied throughout: if a source needs an account we cannot create, or its
terms forbid the use, it is dropped and named here so nobody re-litigates it.

---

## In use

### 1. Chicago building permits — the backbone

| | |
|---|---|
| What it gives | Every permit the City of Chicago issues: permit type, issue date, address, ward, work description, published construction cost, and up to 15 named contacts per permit — owner, architect, general contractor, **and the electrical contractor** |
| Endpoint | `https://data.cityofchicago.org/resource/ydr8-5enu.json` |
| Access | Plain GET, no key, no account, no rate limit hit at 1,000 rows per call |
| Licence | City of Chicago Data Portal Terms of Use; published as open data, attribution "City of Chicago" |
| Verified | 118 permits over $250k issued in the 14 days to 2026-12-20, $324,964,479 of published construction value |
| Why it matters | This is the only source in the set that names **who is building and who already holds the electrical package**. It is the whole moat. |

The contact slots are the product. `contact_2_type` and `contact_3_type` carry
values like `CONTRACTOR-ELECTRICAL`, `CONTRACTOR-GENERAL CONTRACTOR`,
`ARCHITECT`, `OWNER`. That lets the brief say, per permit, either "the electrical
package is still open" or "Shamrock Electric already has it — call Encore
Construction for the next one". No bid portal publishes that.

### 2. Chicago business licences — the pre-opening signal

| | |
|---|---|
| What it gives | New business licences by issue date, legal name, address, ward, licence description |
| Endpoint | `https://data.cityofchicago.org/resource/r5kz-chrr.json` |
| Access | Plain GET, no key |
| Licence | Same City of Chicago Data Portal Terms of Use |
| Verified | 78 new licences in food/retail/service categories in the 14 days to 2026-12-20 |
| How it is used | Cross-checked against the permit feed: a new licence at an address with **no** construction permit in the window is a fit-out still ahead. Those with a permit are dropped as already covered. |

### 3. SAM.gov contract opportunities — the federal bid layer

| | |
|---|---|
| What it gives | Open federal solicitations: title, notice type, solicitation number, agency, place of performance, response deadline, set-aside, full description |
| Endpoint | `https://sam.gov/api/prod/sgs/v1/search/?index=opp` |
| Access | Plain GET, no key. This is the JSON endpoint the sam.gov search page itself calls. It is not a documented developer API — the documented one (`api.sam.gov/opportunities/v2/search`) returns 404 without a registered key, and a key needs an account. |
| Licence | US federal procurement data, public domain |
| Verified | 855 unique notices across NAICS 238210/238290/561621 and PSC Z2JZ/Y1JZ/N059/J059; 10 with an Illinois place of performance; 3 open and bid-able on 2026-12-20 |
| Fragility | Undocumented endpoint. It can change without notice. The generator fails loudly rather than silently returning nothing, and this is the first thing to re-check if a run comes back empty. |

### 4. USAspending awards — who is winning

| | |
|---|---|
| What it gives | Federal awards by NAICS and place of performance: recipient, amount, description, agency, period |
| Endpoint | `https://api.usaspending.gov/api/v2/search/spending_by_award/` (POST) |
| Access | Documented public API, no key |
| Licence | Public domain |
| Verified | 10 awards to Chicago-area recipients in this trade over the last 12 months |
| How it is used | A sidebar, not a ranked row. It answers "who already holds the agency relationships here". |

---

## Dropped, and why

| Source | What it would have added | Why it is out |
|---|---|---|
| **BidBuy** (Illinois state eProcurement, Jaggaer/Periscope) | State agency solicitations | The bid list sits behind a supplier login. The public search page loads but returns no rows without a session. Account required. |
| **Bonfire portals** — CTA, Chicago Public Schools, Chicago Housing Authority, Metra, City Colleges | The largest local agency bid lists | `/api/opportunities` returns `401 {"error":{"message":"You did not provide an API key..."}}`. The list is not in the HTML. API keys are issued to registered vendors. Account required. |
| **BidNet Direct Illinois** | 778 open Illinois solicitations in one public list | `robots.txt` returns 403 and the product is a paid vendor subscription. Scraping a competitor's paid feed to resell it is a terms problem, not a technical one. Out on principle. |
| **Illinois CDB Construction Bulletin** | State construction bids — the most on-trade state source | The bid list is inside CDB's e-Builder system. Account required. |
| **Chicago iSupplier eProcurement** | City of Chicago solicitations | The city's own page says viewing requires registration: "Suppliers/Vendors who would like to respond to a solicitation / bid opportunity must be registered with the City of Chicago." Account required. |
| **Chicago weekly bid opportunity PDF** | The city's own consolidated bid list | Akamai returns 403 to any programmatic request, with or without a referer. Also stale: the newest file on the site is dated 11/23/26, four weeks before this run. |
| **Illinois Higher Ed Procurement Bulletin** | University solicitations | The public search form accepts a POST and returns a results page, but every term — "electrical", "construction", "HVAC" — comes back "No results found". Non-functional for our purposes. |
| **Chicago Legistar** (council and committee records) | Planning and zoning agendas | `webapi.legistar.com` returns 403. |
| **Metra** (direct) | Commuter rail bids | 403. |
| **Chicago Plan Commission / ZBA agendas** | Zoning approvals ahead of permits | Pages load, but agendas are PDFs behind the same Akamai block as the bid PDF. Not wired in this version. |

### What the drops mean for the product

The honest finding: **for electrical work in Chicago, the formal bid portals are
nearly empty.** Three open federal notices, one closing inside 14 days, and every
municipal portal that matters is behind a vendor account. Meanwhile 118 permits
over $250k entered construction in the same fortnight, carrying $325M of published
value and $32.5M of estimated electrical package value.

That is not a gap in the product. It is the product's argument: the work is in
the permit and planning layer, and the portals are where you go to confirm you
lost.

---

## Metros wired

| Metro | Permit feed | Contacts published | Value published |
|---|---|---|---|
| Chicago, IL | Socrata `ydr8-5enu` | **Yes** — GC and electrical contractor | Yes |
| Austin, TX | Socrata `3syk-w9eu` | No | No |
| Seattle, WA | Socrata `76t5-zqzr` | No | Yes (`estprojectcost`) |
| Milwaukee, WI | none wired | — | — |
| Indianapolis, IN | none wired | — | — |

Chicago is the only one of the five that names the contractor, which is why it is
the proof market. In Austin and Seattle the brief says plainly that the city does
not publish the contractor, rather than pretending every permit is an open package.
