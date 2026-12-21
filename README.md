# Plain Record

**Public records, made plain.** https://jjdoode.github.io/permit-check/

Plain Record is an independent studio that reads public records and turns them into files a local
business can use: free checkers for contractor permits, AI readability and email spoofing, and paid
files from $19 to $599. No accounts, no tracking, nothing you paste leaves your browser. New since
December 2026.

## Pages

| Page | What it is |
|---|---|
| [`/`](https://jjdoode.github.io/permit-check/) | The company home: who this is for, the three free checkers, the 34-site study, and the six-rung offer ladder. |
| [`/lookup/`](https://jjdoode.github.io/permit-check/lookup/) | Search 35,266 contractors and 578,000 building permits across Chicago, Austin, Dallas, Houston, Atlanta and Phoenix. One self-contained 1.3 MB HTML file — no server, no build step, works offline. |
| [`/ai/`](https://jjdoode.github.io/permit-check/ai/) | Paste a page and score it out of 100 on whether ChatGPT, Perplexity, Claude and Gemini can crawl it, read its business facts as JSON-LD, find answer-shaped content, and agree on its identity. Runs entirely in the browser. |
| [`/email/`](https://jjdoode.github.io/permit-check/email/) | Type a domain and see whether anyone can send email that appears to come from it. Reads SPF, DMARC, DKIM, DNSSEC, MTA-STS and TLS reporting from public DNS. |
| [`/study/`](https://jjdoode.github.io/permit-check/study/) | 34 US law-firm websites scored with the same five-check rubric, measured 21 December 2026. |
| [`/email/study/`](https://jjdoode.github.io/permit-check/email/study/) | The same 34 firms, checked for email spoofing. 25 of 34 can be impersonated today: 11 publish no DMARC, 14 publish `p=none`. |
| [`/monitor/`](https://jjdoode.github.io/permit-check/monitor/) | The Opportunity Monitor: a weekly brief for one trade in one metro. A real week is published free. |
| [`/briefs/`](https://jjdoode.github.io/permit-check/briefs/) | The weekly brief archive: one dated, permanent page per week, per trade and metro. Chicago electrical and Chicago HVAC since 20 December 2026. |
| [`/briefs/chicago-electrical/`](https://jjdoode.github.io/permit-check/briefs/chicago-electrical/) | Every Chicago electrical week, newest first. |
| [`/briefs/chicago-hvac/`](https://jjdoode.github.io/permit-check/briefs/chicago-hvac/) | Every Chicago HVAC week, newest first. |
| [`/pay/`](https://jjdoode.github.io/permit-check/pay/) | The $399 readiness pack, generated in the buyer's browser after a USDC-on-Base payment is verified against the chain. |
| [`/about/`](https://jjdoode.github.io/permit-check/about/) | What the company does, how it works, and what it is not. |

## The offer ladder

1. **Free check** — $0. The three checkers.
2. **The AI pack** — $19. Six files generated from your own page: `schema.jsonld`, `llms.txt`, `faq-block.html`, `plan-90d.md`, `report.html`, `prompts.md`.
3. **Email records pack** — $99. The exact DNS records to paste, built from your real records, with the staged order from `p=none` to `quarantine` to `reject`.
4. **Email migration pack** — $299. The records plus click-by-click steps, the 14-day calendar, the rollback and a printable report.
5. **Opportunity Monitor** — $149/month. A weekly brief for one trade in one metro. Built and running; not yet on sale.
6. **Permit data file** — $249 one metro, $399 two, $599 all six. 20,467 properties across six metros.
7. **AI-readiness audit** — $399. The same five checks, run across the pages that matter, fixes written from real facts.
8. **White-label audits** — $149/site. The same audit under an agency's logo.

## The study, in one paragraph

34 law-firm sites, median **63/100**. Every one of them allows GPTBot, OAI-SearchBot, ClaudeBot and PerplexityBot — the 25-point crawler check was earned in full by all 34. The points are lost on structured data (average **11.9 of 25**) and answer-shaped content (**7.1 of 20**). None publish an `llms.txt`. None use `FAQPage` schema. Two use `LocalBusiness` schema. The crawler door is open and there is almost nothing behind it.

The sample is a convenience sample drawn from the public case-study pages of US legal-marketing agencies — firms that already pay for marketing, which if anything biases scores upward.

## Data

City permit registers published as public record. Every dataset names its own gaps: the Austin extract carries no owner names, the Dallas extract no contractor or declared value, the Houston extract no declared value, and Phoenix is thin (solar and battery permits only).

## Publishing a weekly brief

One command generates a week, writes the page, adds it to the archive, rewrites the sitemap and
`llms.txt`, commits, pushes and submits the new URLs to IndexNow:

```
python3 tools/publish_brief.py --vertical electrical --metro chicago --push
```

The whole grid is the same command with `--grid`: every metro that publishes a contractor field,
crossed with every trade, in one run.

```
python3 tools/publish_brief.py --grid --push
```

### The grid, and what it can carry

| Metro | Source | Contractor on the permit? | In the grid |
|---|---|---|---|
| Chicago, IL | Socrata `ydr8-5enu` | general contractor **and** trade contractor | yes |
| Phoenix, AZ | PDD Online issued-permit search | contractor of record **and phone**, plus the owner | yes |
| Dallas, TX | Socrata `e7gq-4sah` | trade contractor only | no — register frozen at 31 Dec 2025 |
| Austin, TX | Socrata `3syk-w9eu` | none (27 columns) | no |
| Seattle, WA | Socrata `76t5-zqzr` | none (31 columns) | no |
| Houston, TX | weekly spreadsheet | none, and no declared value | no |
| Atlanta, GA | application log | none | no |

Trades: electrical, HVAC, roofing, plumbing, general. Ten briefs a week, two metros by five trades.
Each skip reason lives in `tools/om/config/metros.json` as `grid_skip`, so the grid run prints it
every time rather than quietly dropping a city.

### The cron line

Every Monday at 06:00, for the week that ended the Sunday before:

```
0 6 * * 1 cd "$HOME/permit-check" && python3 tools/publish_brief.py --grid --as-of "$(date -v-1d +\%Y-\%m-\%d)" --push >> logs/briefs.log 2>&1
```

`date -v-1d` is BSD (macOS); on GNU use `date -d yesterday +\%Y-\%m-\%d`. The `--as-of` matters:
without it the window ends on the run day, so a Monday run would straddle two weeks. The run is safe
to repeat — a week already published is skipped, not overwritten, and a metro whose source is down
fails on its own without stopping the rest of the grid.

`--as-of YYYY-MM-DD` pins the last day of the window so a run is reproducible. `--rebuild` rewrites
the archive, the series pages, the sitemap and `llms.txt` from `briefs/manifest.json` without
touching the network. A dry run is the same command without `--push`.

Two rules are enforced in code:

- **A week with no rows is never published.** The command exits non-zero and leaves the site alone.
- **A thin week is published with its thinness stated** — in the title, the description and a warning
  box on the page. Nothing is padded and no row is invented.
- **A published week is permanent.** Re-running the same week refuses unless you pass `--force`.

The engine is in `tools/om/`: `sources.py` (four open records, no keys), `score.py` (fit, urgency,
value, summed to 100), `render.py` (the one-page PDF) and `config/` (one JSON block per trade and
per metro). Adding a trade is one config block; adding a city is one block plus a field map onto its
open-data permit register.

## Running it

There is nothing to install. Every page is static HTML with inline CSS and JavaScript; open `index.html` in a browser, or serve the folder:

```
python3 -m http.server 8000
```

No analytics, no cookies, no third-party scripts, no build step.

## The other properties

The same company, on the same ladder, at:

- https://permit-check.surge.sh — the contractor permit lookup
- https://answer-ready.surge.sh — the AI-readiness checker and the $399 audit
- https://aeo-pack.surge.sh — the $19 AI pack
- https://permit-pulse.surge.sh — the permit data files
- https://agency-audits.surge.sh — the white-label audits
