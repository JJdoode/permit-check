# Opportunity Monitor

A weekly, scored feed of the public opportunities a specific kind of business
should bid on or chase. One command in, one-page PDF plus a full CSV out.

```bash
python3 monitor.py --vertical electrical --metro chicago
```

```
[1/4] Chicago, IL building permits, last 14 days over $250,000 …
      118 permits with a named contact
[2/4] Chicago, IL business licences, last 14 days …
      78 new licences in signal categories
[3/4] SAM.gov federal opportunities for electrical …
      3 open notices in IL
[4/4] USAspending award history, last 12 months …
      10 awards

  195 opportunities scored
  118 projects entering construction, 18 with the package still open
  3 open formal solicitations, 1 closing within 14 days
  $324,964,479 of published construction value
  $32,496,447 of estimated electrical package value

  PDF  out/opportunity-monitor-chicago-electrical-2026-12-20.pdf
  CSV  out/opportunity-monitor-chicago-electrical-2026-12-20.csv
```

## Options

| Flag | Default | What it does |
|---|---|---|
| `--vertical` | `electrical` | Trade key from `config/verticals.json` |
| `--metro` | `chicago` | Metro key from `config/metros.json` |
| `--days` | `14` | Look-back window |
| `--min-cost` | `250000` | Minimum published construction cost |
| `--top` | `12` | Rows on the one-page PDF |
| `--out` | `out` | Output directory |
| `--no-awards` | off | Skip the USAspending sidebar |

## Adding a vertical

Add an entry to `config/verticals.json`:

```json
"roofing": {
  "label": "Roofing contractors",
  "short": "roofing",
  "naics": ["238160"],
  "psc": ["Z2AA", "Y1AA"],
  "permit_types": ["PERMIT - NEW CONSTRUCTION"],
  "permit_keywords": ["roof", "membrane", "flashing", "re-roof"],
  "scope_boost_keywords": ["warehouse", "school", "high-rise"],
  "share_of_cost": 0.06,
  "share_note": "Roofing runs 4-8% of hard cost; 6% used.",
  "license_note": "..."
}
```

`share_of_cost` is the trade's normal share of hard construction cost. It is the
only number in the pipeline that is a judgement call, and it is labelled as an
estimate on every row.

## Adding a metro

Add an entry to `config/metros.json`. A metro needs a `permit_map` to get the
pipeline half:

```json
"denver": {
  "label": "Denver, CO",
  "state": "CO",
  "socrata_domain": "data.denvergov.org",
  "sam_states": ["CO"],
  "usaspending_place": {"country": "USA", "state": "CO", "city": "DENVER"},
  "permit_map": {
    "dataset": "<dataset-id>",
    "date_field": "issued_date",
    "cost_field": "valuation",
    "type_field": "permit_type",
    "desc_field": "description",
    "id_field": "permit_number",
    "address_field": "address",
    "contacts": false,
    "link_field": ""
  }
}
```

`contacts: false` is the honest default for most cities. Chicago is unusual in
publishing the general contractor and the electrical contractor on the permit;
where a city does not, the brief says so on every row instead of pretending every
permit is an open package.

## How scoring works

Three axes, summed to 100.

| Axis | Range | What it measures |
|---|---|---|
| Fit | 0-35 | Does the scope land in this trade — NAICS/PSC match, permit type, scope keywords |
| Urgency | 0-25 | Days to a bid deadline, or days since a permit issued |
| Value | 0-40 | Size of the package the trade would actually win, on a step scale |

Pipeline rows then take an adjustment: **+8** when no contractor of this trade is
named on the permit (the package is open), **-8** when one already is (it is
competitive intel, not an opportunity), and **-8** more when the estimated package
is under $25,000 and probably below a mobilisation cost.

Value carries the most weight on purpose: a contractor's week is finite, and a
$12k tenant buildout is not worth the same attention as a $350k hospital fit-out.

## Files

| File | What it is |
|---|---|
| `monitor.py` | CLI and orchestration |
| `sources.py` | The four live fetchers |
| `score.py` | Scoring, value extraction, reason strings |
| `render.py` | One-page PDF and full CSV |
| `config/verticals.json` | Trade definitions |
| `config/metros.json` | Metro definitions and field maps |
| `sources.md` | Every source, its licence, its access method, and what was dropped |

## Dependencies

`requests`, `reportlab`. Both install with `pip3 install --user requests reportlab`.

## Known fragility

The SAM.gov fetcher uses the JSON endpoint the sam.gov search page itself calls,
not the documented developer API (which needs a registered key). It can change
without notice. If a run returns zero federal notices, check that endpoint first.
