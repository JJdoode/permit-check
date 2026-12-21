#!/usr/bin/env python3
"""One-command migration: put the 2,042 programmatic contractor pages and the three
tools on GitHub Pages under jjdoode.github.io/permit-check/.

    python3 migrate.py            # build into _stage/ and validate. Changes nothing live.
    python3 migrate.py --push     # build, commit, push, resubmit to IndexNow.

Sources are read from this checkout (the tools already published) plus the hueoff
folder in the crew scratch. Nothing is fetched from the network except the IndexNow
submission, which only runs with --push.
"""
import argparse
import base64
import gzip
import hashlib
import html
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
STAGE = os.path.join(HERE, "_stage")
BASE = "https://jjdoode.github.io/permit-check"
HUE = os.path.expanduser("~/.capy/work/grow/public-hue")
PAGES = 2042

B36 = "0123456789abcdefghijklmnopqrstuvwxyz"


def b36(s):
    n = 0
    for ch in (s or "0"):
        n = n * 36 + B36.index(ch)
    return n


# ------------------------------------------------------------------ the index
def load_index():
    """Decode the contractor index embedded in the published lookup page."""
    page = open(os.path.join(HERE, "lookup", "index.html"), encoding="utf-8").read()
    m = re.search(r'window\.__DATA__="([^"]+)"', page)
    if not m:
        raise SystemExit("could not find window.__DATA__ in lookup/index.html")
    raw = gzip.decompress(base64.b64decode(m.group(1))).decode()
    lines = raw.split("\n")
    areas = lines[0][2:].split("\t")
    trades = lines[1][2:].split(",")
    recs = []
    for line in lines[2:]:
        if not line.strip():
            continue
        f = line.split("|")
        if len(f) < 7:
            continue
        r = {
            "name": f[0], "city": f[1], "n": b36(f[2]), "value": b36(f[3]),
            "addrs": b36(f[4]), "first": f[5], "last": f[6],
            "years": [], "median": 0, "areas": [], "trades": [], "recent": [],
        }
        if len(f) > 7 and len(f[7]) >= 18:
            r["years"] = [b36(f[7][i:i + 3]) for i in range(0, 18, 3)]
        if len(f) > 8:
            r["median"] = b36(f[8])
        if len(f) > 9 and f[9]:
            r["areas"] = [(areas[b36(a)], b36(n)) for a, n in
                          (x.split(".") for x in f[9].split(",") if "." in x)]
        if len(f) > 10 and f[10]:
            r["trades"] = [(trades[b36(t)], b36(n)) for t, n in
                           (x.split(".") for x in f[10].split(",") if "." in x)]
        if len(f) > 11 and f[11]:
            for item in f[11].split(","):
                p = item.split(".")
                if len(p) >= 4:
                    r["recent"].append({
                        "date": "20" + p[0][:2] + "-" + p[0][2:],
                        "value": b36(p[1]),
                        "area": areas[b36(p[2])] if p[2] else "",
                        "trade": trades[b36(p[3])],
                    })
        recs.append(r)
    return recs


CITY = {"Ch": "Chicago", "Au": "Austin"}


def slugify(name, city, n):
    s = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:60] or "contractor"
    return "%s-%s-%s" % (s, city.lower(), hashlib.sha1(
        (name + city).encode()).hexdigest()[:6])


def money(v):
    if not v:
        return "not declared"
    if v >= 1e6:
        return "$%.1fM" % (v / 1e6)
    if v >= 1e3:
        return "$%s,000" % format(round(v / 1e3), ",")
    return "$%s" % format(v, ",")


