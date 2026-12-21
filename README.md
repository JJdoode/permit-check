# permit-check

Two free, no-signup checkers built from real public data, plus a measured study of how AI assistants read business websites.

**Live:** https://jjdoode.github.io/permit-check/

| Page | What it is |
|---|---|
| [`/lookup/`](https://jjdoode.github.io/permit-check/lookup/) | Search 35,266 contractors and 578,000 building permits across Chicago, Austin, Dallas, Houston, Atlanta and Phoenix. One self-contained 1.3 MB HTML file — no server, no build step, works offline. |
| [`/ai/`](https://jjdoode.github.io/permit-check/ai/) | Paste a page and score it out of 100 on whether ChatGPT, Perplexity, Claude and Gemini can crawl it, read its business facts as JSON-LD, find answer-shaped content, and agree on its identity. Runs entirely in the browser; nothing is uploaded. |
| [`/study/`](https://jjdoode.github.io/permit-check/study/) | 34 US law-firm websites scored with the same five-check rubric, measured 21 December 2026. |
| [`/pay/`](https://jjdoode.github.io/permit-check/pay/) | The $399 readiness pack: `schema.jsonld`, `llms.txt`, five answer blocks and a 90-day plan, generated in the buyer's browser after a USDC-on-Base payment is verified against the chain. |

## The study, in one paragraph

34 law-firm sites, median **63/100**. Every one of them allows GPTBot, OAI-SearchBot, ClaudeBot and PerplexityBot — the 25-point crawler check was earned in full by all 34. The points are lost on structured data (average **11.9 of 25**) and answer-shaped content (**7.1 of 20**). None publish an `llms.txt`. None use `FAQPage` schema. Two use `LocalBusiness` schema. The crawler door is open and there is almost nothing behind it.

Method, weights and the full distribution are on the [study page](https://jjdoode.github.io/permit-check/study/). The sample is a convenience sample drawn from the public case-study pages of US legal-marketing agencies — firms that already pay for marketing, which if anything biases scores upward.

## The five checks

| Check | Weight |
|---|---|
| AI answer engines may crawl the site (`robots.txt`, ten agents) | 25 |
| Machine-readable business facts (JSON-LD) | 25 |
| Sitemap, `llms.txt`, title and meta description | 15 |
| Content shaped like an answer (`FAQPage`, question headings, body length) | 20 |
| Consistent identity (`sameAs`, one phone number, city above the fold) | 15 |

## Data

City permit registers published as public record. Every dataset names its own gaps: the Austin extract carries no owner names, the Dallas extract no contractor or declared value, the Houston extract no declared value, and Phoenix is thin (solar and battery permits only).

## Running it

There is nothing to install. Every page is static HTML with inline CSS and JavaScript; open `index.html` in a browser, or serve the folder:

```
python3 -m http.server 8000
```

No analytics, no cookies, no third-party scripts, no build step.