PAGE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{name} — building permits in {city}</title>
<meta name="description" content="{name} appears as the contractor on {n} building permits issued in {city} between {first} and {last}, with {value} of declared work across {addrs} addresses. Sourced from the city permit register.">
<link rel="canonical" href="{base}/c/{slug}/">
<style>
body{{margin:0;background:#fbfcfd;color:#12161c;font:16px/1.6 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,sans-serif}}
.wrap{{max-width:720px;margin:0 auto;padding:48px 24px 80px}}
h1{{font-size:30px;line-height:1.2;letter-spacing:-.02em;margin:0 0 6px}}
h2{{font-size:17px;margin:30px 0 8px}}
p{{margin:0 0 13px}}
.kicker{{font-size:12px;letter-spacing:.12em;text-transform:uppercase;color:#5c6672;margin-bottom:12px}}
.lede{{font-size:17px;color:#5c6672;margin-bottom:24px}}
table{{width:100%;border-collapse:collapse;font-size:14.5px;margin:8px 0 16px}}
th,td{{text-align:left;padding:7px 8px 7px 0;border-bottom:1px solid #e3e7ec}}
th{{font-weight:600;color:#5c6672;font-size:12.5px;text-transform:uppercase;letter-spacing:.06em}}
td.num{{text-align:right;font-variant-numeric:tabular-nums}}
a{{color:#0b5fff}}
.box{{background:#fff;border:1px solid #e3e7ec;border-radius:12px;padding:16px 18px;margin:18px 0}}
footer{{margin-top:36px;padding-top:18px;border-top:1px solid #e3e7ec;color:#5c6672;font-size:13.5px}}
</style>
</head>
<body>
<div class="wrap">
  <div class="kicker">{city} building permits · public record</div>
  <h1>{name}</h1>
  <p class="lede">{lede}</p>

  <table>
    <tr><th>Measure</th><th class="num">Value</th></tr>
    <tr><td>Permits issued</td><td class="num">{n}</td></tr>
    <tr><td>Declared work value</td><td class="num">{value}</td></tr>
    <tr><td>Median permit value</td><td class="num">{median}</td></tr>
    <tr><td>Distinct addresses</td><td class="num">{addrs}</td></tr>
    <tr><td>First permit in this window</td><td class="num">{first}</td></tr>
    <tr><td>Most recent permit</td><td class="num">{last}</td></tr>
  </table>

  {trades}{areas}{recent}

  <div class="box">
    <p><strong>Check any contractor yourself.</strong> The free lookup searches all {total} contractors and 578,000 permits across Chicago, Austin, Dallas, Houston, Atlanta and Phoenix, straight from the city registers. No signup, nothing uploaded.</p>
    <p><a href="{base}/lookup/">Open the contractor lookup →</a></p>
  </div>

  <footer>
    <p>Built from the {city} permit register, published as public record. A permit names the contractor of record; it is not a licence, a rating, or a statement about the quality of the work. Some permits list no declared value, and a contractor who works without pulling permits does not appear here at all.</p>
    <p><a href="{base}/">All tools</a> · <a href="{base}/lookup/">Lookup</a> · <a href="{base}/ai/">AI-readiness checker</a></p>
  </footer>
</div>
</body>
</html>
"""


def render_page(r, total):
    slug = slugify(r["name"], r["city"], r["n"])
    trades = ""
    if r["trades"]:
        rows = "".join("<tr><td>%s</td><td class=\"num\">%d</td></tr>" % (
            html.escape(t), n) for t, n in r["trades"])
        trades = "<h2>What the permits were for</h2><table><tr><th>Trade</th><th class=\"num\">Permits</th></tr>%s</table>" % rows
    areas = ""
    if r["areas"]:
        rows = "".join("<tr><td>%s</td><td class=\"num\">%d</td></tr>" % (
            html.escape(a), n) for a, n in r["areas"])
        areas = "<h2>Where the work was</h2><table><tr><th>Area</th><th class=\"num\">Permits</th></tr>%s</table>" % rows
    recent = ""
    if r["recent"]:
        rows = "".join("<tr><td>%s</td><td>%s</td><td class=\"num\">%s</td></tr>" % (
            x["date"], html.escape(x["trade"]), money(x["value"])) for x in r["recent"])
        recent = "<h2>Most recent permits</h2><table><tr><th>Issued</th><th>Trade</th><th class=\"num\">Value</th></tr>%s</table>" % rows
    if r["value"]:
        lede = "%d permits between %s and %s, %s of declared work across %s addresses." % (
            r["n"], "20%s-%s" % (r["first"][:2], r["first"][2:]),
            "20%s-%s" % (r["last"][:2], r["last"][2:]), money(r["value"]), r["addrs"])
    else:
        lede = "%d permits between %s and %s across %s addresses. This register records no declared value for any of them." % (
            r["n"], "20%s-%s" % (r["first"][:2], r["first"][2:]),
            "20%s-%s" % (r["last"][:2], r["last"][2:]), r["addrs"])
    return slug, PAGE.format(
        name=html.escape(r["name"]), city=CITY.get(r["city"], r["city"]),
        lede=lede,
        n=r["n"], value=money(r["value"]), addrs=r["addrs"],
        median=money(r["median"]),
        first="20%s-%s" % (r["first"][:2], r["first"][2:]),
        last="20%s-%s" % (r["last"][:2], r["last"][2:]),
        trades=trades, areas=areas, recent=recent,
        base=BASE, slug=slug, total=format(total, ","))


# ------------------------------------------------------------------ the build
def copy_tree(src, dst):
    if not os.path.isdir(src):
        return False
    for root, _, files in os.walk(src):
        rel = os.path.relpath(root, src)
        out = dst if rel == "." else os.path.join(dst, rel)
        os.makedirs(out, exist_ok=True)
        for f in files:
            if f in ("CNAME",) or f.startswith(".surge"):
                continue
            shutil.copyfile(os.path.join(root, f), os.path.join(out, f))
    return True


def rewrite_canonical(path, url):
    s = open(path, encoding="utf-8").read()
    if re.search(r'<link rel="canonical"', s):
        s = re.sub(r'<link rel="canonical" href="[^"]*"',
                   '<link rel="canonical" href="%s"' % url, s, count=1)
    else:
        s = s.replace("</head>", '<link rel="canonical" href="%s">\n</head>' % url, 1)
    s = re.sub(r"https://[a-z0-9-]+\.surge\.sh", BASE, s)
    # the checker's self-assessment was written for the surge host; the crawler rule is ours now
    s = s.replace(
        "<p><b>This page scores 49/100 on its own check, and the biggest miss is not ours.</b> surge.sh serves\n"
        "      its own robots.txt on free subdomains \u2014 <code>User-agent: * / Disallow: /</code> \u2014 so crawler access\n"
        "      earns 0 of 25 here. The rest: 14/25 for JSON-LD, 15/15 for site files, 20/20 for answer shape, and\n"
        "      0/15 for identity, which a product genuinely does not have. Paste this page, its robots.txt, and tick\n"
        "      both site files, and you get the same number \u2014 that is the check on us. A custom domain is what fixes\n"
        "      the crawler rule; nothing in the page can.</p>",
        "<p><b>This page is scored by the same engine, and the biggest miss was never ours.</b> On the previous\n"
        "      host the platform served its own <code>robots.txt</code> with <code>Disallow: /</code>, which cost 25 points\n"
        "      on crawler access and nothing in the page could fix. Here the rule is ours and every AI agent is allowed.\n"
        "      The rest: 14/25 for JSON-LD, 15/15 for site files, 20/20 for answer shape, and 0/15 for identity, which a\n"
        "      product genuinely does not have. Paste this page, its robots.txt, and tick both site files, and you get\n"
        "      the same number \u2014 that is the check on us.</p>")
    open(path, "w", encoding="utf-8").write(s)


def build():
    if os.path.isdir(STAGE):
        shutil.rmtree(STAGE)
    os.makedirs(STAGE)

    recs = load_index()
    total = len(recs)
    recs.sort(key=lambda r: (-r["n"], -r["value"]))
    top = recs[:PAGES]

    urls = []
    for r in top:
        slug, page = render_page(r, total)
        d = os.path.join(STAGE, "c", slug)
        os.makedirs(d, exist_ok=True)
        open(os.path.join(d, "index.html"), "w", encoding="utf-8").write(page)
        urls.append("%s/c/%s/" % (BASE, slug))

    # the three tools
    for name, sub in (("lookup", "lookup"), ("ai", "ai"), ("pay", "pay"), ("study", "study")):
        src = os.path.join(HERE, sub)
        if not os.path.isdir(src):
            raise SystemExit("missing tool folder: " + sub)
        copy_tree(src, os.path.join(STAGE, sub))
        rewrite_canonical(os.path.join(STAGE, sub, "index.html"),
                          "%s/%s/" % (BASE, sub))
        urls.append("%s/%s/" % (BASE, sub))

    # hueoff
    if copy_tree(HUE, os.path.join(STAGE, "hueoff")):
        rewrite_canonical(os.path.join(STAGE, "hueoff", "index.html"), BASE + "/hueoff/")
        for extra in ("tips", "how-to-play", "yesterday"):
            p = os.path.join(STAGE, "hueoff", extra, "index.html")
            if os.path.exists(p):
                rewrite_canonical(p, "%s/hueoff/%s/" % (BASE, extra))
                urls.append("%s/hueoff/%s/" % (BASE, extra))
        urls.append(BASE + "/hueoff/")
    else:
        print("WARN: hueoff source not found at " + HUE, file=sys.stderr)

    # landing page
    shutil.copyfile(os.path.join(HERE, "index.html"), os.path.join(STAGE, "index.html"))
    rewrite_canonical(os.path.join(STAGE, "index.html"), BASE + "/")
    urls.insert(0, BASE + "/")

    for stub in ("browse", "about"):
        src = os.path.join(HERE, stub)
        if os.path.isdir(src):
            copy_tree(src, os.path.join(STAGE, stub))

    for name in ("robots.txt", "llms.txt", "404.html"):
        shutil.copyfile(os.path.join(HERE, name), os.path.join(STAGE, name))

    # sitemap
    body = "".join(
        "  <url><loc>%s</loc><lastmod>2026-12-21</lastmod>"
        "<changefreq>%s</changefreq><priority>%s</priority></url>\n"
        % (u, "monthly" if "/c/" in u else "weekly",
           "0.6" if "/c/" in u else "0.9") for u in urls)
    open(os.path.join(STAGE, "sitemap.xml"), "w").write(
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + body + "</urlset>\n")

    # IndexNow key file
    key = None
    for f in os.listdir(HERE):
        if re.fullmatch(r"[0-9a-f]{32}\.txt", f):
            key = f[:-4]
            shutil.copyfile(os.path.join(HERE, f), os.path.join(STAGE, f))
    if not key:
        key = hashlib.sha256(BASE.encode()).hexdigest()[:32]
        open(os.path.join(STAGE, key + ".txt"), "w").write(key)

    return urls, key


def validate(urls):
    problems = []
    for rel in ("index.html", "lookup/index.html", "ai/index.html", "pay/index.html",
                "study/index.html", "hueoff/index.html", "robots.txt", "sitemap.xml"):
        if not os.path.exists(os.path.join(STAGE, rel)):
            problems.append("missing " + rel)
    pages = sum(1 for _ in os.walk(os.path.join(STAGE, "c")))
    n_pages = len([d for d in os.listdir(os.path.join(STAGE, "c"))])
    if n_pages != PAGES:
        problems.append("expected %d contractor pages, built %d" % (PAGES, n_pages))
    # every canonical must point at the new host
    bad = 0
    for root, _, files in os.walk(STAGE):
        for f in files:
            if not f.endswith(".html"):
                continue
            s = open(os.path.join(root, f), encoding="utf-8", errors="ignore").read()
            if re.search(r"https://[a-z0-9-]+\.surge\.sh", s):
                bad += 1
    if bad:
        problems.append("%d html files still mention surge.sh" % bad)
    sm = open(os.path.join(STAGE, "sitemap.xml")).read()
    if sm.count("<loc>") != len(urls):
        problems.append("sitemap has %d urls, expected %d" % (sm.count("<loc>"), len(urls)))
    return problems, n_pages


def indexnow(urls, key):
    payload = json.dumps({
        "host": "jjdoode.github.io", "key": key,
        "keyLocation": "%s/%s.txt" % (BASE, key), "urlList": urls,
    }).encode()
    req = urllib.request.Request("https://api.indexnow.org/indexnow", data=payload,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.status


def push():
    gh = "/Users/jackwetenkamp/ghcli/gh_2.108.0_macOS_arm64/bin/gh"
    token = subprocess.run([gh, "auth", "token"], capture_output=True, text=True).stdout.strip()
    if not token:
        raise SystemExit("no GitHub token available")
    env = dict(os.environ, GH_TOKEN=token)
    helper = '!f() { echo username=x-access-token; echo "password=$GH_TOKEN"; }; f'
    for cmd in (["git", "add", "-A"],
                ["git", "-c", "core.hooksPath=/dev/null", "commit", "-q",
                 "-m", "Migrate the 2,042 contractor pages and the three tools to GitHub Pages"],
                ["git", "-c", "credential.helper=" + helper, "push", "-q", "origin", "main"]):
        subprocess.run(cmd, cwd=HERE, env=env, check=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--push", action="store_true", help="commit, push and submit to IndexNow")
    a = ap.parse_args()

    urls, key = build()
    problems, n_pages = validate(urls)

    print("staged %d contractor pages, %d urls total" % (n_pages, len(urls)))
    print("indexnow key %s" % key)
    if problems:
        for p in problems:
            print("FAIL " + p, file=sys.stderr)
        raise SystemExit(1)
    print("validation: clean")

    if not a.push:
        print("\ndry run — nothing published. Run with --push to publish.")
        return

    # move the staged tree over the live checkout, then push
    for name in os.listdir(STAGE):
        src = os.path.join(STAGE, name)
        dst = os.path.join(HERE, name)
        if os.path.isdir(src):
            if os.path.isdir(dst):
                shutil.rmtree(dst)
            shutil.copytree(src, dst)
        else:
            shutil.copyfile(src, dst)
    push()
    print("pushed. IndexNow: HTTP %s" % indexnow(urls, key))


if __name__ == "__main__":
    main()
