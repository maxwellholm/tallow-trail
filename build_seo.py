#!/usr/bin/env python3
"""
Generate SEO pages for seedoilfree.io from the listings in index.html.

  python3 build_seo.py

Outputs (all static, safe to re-run):
  nyc/<borough>/index.html          borough hubs
  nyc/<neighborhood>/index.html     neighborhoods with 2+ listings
  restaurants/<id>/index.html       one page per NYC independent
  chains/index.html, chains/<id>/   chain ordering guides
  sitemap.xml                       every page above + homepage
and injects a "Browse" link block into index.html (between markers).

Source of truth is still index.html; edit listings there, then re-run.
Only facts already in index.html are used. Nothing is invented.
"""
import html as H
import json
import re
import shutil
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).parent
# pages link /favicon.svg; the repo only holds a copy named "favicon (1).svg", so publish it under the linked name
if not (ROOT / "favicon.svg").exists() and (ROOT / "favicon (1).svg").exists():
    shutil.copyfile(ROOT / "favicon (1).svg", ROOT / "favicon.svg")
SITE = "https://www.seedoilfree.io"
TODAY = datetime.now(ZoneInfo("America/New_York")).date().isoformat()
FORM = "https://docs.google.com/forms/d/e/1FAIpQLScsp772u4Dn8vuZAyEnDB0y6Jvti7MJqHUeB5YC0RHwp_Le4Q/viewform?usp=sharing"
# Newsletter: set NEWSLETTER_URL to the publication's base URL (e.g. "https://seedoilfree.substack.com")
# once the Substack exists. While empty, the form falls back to a mailto so nothing is silently lost.
NEWSLETTER_URL = "https://seedoilfreenyc.substack.com"
NEWSLETTER_FALLBACK_EMAIL = "maxholm21@gmail.com"
BOROUGHS = {"manhattan": "Manhattan", "brooklyn": "Brooklyn", "queens": "Queens", "staten-island": "Staten Island"}

src = (ROOT / "index.html").read_text(encoding="utf-8")
CSS = re.search(r"<style>(.*?)</style>", src, re.S).group(1)
GTAG = re.search(r"<!-- Google tag.*?</script>\s*<script>.*?</script>", src, re.S).group(0)
# top bar shared by every generated page: logo and menu come from the homepage
LOGO = re.search(r'<svg class="logo-mark".*?</svg>', src, re.S).group(0)
NAV = re.search(r'<nav class="topnav".*?</nav>', src, re.S).group(0)
HEADER = f'''<header>
    <div class="brand"><a href="/" style="text-decoration:none;color:inherit"><div class="brand-in">{LOGO}<p class="wordmark">Seedoilfree</p></div></a></div>
    {NAV}
    <div class="header-right"><a class="top-submit-link" href="{FORM}" target="_blank" rel="noopener">Suggest a spot</a></div>
  </header>'''
FONTS = re.search(r'<link href="https://fonts.googleapis.com[^>]+>', src).group(0)


# Dates only move when a page's content does. Each page keeps the date it had in the last sitemap
# unless something other than its dates or styles changed.
_old_map = ROOT / "sitemap.xml"
LASTMOD = dict(re.findall(re.escape(SITE) + r"([^<]*)</loc><lastmod>([\d-]+)", _old_map.read_text(encoding="utf-8"))) if _old_map.exists() else {}
OLD_HOME = src


def keep_date(path, new, old):
    """Return the page with its previous date if only dates or styles changed, else stamped today."""
    def bare(t):
        # the look (styles, fonts, top bar, heading wrapper) is not content
        t = re.sub(r"<style>.*?</style>|<header>.*?</header>|<link href=\"https://fonts[^>]+>|<meta name=\"theme-color\"[^>]+>|<div class=\"hero\">|</div><!-- /hero -->| class=\"t3\"", "", t, flags=re.S)
        return re.sub(r"\s+", " ", re.sub(r"\d{4}-\d{2}-\d{2}", "", t))
    if path in LASTMOD and old is not None and bare(new) == bare(old):
        return new.replace(TODAY, LASTMOD[path])
    LASTMOD[path] = TODAY
    return new


def slugify(t):
    t = H.unescape(t).lower().replace("&", " and ")
    t = re.sub(r"['’`]", "", t)
    return re.sub(r"[^a-z0-9]+", "-", t).strip("-")


def strip_tags(t):
    return H.unescape(re.sub(r"<[^>]+>", "", t)).strip()


# ---------- parse listings ----------
rows = []
pat = re.compile(
    r'<div class="row" id="([^"]+)" data-state="(\w+)" data-status="(\w+)" '
    r'data-type="(\w+)" data-area="([\w-]+)">(.*?)\n    </div>\n', re.S)
for m in pat.finditer(src):
    rid, state, status, typ, area, body = m.groups()
    g = lambda cls: (re.search(r'class="%s"[^>]*>(.*?)</(?:div|h3|a)>' % cls, body, re.S) or [None, ""])[1]
    name = strip_tags(re.sub(r'<span class="new-badge">.*?</span>', "", g("row-name")))
    loc_raw = g("row-loc")
    loc = strip_tags(loc_raw)
    ig = re.search(r'class="ig-link" href="([^"]+)"[^>]*>.*?(@[\w.]+)', body, re.S)
    icon = strip_tags(g("row-icon"))
    act = re.search(r'<div class="row-actions">(.*?)</div>', body, re.S)
    hood = loc.split(",")[0].strip() if state == "NY" and typ == "independent" else None
    rows.append(dict(
        id=rid, state=state, status=status, type=typ, area=area, name=name, loc=loc,
        verified="verified in person" in loc_raw, note=strip_tags(g("row-note")),
        fat=strip_tags(g("row-fat")), ig_url=ig.group(1) if ig else None,
        ig_handle=ig.group(2) if ig else None, uses_seed_oil="USES SEED OIL" in body, unknown=">UNCONFIRMED<" in body, icon=icon, hood=hood, actions=act.group(1) if act else ""))

for r in rows:  # confirmed with the restaurant (phone/email) but not visited
    r["confirmed"] = (r["status"] == "clean" and not r["verified"] and r["type"] == "independent"
                      and re.search(r"confirmed (with the restaurant|by phone|by email)", r["fat"].lower()) is not None)
nyc = [r for r in rows if r["state"] == "NY" and r["type"] == "independent"]
chains = [r for r in rows if r["type"] == "chain"]
by_hood = defaultdict(list)
by_borough = defaultdict(list)
for r in nyc:
    by_hood[r["hood"]].append(r)
    by_borough[r["area"]].append(r)
# a neighborhood page is titled "seed oil free", so skip it when every listing there says USES SEED OIL
hood_pages = {h: v for h, v in by_hood.items() if len(v) >= 2 and not all(r["uses_seed_oil"] for r in v)}
# hood -> borough (first listing wins)
hood_borough = {h: v[0]["area"] for h, v in by_hood.items()}
PILL = {"clean": "CLEAN", "partial": "PARTIAL", "hack": "HACK ONLY"}
STATUS_TXT = {
    "clean": "cooks without seed oils",
    "partial": "is only partly seed-oil-free (some items or the fryer still use seed oil)",
    "hack": "uses seed oils, but you can order around them",
}


def status_txt(r):
    if r["unknown"]:
        return "is unconfirmed: we do not know what it cooks in yet"
    return "uses seed oil, per the listing note" if r["uses_seed_oil"] else STATUS_TXT[r["status"]]


def mix(items):
    """Honest one-line split of a listing group. Never count a PARTIAL or USES SEED OIL spot as seed-oil-free."""
    c = [r for r in items if r["status"] == "clean"]
    v = sum(r["verified"] for r in c)
    k = sum(1 for r in c if r["confirmed"])
    n = sum(1 for r in items if r["unknown"])
    p = sum(1 for r in items if r["status"] != "clean" and not r["uses_seed_oil"] and not r["unknown"])
    u = sum(1 for r in items if r["uses_seed_oil"])
    how = [x for x in (f"{v} verified in person" if v else "", f"{k} confirmed by the restaurant" if k else "",
                       f"{len(c) - v - k} reported" if len(c) - v - k else "") if x]
    s = f"{len(c)} listed as cooking without seed oils ({', '.join(how)})" if c else "none fully seed-oil-free yet"
    if p:
        s += f", {p} partial"
    if u:
        s += f", {u} that use{'s' if u == 1 else ''} seed oil"
    if n:
        s += f", {n} unconfirmed"
    return s


def in_area(h):
    """'on the Upper East Side', 'in the West Village', 'in SoHo'."""
    if h.endswith(" Side"):
        return f"on the {h}"
    return f"in the {h}" if h in ("East Village", "West Village", "Financial District", "Meatpacking District") else f"in {h}"


def clean_list_ld(name, items):
    """Structured data for a "seed oil free" list: only listings that carry that claim, or nothing at all."""
    c = [r for r in items if r["status"] == "clean"]
    return [{"@type": "ItemList", "name": name, "itemListElement": [
        {"@type": "ListItem", "position": i + 1, "item": rest_ld(r)} for i, r in enumerate(c)]}] if c else []


def rank(r):
    return (0 if r["verified"] else 1 if r["confirmed"] else 2 if r["status"] == "clean" else 5 if r["uses_seed_oil"] else 4 if r["unknown"] else 3, r["name"])


def e(t):
    return H.escape(t, quote=True)


def url_for(kind, key):
    return f"/{kind}/{key}/"


def card(r, link=True):
    href = url_for("chains", r["id"]) if r["type"] == "chain" else url_for("restaurants", r["id"])
    name = f'<a href="{href}">{e(r["name"])}</a>' if link else e(r["name"])
    ig = f'<a class="ig-link" href="{e(r["ig_url"])}" target="_blank" rel="noopener">📷 {e(r["ig_handle"])}</a>' if r["ig_url"] else ""
    actions_html = f'<div class="row-actions">{r["actions"]}</div>' if r.get("actions") else ""
    ver = ' · <span class="verified-tag">✓ verified in person</span>' if r["verified"] else ""
    loc = e(r["loc"].replace("✓ verified in person", "").rstrip(" ·"))
    # a "clean" listing nobody has verified in person is shown as REPORTED, not CLEAN
    reported = r["status"] == "clean" and not r["verified"] and r["type"] == "independent"
    pill_cls, pill_txt = ("reported", "REPORTED") if reported else (r["status"], PILL[r["status"]])
    if r.get("confirmed"):
        pill_cls, pill_txt = "confirmed", "CONFIRMED"
    if r["uses_seed_oil"]:
        pill_cls, pill_txt = "partial", "USES SEED OIL"
    if r["unknown"]:
        pill_cls, pill_txt = "partial", "UNCONFIRMED"
    return f'''<div class="row">
  <div class="row-icon">{r["icon"]}</div>
  <div class="row-main">
    <h3 class="row-name">{name}</h3>
    <div class="row-loc">{loc}{ver}</div>
    <div class="row-note">{e(r["note"])}</div>
    <div class="row-fat">{e(r["fat"])}</div>
    {ig}
    {actions_html}
  </div>
  <div class="pill {pill_cls}">{pill_txt}</div>
</div>'''


def newsletter_box(where="site"):
    """Signup form. Posts to Substack when NEWSLETTER_URL is set, else a mailto fallback."""
    if NEWSLETTER_URL:
        action = NEWSLETTER_URL.rstrip("/") + "/api/v1/free?nojs=true"
        attrs = f'action="{e(action)}" method="post" target="_blank"'
    else:
        attrs = (f'action="mailto:{NEWSLETTER_FALLBACK_EMAIL}?subject=Subscribe%20me%20to%20The%20Oil%20Report" '
                 'method="post" enctype="text/plain"')
    return f"""<section class="nl-box" id="newsletter-signup" aria-labelledby="nl-title-{where}">
  <div class="title" id="nl-title-{where}">The Oil Report: what NYC kitchens told us this week</div>
  <p>One short email a week: a restaurant we checked, one question to ask the kitchen, and a place to double-check. Every listing carries a label that says how we know, or that we do not know yet.</p>
  <p class="nl-fine">New: the free <a href="/free-guide/">eat-out cheat sheet</a> (one printable page).</p>
  <form class="nl-form" {attrs} onsubmit="if(window.gtag)gtag('event','newsletter_signup',{{location:'{where}'}})">
    <input type="email" name="email" required autocomplete="email" placeholder="you@email.com" aria-label="Email address">
    <button type="submit">Subscribe</button>
  </form>
  <p class="nl-fine">Free. No spam. Unsubscribe anytime. <a href="/newsletter/">See what you'll get</a></p>
</section>"""


NL_HOME = "Know before you book: what NYC kitchens told us this week. One free email."


def nl_label(path):
    if path.startswith("/chains/"):
        return "In New York? Get what the city's kitchens told us, once a week, free."
    if path.startswith("/restaurants/"):
        return "Kitchens change their oils. Get the new answers once a week, free."
    if path.startswith("/guides/") or path == "/free-guide/":
        return "We ask the kitchens for you. Get their answers once a week, free."
    return "We ask NYC kitchens what they cook in. Get the new answers once a week, free."


def top_signup(path):
    return ("""<form class="nl-top" action="https://seedoilfreenyc.substack.com/api/v1/free?nojs=true" method="post" target="_blank" onsubmit="if(window.gtag)gtag('event','newsletter_signup',{location:'top '+window.location.pathname})">
    <span class="nl-top-label">""" + e(nl_label(path)) + """</span>
    <input type="email" name="email" required autocomplete="email" placeholder="you@email.com" aria-label="Email address">
    <button type="submit">Subscribe</button>
  </form>""")


def explore_block():
    links = [("/what-oil/", "Look up a restaurant's oil"), ("/nyc/restaurants-we-asked/", "What restaurants told us"), ("/nyc/what-nyc-kitchens-told-us-january-2027/", "What kitchens told us, Jan 2027"), ("/nyc/fryer-oil-nyc-restaurants/", "What they fry in"),
             ("/nyc/restaurant-week-seed-oils/", "Restaurant Week 2027"), ("/nyc/verified-seed-oil-free-restaurants/", "Verified in person"),
             ("/nyc/manhattan/", "Manhattan restaurants"), ("/nyc/upper-east-side/", "Upper East Side"),
             ("/nyc/west-village/", "West Village"), ("/nyc/midtown/", "Midtown"),
             ("/nyc/brooklyn/", "Brooklyn restaurants"), ("/nyc/queens/", "Queens restaurants"), ("/nyc/staten-island/", "Staten Island"), ("/nyc/seed-oil-free-food-near-me/", "Seed oil free food near me"),
             ("/nyc/beef-tallow-restaurants/", "Beef tallow restaurants"), ("/nyc/tallow-and-duck-fat-fries/", "Beef tallow fries"),
             ("/nyc/steakhouses/", "Steakhouses"), ("/nyc/burgers/", "Burgers"), ("/nyc/pizza-and-italian/", "Pizza and Italian"),
             ("/nyc/mediterranean/", "Mediterranean and Greek"), ("/nyc/healthy-bowls/", "Healthy bowls"), ("/nyc/cafes-and-sweets/", "Cafes and bakeries"), ("/nyc/breakfast/", "Breakfast"),
             ("/nyc/asian/", "Asian restaurants"), ("/nyc/fried-chicken/", "Fried chicken"), ("/nyc/tacos-and-mexican/", "Tacos and Mexican"),
             ("/nyc/olive-oil-restaurants/", "Cooks with olive oil"), ("/nyc/avocado-oil-restaurants/", "Cooks with avocado oil"),
             ("/nyc/zero-acre-cultured-oil-restaurants/", "Zero Acre and cultured oil"),
             ("/guides/is-it-a-seed-oil/", "Which oils are seed oils?"),
             ("/chains/", "Chain restaurant guides"), ("/free-guide/", "Free eat-out cheat sheet"),
             ("/guides/what-are-seed-oils/", "What are seed oils?"),
             ("/guides/where-seed-oils-hide-in-restaurants/", "Where seed oils hide"),
             ("/guides/steakhouse-seed-oils/", "What to ask a steakhouse"), ("/nyc/restaurants-that-accommodate-seed-oil-allergy/", "Seed oil allergy: who can help"),
             ("/updates/", "New listings and corrections"), ("/newsletter/", "The Oil Report"), ("/for-restaurants/", "For restaurants"),
             ("/about/", "About"), ("/press/", "Press")]
    return '<section class="explore"><h2>Keep exploring</h2><p>' + "".join(f'<a href="{u}">{t}</a>' for u, t in links) + "</p></section>"


def crumbs(items):
    return {"@type": "BreadcrumbList", "itemListElement": [
        {"@type": "ListItem", "position": i + 1, "name": n, "item": SITE + p}
        for i, (n, p) in enumerate(items)]}


def faq_ld(qas):
    return {"@type": "FAQPage", "mainEntity": [
        {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in qas]}


def fit_title(t):
    """Keep <title> near 60 chars: drop the brand suffix when the title is long."""
    suf = " | SeedOilFree"
    if len(H.unescape(t)) > 62 and t.endswith(suf):
        t = t[:-len(suf)]
    return t


def fit_desc(d, limit=160):
    """Keep meta descriptions under ~160 chars, cutting at a sentence end if possible, else a word."""
    if len(H.unescape(d)) <= limit:
        return d
    cut = d[:limit]
    i = max(cut.rfind(". "), cut.rfind("? "), cut.rfind("! "))
    if i >= 80:
        return cut[:i + 1]
    return cut[:cut.rfind(" ")].rstrip(",;:-") + "…"


def page(path, title, desc, h1, intro, body, ld, crumb_items, extra_faq=None, extra_html="", nl=True):
    canon = SITE + path
    title, desc = fit_title(title), fit_desc(desc)
    graph = [crumbs(crumb_items)] + ld
    if extra_faq:
        graph.append(faq_ld(extra_faq))
    extra_block = f"\n  {extra_html}" if extra_html else ""
    faq_html = ""
    if extra_faq:
        faq_html = '<section class="info-section"><h2>Common questions</h2>' + "".join(
            f"<h3>{e(q)}</h3><p>{e(a)}</p>" for q, a in extra_faq) + "</section>"
    crumb_html = " › ".join(
        f'<a href="{p}">{e(n)}</a>' if i < len(crumb_items) - 1 else e(n) for i, (n, p) in enumerate(crumb_items))
    doc = f'''<!DOCTYPE html>
<html lang="en">
<head>
{GTAG}
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>{e(title)}</title>
<meta name="description" content="{e(desc)}">
<link rel="canonical" href="{canon}">
<meta name="robots" content="index, follow, max-image-preview:large">
<meta name="theme-color" content="#123524">
<link rel="icon" href="/favicon.svg" type="image/svg+xml">
<link rel="icon" href="/favicon-192.png" sizes="192x192" type="image/png">
<meta property="og:site_name" content="SeedOilFree">
<meta property="og:type" content="website">
<meta property="og:url" content="{canon}">
<meta property="og:title" content="{e(title)}">
<meta property="og:description" content="{e(desc)}">
<meta property="og:image" content="{SITE}/og-image.png">
<meta name="twitter:card" content="summary_large_image">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<script type="application/ld+json">{json.dumps({"@context": "https://schema.org", "@graph": graph}, ensure_ascii=False)}</script>
{FONTS}
<style>{CSS}</style>
<script defer src="/_vercel/insights/script.js"></script>
</head>
<body>
<div class="page">
  {HEADER}
  <main>
  <div class="hero">
  <p class="crumbs">{crumb_html}</p>
  <h1 class="page-title">{e(h1)}</h1>
  <p class="sub">{intro}</p>
  </div><!-- /hero -->
  {top_signup(path) if nl else ""}
  <div class="rows">
{body}
  </div>{extra_block}
  {faq_html}
  {newsletter_box("page") if nl else ""}
  {explore_block() if nl else ""}
  <section class="submit-box">
    <div class="title">Know a spot that's missing?</div>
    <p>Tell us the name, neighborhood, and what oil they cook with. We label every listing so you know whether we have verified it in person.</p>
    <a href="{FORM}" target="_blank">Verify or suggest a spot →</a>
  </section>
  <p><a href="/">← All seed oil free restaurants in NYC</a></p>
  </main>
</div>
<script defer src="/proactive.js"></script>
</body>
</html>
'''
    out = ROOT / path.strip("/") / "index.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    old = out.read_text(encoding="utf-8") if out.exists() else None
    out.write_text(keep_date(path, doc, old), encoding="utf-8")


def rest_ld(r):
    d = {"@type": "Restaurant", "name": r["name"], "url": SITE + url_for("restaurants", r["id"]),
         "description": r["note"], "address": {"@type": "PostalAddress", "addressLocality": r["hood"] or "New York",
                                              "addressRegion": "NY", "addressCountry": "US"}}
    street = re.search(r"\((\d+[^)]*)\)", r["loc"])
    if street and " and " not in street.group(1):
        d["address"]["streetAddress"] = street.group(1)
        d["address"]["addressLocality"] = {"brooklyn": "Brooklyn", "queens": "Queens", "staten-island": "Staten Island"}.get(r["area"], "New York")
    tel = re.search(r'href="tel:([+\d]+)"', r["actions"])
    if tel:
        d["telephone"] = tel.group(1)
    site = re.search(r'href="(https?://[^"]+)"[^>]*>Website<', r["actions"])
    same = ([H.unescape(site.group(1))] if site else []) + ([r["ig_url"]] if r["ig_url"] else [])
    if same:
        d["sameAs"] = same
    return d



# ---------- hub enrichment helpers (facts come only from the parsed listings) ----------
FAT_WORDS = [("tallow", "beef tallow"), ("butter", "butter"), ("ghee", "ghee"), ("olive", "olive oil"), ("evoo", "olive oil"),
             ("lard", "pork lard"), ("avocado", "avocado oil"), ("coconut", "coconut oil")]


def plural(n, one, many=None):
    return f"{n} {one if n == 1 else (many or one + 's')}"


def picks_table(label, top, area=True):
    """Comparison table of the seed-oil-free listings, best known first. Used by borough and neighborhood pages."""
    lab = lambda r: "Verified in person" if r["verified"] else "Confirmed by the restaurant" if r["confirmed"] else "Reported, not yet verified"
    cell = '<td style="padding:6px 8px 6px 0">'
    return ('<section class="info-section"><h2>Top ' + e(label) + ' picks by how well we know them</h2>'
            '<div style="overflow-x:auto"><table' + ('' if area else ' class="t3"') + ' style="width:100%;border-collapse:collapse;font-size:14px">'
            '<thead><tr><th align="left">Restaurant</th>' + ('<th align="left">Area</th>' if area else '') + '<th align="left">How we know</th><th align="left">Cooks in</th></tr></thead><tbody>'
            + "".join(f'<tr>{cell}<a href="{url_for("restaurants", r["id"])}">{e(r["name"])}</a></td>'
                      + (f'{cell}{e(r["hood"])}</td>' if area else "") + f'{cell}{e(lab(r))}</td><td style="padding:6px 0">{e(r["fat"])}</td></tr>' for r in top)
            + '</tbody></table></div><p style="font-size:13px">Kitchens change suppliers, so confirm with the restaurant before you go. '
              '<a href="/guides/questions-to-ask-restaurants/">Questions to ask</a> · <a href="/how-we-verify/">How we verify</a></p></section>')


def glance_html(items, where):
    place = "on this list" if where == "this list" else in_area(where)
    n = len(items)
    ver = sum(r["verified"] for r in items)
    clean = [r for r in items if r["status"] == "clean"]
    partial = [r for r in items if r["status"] == "partial" and not r["uses_seed_oil"] and not r["unknown"]]
    unk = [r for r in items if r["unknown"]]
    uses = [r for r in items if r["uses_seed_oil"]]
    hack = [r for r in items if r["status"] == "hack" and not r["uses_seed_oil"]]
    reported = [r for r in clean if not r["verified"]]
    unver = n - ver
    if ver == 0:
        parts = [f"{plural(n, 'listing')} {e(place)}, none verified in person by us yet."]
    else:
        parts = [f"Of the {plural(n, 'listing')} {e(place)}, {ver} {'was' if ver == 1 else 'were'} verified in person by us."]
    bits = []
    if clean:
        bits.append(f"{len(clean)} {'is' if len(clean) == 1 else 'are'} listed as cooking without seed oils")
    if partial:
        bits.append(f"{len(partial)} {'is' if len(partial) == 1 else 'are'} only partly seed-oil-free")
    if uses:
        bits.append(f"{len(uses)} told us or {'is' if len(uses) == 1 else 'are'} reported to use seed oil")
    if unk:
        bits.append(f"{len(unk)} {'is' if len(unk) == 1 else 'are'} unconfirmed")
    if hack:
        bits.append(f"{len(hack)} use{'s' if len(hack) == 1 else ''} seed oil but can be ordered around")
    if bits:
        parts.append("; ".join(bits).capitalize() + ".")
    if unver and ver:
        parts.append(f"{unver} other{'' if unver == 1 else 's'} {'is' if unver == 1 else 'are'} not yet verified in person; each listing says whether the restaurant told us or it comes from public sources.")
    elif unver:
        parts.append("Each listing says whether the restaurant told us directly or it comes from public sources.")
    found = []
    for label in dict.fromkeys(l for _, l in FAT_WORDS):
        keys = [k for k, l in FAT_WORDS if l == label]
        c = sum(1 for r in items if any(k in r["fat"].lower() for k in keys))
        if c:
            found.append((c, label))
    found.sort(key=lambda t: (-t[0], t[1]))
    if found:
        parts.append("Cooking fats named across these listings: " + ", ".join(f"{e(l)} ({plural(c, 'spot')})" for c, l in found) + ".")
    return ('<section class="info-section"><h2>At a glance</h2><p>' + " ".join(parts) + "</p></section>")


def labels_html():
    return ('<section class="info-section"><h2>What the labels mean</h2>'
            "<p><strong>CLEAN</strong>: cooks without seed oils. "
            "<strong>PARTIAL</strong>: some items or the fryer still use seed oil. "
            "<strong>HACK ONLY</strong>: uses seed oils, but you can order around them. "
            "<strong>CONFIRMED</strong>: the restaurant told us directly by phone or email, but we have not visited. "
            "<strong>REPORTED</strong>: listed as seed-oil-free by public sources, not yet verified in person. "
            "Kitchens change suppliers, so confirm with the restaurant before you go. <a href=\"/how-we-verify/\">How we verify</a></p></section>")


def nearby_html(h, b):
    sib = [(x, v) for x, v in sorted(hood_pages.items()) if x != h and hood_borough[x] == b]
    out = []
    if sib:
        out.append('<p class="navlinks">' + "".join(
            f'<a href="/nyc/{slugify(x)}/">{e(x)} ({len(v)})</a>' for x, v in sib) + "</p>")
    others = [r for r in by_borough[b] if r["hood"] != h and r["verified"]][:6]
    if others:
        out.append("<p>Other verified spots in " + e(BOROUGHS[b]) + ": " + ", ".join(
            f'<a href="{url_for("restaurants", r["id"])}">{e(r["name"])}</a> ({e(r["hood"])})' for r in others) + ".</p>")
    extra = {"Upper East Side": ("/nyc/upper-east-side-cafes-and-sweets/", "Upper East Side cafes and sweets"),
             "Midtown": ("/nyc/midtown-steakhouses/", "What Midtown steakhouses told us")}.get(h)
    if extra:
        out.append(f'<p><a href="{extra[0]}">{extra[1]}</a></p>')
    out.append(f'<p><a href="/nyc/{b}/">Seed oil free restaurants in {e(BOROUGHS[b])}</a> · <a href="/chains/">Chain ordering guides</a></p>')
    return '<section class="info-section"><h2>Keep exploring</h2>' + "".join(out) + "</section>"


urls = [("/", "1.0")]
n_hood = n_rest = n_chain = 0

# ---------- borough hubs ----------
for b, label in BOROUGHS.items():
    items = by_borough.get(b, [])
    if not items:
        continue
    ver = sum(r["verified"] for r in items)
    hoods = sorted({r["hood"] for r in items})
    links = "".join(
        f'<a href="/nyc/{slugify(h)}/">{e(h)}</a>' if h in hood_pages else f"<span>{e(h)}</span> " for h in hoods)
    path = f"/nyc/{b}/"
    mh_title = f"Seed Oil Free Restaurants in {label}, NYC ({len(items)} listing{chr(115) if len(items) != 1 else str()}) | SeedOilFree"
    mh_desc = f"{len(items)} {label} restaurants and what they cook in: {mix(items)}. By neighborhood." if len(items) > 1 else f"{items[0]['name']} is our first {label} listing: {mix(items)}. See what it cooks in and how we know."
    mh_intro = f"What {len(items)} {label} restaurants cook in: {mix(items)}. The cleanest are first." if len(items) > 1 else f"{items[0]['name']} is our first {label} listing: {mix(items)}. Know another? Tell us."
    mh_table = ""
    mh_faq = [(f"Are there seed oil free restaurants in {label}?",
               f"SeedOilFree covers {len(items)} restaurant{chr(115) if len(items) != 1 else str()} in {label}: {mix(items)}. Each listing shows its label and what the kitchen cooks in.")]
    mc = [r for r in items if r["status"] == "clean" and not r["uses_seed_oil"] and not r["unknown"]]
    if len(mc) >= 3:
        mv = [r for r in mc if r["verified"]]
        mh_hoods = sorted({r["hood"] for r in mc})
        mh_title = f"Seed Oil Free Restaurants in {label}: {len(mc)} Listed{f', {len(mv)} Verified' if mv else ''} | SeedOilFree"
        mh_desc = (f"{len(mc)} {label} restaurants listed as cooking without seed oils, {len(mv)} verified in person. Best first, with neighborhood, label and what each cooks in." if mv
                   else f"{len(mc)} {label} restaurants are listed as cooking without seed oils: {', '.join(r['name'] for r in mc)}. See what each cooks in and how we know.")
        mh_intro = (f"Yes. SeedOilFree lists {len(mc)} {label} restaurants as cooking without seed oils, and we verified {len(mv)} of them in person "
                    f"({', '.join(r['name'] for r in mv[:4])} and more). The rest are confirmed by the restaurant or reported by public sources, and each says which. "
                    f"All {len(items)} {label} listings: {mix(items)}.") if mv else (
                    f"SeedOilFree lists {len(mc)} {label} restaurants as cooking without seed oils: {', '.join(r['name'] for r in mc)}. "
                    f"We have not verified {'any' if len(mc) > 2 else 'either'} of them in person yet, so ask the kitchen before you go. All {len(items)} {label} listings: {mix(items)}.")
        top = sorted(mc, key=rank)[:10]
        mh_table = picks_table(label, top)
        mh_faq = [(f"What are the best seed oil free restaurants in {label}?",
                   f"The ones we know best are the {len(mv)} verified in person: " + ", ".join(r["name"] for r in mv) + ". Each listing says what the kitchen cooks in." if mv
                   else f"Listed as cooking without seed oils: " + "; ".join(f"{r['name']} in {r['hood']} ({r['fat']})" for r in mc) + ". These are reported, not yet verified in person."),
                  (f"Which {label} neighborhoods have seed oil free restaurants?",
                   f"Listed as cooking without seed oils in: " + ", ".join(mh_hoods) + "."),
                  (f"Are all {label} restaurants on this page seed oil free?",
                   (f"No. {mix(items)}. Partial, unconfirmed and seed-oil-using listings are labeled as such and ranked below the clean ones." if len(mc) < len(items)
                    else f"All {len(items)} are listed that way, but none is verified in person yet, and sauces and other items can differ. Ask the kitchen."))]
    page(path,
         mh_title,
         mh_desc,
         f"Seed Oil Free Restaurants in {label}",
         mh_intro,
         mh_table + "\n".join(card(r) for r in sorted(items, key=rank)),
         clean_list_ld(f"Seed oil free restaurants in {label}", items),
         [("Home", "/"), (label, path)],
         mh_faq,
         extra_html=glance_html(items, label) + labels_html() + '<section class="info-section"><h2>Neighborhoods</h2><p class="navlinks">' + links + '</p></section>')
    urls.append((path, "0.8"))

# ---------- neighborhood pages ----------
def told_us(r):
    return bool(r["confirmed"] or re.search(r"confirmed with the restaurant", r["loc"], re.I) or re.search(r"told (to )?us", r["fat"], re.I))


FRY = re.compile(r"fryer|fried|fries", re.I)


def hood_fryers(h, items):
    """What the fryers run on, only from listings that say so in their own fat line."""
    named = [r for r in sorted(items, key=rank) if FRY.search(r["fat"]) and not re.search(r"not known", r["fat"], re.I)]
    if len(named) < 3:
        return ""
    return (f'<section class="info-section"><h2>What {e(h)} fryers run on</h2><p>The fryer is where a kitchen that cooks in olive oil can still switch to seed oil. '
            f'These are the {e(h)} listings that mention the fryer or fried food:</p><ul>'
            + "".join(f'<li><a href="{url_for("restaurants", r["id"])}">{e(r["name"])}</a>: {e(r["fat"])}{" (checked in person)" if r["verified"] else " (from the restaurant)" if told_us(r) and not re.search(r"confirmed by|told to us", r["fat"], re.I) else "" if re.search(r"reported|per the menu|confirmed by|told to us", r["fat"], re.I) else " (reported)"}</li>' for r in named)
            + '</ul><p><a href="/nyc/fryer-oil-nyc-restaurants/">Fryer oil across NYC</a></p></section>')


HOOD_EXTRA = {
    "Greenwich Village": (
        '<section class="info-section"><h2>Where to eat in the Village, street by street</h2>'
        '<p><strong>Around Washington Square and NYU.</strong> <a href="/restaurants/springbone-kitchen/">Springbone Kitchen</a> on West 3rd Street is the one we checked in person. '
        '<a href="/restaurants/spring-cafe-aspen/">Spring Cafe Aspen</a> is on West 4th Street and <a href="/restaurants/blue-hill/">Blue Hill</a> is on Washington Place; both are reported, not confirmed.</p>'
        '<p><strong>Bleecker and MacDougal Streets.</strong> <a href="/restaurants/the-pizza-box/">The Pizza Box</a> told us by email there are no seed oils in its pizzas or salads. '
        '<a href="/restaurants/gyro-city/">Gyro City</a> is reported to fry in beef tallow, but its aioli, pita and grill are not stated.</p>'
        '<p><strong>University Place and Broadway.</strong> <a href="/restaurants/santo-taco/">Santo Taco</a> and <a href="/restaurants/leons/">Leon\'s</a> are reported as cooking without seed oils. We have not confirmed either one.</p>'
        '<p>Heading west of Sixth Avenue? See the <a href="/nyc/west-village/">West Village list</a>. NoHo is next door to the east, and so far both places we cover there, '
        '<a href="/restaurants/lafayette/">Lafayette</a> and <a href="/restaurants/bubs-bakery/">Bub\'s Bakery</a>, are reported to use seed oil.</p></section>'),
}

for h, items in sorted(hood_pages.items()):
    ver = sum(r["verified"] for r in items)
    hc = sum(1 for r in items if r["status"] == "clean")
    b = hood_borough[h]
    path = f"/nyc/{slugify(h)}/"
    hcl = [r for r in sorted(items, key=rank) if r["status"] == "clean"]
    hv = [r for r in hcl if r["verified"]]
    ho = [r for r in sorted(items, key=rank) if r["status"] != "clean"]
    h_names = ", ".join(r["name"] for r in hcl[:4]) + (" and more" if hc > 4 else "")
    h_intro = (f"{hc} restaurants {in_area(h)} are listed as cooking without seed oils: {h_names}. "
               + (f"We verified {len(hv)} in person. " if hv else "None is verified in person yet, so ask the kitchen. ")
               + (f"{len(ho)} more {'is' if len(ho) == 1 else 'are'} partial, unconfirmed or use seed oil, and each says which. " if ho else "")
               + f"Page updated {TODAY}.") if hc >= 3 else f"What {len(items)} {h} restaurants cook in: {mix(items)}. {'The cleanest are first. ' if hc else ''}Page updated {TODAY}."
    h_desc = f"{h_names}: {hc} {h} restaurants listed as cooking without seed oils{f', {ver} verified in person' if ver else ''}. See what each cooks in."
    h_faq = [(f"Which restaurants {in_area(h)} did you verify in person?", ", ".join(r["name"] for r in hv) + ". The others are confirmed by the restaurant or reported, and each says which.")] if hc >= 3 and hv else []
    if hc >= 3 and ho:
        h_faq.append((f"Which places {in_area(h)} are not listed as seed-oil-free?", "; ".join(f"{r['name']}: {r['fat']}" for r in ho) + "."))
    page(path,
         f"Seed Oil Free Restaurants {in_area(h)}: {hc} Listed" if hc >= 3 and len(f"Seed Oil Free Restaurants {in_area(h)}: {hc} Listed, {ver} Verified") > 62 else f"Seed Oil Free Restaurants {in_area(h)}: {hc} Listed{f', {ver} Verified' if ver else ''} | SeedOilFree" if hc >= 3 else f"Seed Oil Free Restaurants {in_area(h)}, NYC | SeedOilFree" if hc else f"What {h} Restaurants Cook In | SeedOilFree",
         h_desc if hc >= 3 else f"What {len(items)} {h} restaurants cook in: {mix(items)}.",
         f"Seed Oil Free Restaurants {in_area(h)}" if hc else f"What {h} Restaurants Cook In",
         h_intro,
         (picks_table(h, hcl, area=False) if hc >= 3 else "") + "\n".join(card(r) for r in sorted(items, key=rank)),
         clean_list_ld(f"Seed oil free restaurants {in_area(h)}", items),
         [("Home", "/"), (BOROUGHS[b], f"/nyc/{b}/"), (h, path)],
         [(f"What are the best seed oil free restaurants {in_area(h)}?" if hc else f"Are there seed oil free restaurants {in_area(h)}?",
           (("Listed as cooking without seed oils " + in_area(h) + ": " + ", ".join(r["name"] for r in sorted(items, key=rank) if r["status"] == "clean") + ". ") if any(r["status"] == "clean" for r in items) else f"None that we list yet. ") + f"In total we cover {len(items)} there: {mix(items)}.")] + h_faq,
         extra_html=HOOD_EXTRA.get(h, "") + hood_fryers(h, items) + glance_html(items, h) + labels_html() + nearby_html(h, b))
    urls.append((path, "0.8"))
    n_hood += 1

# ---------- topic lists (used by the restaurant pages for links, and by the topic pages further down) ----------
CATEGORIES = [
    ("steakhouses", "Steakhouses", "steakhouse",
     ["4-charles-prime-rib", "cote-korean-steakhouse", "wolfgangs-steakhouse-park-ave", "hawksmoor-nyc"]),
    ("burgers", "Burgers", "burger spot",
     ["burgerhead", "smasha", "creamline", "springy-burgers", "the-buttery", "nadc-burger", "pubkey", "7th-street-burger", "au-cheval", "smash-restrobar", "smash-daddies", "minetta-tavern", "burger-village"]),
    ("tallow-and-duck-fat-fries", "Beef Tallow and Duck Fat Fries", "beef tallow or duck fat fries spot",
     ["burgerhead", "springy-burgers", "smasha", "dynamo-room", "raouls", "berks-bar", "balthazar", "au-cheval", "gyro-city", "bobwhite-counter", "beef-fat-fry-guys"]),
    ("pizza-and-italian", "Pizza and Italian", "pizza or Italian restaurant",
     ["ecce", "lucali", "juliana-s", "daddies", "lil-frankie-s", "hearth", "savo", "malaparte", "fermento-pizza", "the-pizza-box", "travelers-poets-and-friends", "bar-pitti", "una-pizza-napoletana", "lindustrie-pizzeria", "upside-pizza", "f-and-f-pizzeria", "nolita-pizza", "two-boots", "albas-pizza-and-restaurant", "jax-pizza-joint", "supper", "frank", "don-angie", "rafele", "roscioli", "song-e-napule", "patsys-pizzeria"]),
    ("mediterranean", "Mediterranean and Greek", "Mediterranean or Greek restaurant",
     ["frena", "motek", "loi-estiatorio", "king-souvlaki", "greca", "oresh", "kikis", "village-taverna", "shuka", "shukette", "estiatorio-milos", "tziki", "basta-middle-eastern-grill", "molyvos"]),
    ("healthy-bowls", "Healthy Bowls", "healthy bowl spot",
     ["blue-park-kitchen", "matter", "rooted", "springbone-kitchen", "impact-kitchen", "isle-of-us", "daily-sprouts-cafe", "fuel-fever", "spring-cafe-aspen", "the-protein-shop", "pura-vida-nolita", "metro-marche", "soma-salads", "locanut", "thisbowl"]),
    ("cafes-and-sweets", "Cafes and Bakeries", "cafe, bakery or sweets shop",
     ["goodsugar", "crema-gourmet", "isle-of-us", "daily-sprouts-cafe", "pi-bakerie", "sunday-morning", "francesco-soho", "ground-support-cafe", "agavi-juice-bar", "oldays", "the-love-bakery", "crispy-heaven-bakery", "pause-cafe", "sixteen-mill-bakeshop", "black-seed-bagels"]),
    ("breakfast", "Breakfast", "breakfast spot",
     ["isle-of-us", "motek", "daily-sprouts-cafe", "crema-gourmet", "pi-bakerie", "sunday-morning", "francesco-soho", "ground-support-cafe", "pura-vida-nolita",
      "crispy-heaven-bakery", "pause-cafe", "the-love-bakery", "black-seed-bagels", "sarabeths-central-park-south", "russ-and-daughters-cafe", "daily-provisions", "bubs-bakery"]),
    ("asian", "Asian Restaurants", "Asian restaurant",
     ["cote-korean-steakhouse", "glaze-teriyaki", "coqodaq", "win-son", "sushi-noz", "genesis-house", "sushi-noon", "meju", "wenwen", "dravida"]),
    ("fried-chicken", "Fried Chicken", "fried chicken spot",
     ["burgerhead", "creamline", "coqodaq", "popeyes-upper-east-side", "lucky-chix"]),
    ("tacos-and-mexican", "Tacos and Mexican Food", "taco or Mexican spot",
     ["santo-taco", "taqueria-ramirez", "oxomoco", "carnitas-ramirez"]),
]
# Written extras for topic pages. Every restaurant fact here repeats that restaurant's own listing; change both together.
CAT_EXTRA = {
    "breakfast": (
        '<section class="info-section"><h2>Where seed oil shows up at breakfast</h2>'
        '<p><strong>Eggs.</strong> Ask what goes on the griddle. <a href="/restaurants/daily-provisions/">Daily Provisions</a> is reported to fry its eggs in soybean oil.</p>'
        '<p><strong>Bagels and spreads.</strong> <a href="/restaurants/black-seed-bagels/">Black Seed</a> says the bagels it bakes are made with olive oil, but that does not cover the spreads. '
        '<a href="/restaurants/russ-and-daughters-cafe/">Russ &amp; Daughters Cafe</a> told us it uses canola in the fryers and olive and canola blends in many dishes.</p>'
        '<p><strong>Pastries and cookies.</strong> A bakery can use butter and still put oil in the dough. Most baked goods at <a href="/restaurants/bubs-bakery/">Bub\'s Bakery</a> are reported to list canola or safflower oil.</p>'
        '<p><strong>Potatoes.</strong> Home fries and hash browns often come out of the fryer, so ask about them separately.</p></section>'
        '<section class="info-section"><h2>What to ask when you order</h2><ul><li>"What do you cook the eggs in? Can you use butter instead?"</li>'
        '<li>"Is there any oil in the bread or the pastry?"</li><li>"Are the potatoes fried, and in what?"</li></ul>'
        '<p>We list these places for what they cook in. Check their morning hours and menu before you go. <a href="/guides/questions-to-ask-restaurants/">More questions to ask a restaurant</a></p></section>'),
}
# Pages about one cooking fat, filled from each listing's fat line. Only listings labeled seed-oil-free,
# plus any partial ids named here because the fat is what their fryer runs on.
# (slug, page heading, fat in a sentence, pattern, partial ids, extra paragraph)
FAT_PAGES = [
    ("olive-oil-restaurants", "Restaurants That Cook With Olive Oil in NYC", "olive oil", re.compile(r"olive oil|EVOO", re.I), [],
     '"Olive oil" on a menu can mean a blend. Ask whether the kitchen uses pure olive oil and whether the fryer uses something else. '
     '<a href="/restaurants/olio-e-piu/">Olio e Pi&ugrave;</a>, <a href="/restaurants/bar-pitti/">Bar Pitti</a> and <a href="/restaurants/wolfgangs-steakhouse-park-ave/">Wolfgang\'s</a> '
     'are not on this list: each is listed with olive oil in the kitchen and a seed oil or vegetable oil in the fryer.'),
    ("avocado-oil-restaurants", "Restaurants That Cook With Avocado Oil in NYC", "avocado oil", re.compile(r"avocado oil", re.I), [],
     'Avocado oil is pressed from the fruit, so most people who avoid seed oils are fine with it. Restaurants often use it next to other fats, so ask what the fryer and the dressings use. '
     'See <a href="/guides/is-it-a-seed-oil/">which cooking oils count as seed oils</a>.'),
    ("zero-acre-cultured-oil-restaurants", "Zero Acre and Cultured Oil Restaurants in NYC", "Zero Acre, cultured or fera fruit oil",
     re.compile(r"zero acre|cultured oil|fera fruit", re.I), ["coqodaq"],
     'These are newer fryer oils that some kitchens use in place of canola or soybean oil. Coqodaq told us its fryer uses a cultured oil derived from fera fruit oil, but a few of its dishes contain seed oil, so it is listed as partial. '
     '<a href="/chains/shake-shack/">Shake Shack</a> said in 2023 that it was testing Zero Acre oil at two NYC Shacks. We do not know whether that test is still running.'),
]
# Dated news about a fat: (sentence for the top of the page, [(question, answer)]). It never changes a listing's label.
FAT_NEWS = {
    "zero-acre-cultured-oil-restaurants": (
        '<strong>Zero Acre <a href="https://www.zeroacre.com/page/faq" target="_blank" rel="noopener">says</a> it stopped making and selling Cultured Oil in December 2026.</strong> '
        'A kitchen listed with it may still have some left or may have switched, so ask which oil it uses now. ',
        [("Is Zero Acre Cultured Oil discontinued?",
          "Yes. Zero Acre's FAQ says it discontinued Cultured Oil in December 2026 and no longer makes or sells it. The company now offers restaurants a different oil, Organic Fera fruit oil. "
          "We have not changed any restaurant's label because of this. Ask the kitchen which oil it uses now."),
         ("Is fera fruit oil the same as Cultured Oil?",
          "No. Zero Acre says they are two different oils. Cultured Oil was made by fermenting sugar from sugarcane, and Organic Fera fruit oil is pressed from the fruit of a palm tree.")]),
}


def fat_items(rx, extra):
    return [r for r in nyc if (r["status"] == "clean" and rx.search(r["fat"])) or r["id"] in extra]


bt_ids = ["4-charles-prime-rib", "daddies", "hearth", "burgerhead", "saffron-indian-cuisine", "massis", "smasha", "springy-burgers", "the-buttery",
          "pubkey", "dynamo-room", "balthazar", "popeyes-upper-east-side", "the-binc",
          "meju", "albas-pizza-and-restaurant", "jax-pizza-joint", "au-cheval", "lucky-chix", "gyro-city", "bobwhite-counter", "smash-restrobar", "biltong-bar", "beef-fat-fry-guys"]


def also_on(r):
    """Links from a restaurant to every topic page that lists it."""
    links = [(f"/nyc/{slug}/", "Beef tallow and duck fat fries in NYC" if slug == "tallow-and-duck-fat-fries" else f"{title} in NYC")
             for slug, title, _, ids in CATEGORIES if r["id"] in ids]
    if r["id"] in bt_ids:
        links.append(("/nyc/beef-tallow-restaurants/", "Beef tallow restaurants in NYC"))
    links += [(f"/nyc/{slug}/", h1) for slug, h1, _, rx, extra, _ in FAT_PAGES if r in fat_items(rx, extra)]
    if r["verified"]:
        links.append(("/nyc/verified-seed-oil-free-restaurants/", "Restaurants we verified in person"))
    if not links:
        return ""
    return ('<section class="info-section"><h2>See it next to similar places</h2><p class="navlinks">'
            + "".join(f'<a href="{u}">{e(t)}</a>' for u, t in links) + "</p></section>")


# ---------- restaurant pages ----------
SEED = re.compile(r"canola|soy|sunflower|vegetable oil|seed oils? used|grapeseed|corn oil|rapeseed|rice (bran )?oil|avoid (the )?fryer|seed oil in", re.I)
VERDICT = {"the-pizza-box": "For the pizzas and salads, yes."}  # confirmations that cover only part of the menu


def verdict(r):
    """Short answer to 'is it seed oil free?', built only from the listing's own label."""
    if r["id"] in VERDICT:
        return VERDICT[r["id"]]
    if r["unknown"]:
        return "We do not know yet."
    if r["uses_seed_oil"]:
        return "No, it uses seed oil." if told_us(r) or r["verified"] else "Reportedly no."
    if r["status"] != "clean":
        return "Not fully." if SEED.search(r["fat"] + " " + r["note"]) else "Only partly checked."
    if r["verified"]:
        return "Yes, verified in person."
    if r["confirmed"]:
        return "Yes, according to the restaurant."
    return "Reportedly yes."


def how_line(r):
    if r["verified"]:
        return "We checked this one in person."
    if told_us(r):
        return "That comes from the restaurant itself. We have not visited."
    return "We have not confirmed this with the restaurant yet."


MON = r"(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.? (?:\d{1,2}, )?20\d\d"


def evidence(r):
    """Where a listing's answer came from and when, read only from the listing's own words. No date on record means no date shown."""
    loc, note = r["loc"], r["note"]
    when = None
    if r["verified"]:
        src_txt = "Checked in person by SeedOilFree"
        m = re.search(rf"verified in person \(({MON})\)", note, re.I)
        when = m and m.group(1)
    elif told_us(r):
        how = ("email" if re.search(r"by email|email reply|\(email", note + " " + r["fat"], re.I) else "phone" if re.search(r"by phone", note + " " + r["fat"], re.I)
               else "a diner who asked in person" if re.search(r"told a diner", note, re.I) else "")
        src_txt = "The restaurant told a diner in person" if how.startswith("a diner") else "The restaurant itself" + (f", by {how}" if how else "")
        m = re.search(rf"(?:by email|told us|email)[^.]{{0,12}}?({MON})", note, re.I) or re.search(rf"({MON})", loc)
        when = m and m.group(1)
    elif r["unknown"]:
        src_txt = "No clear answer yet"
    else:
        src_txt = "Reported. We have not confirmed it with the restaurant"
        m = re.search(rf"(?:updated|reported)[^·]*?({MON})", loc, re.I)
        when = m and m.group(1)
    return src_txt, when or ""


PROOF_DIR = Path(__file__).resolve().parent / "assets" / "proof"


def proof_photos(r):
    """Photos from our own visits. Save one as assets/proof/<listing id>_YYYY-MM-DD.jpg (add _2, _3 for more) and it shows here with its date."""
    out = []
    for f in sorted(x.name for x in PROOF_DIR.glob("*")):
        m = re.fullmatch(rf"{re.escape(r['id'])}_(\d{{4}})-(\d\d)-(\d\d)(?:_\d+)?\.(?:jpe?g|png|webp)", f)
        if m:
            out.append((f, datetime(int(m[1]), int(m[2]), int(m[3])).strftime("%b %-d, %Y")))
    return out


def photos_html(r):
    shots = proof_photos(r)
    if not shots:
        return ""
    return '<section class="info-section"><h2>Photos from our visit</h2>' + "".join(
        f'<figure style="margin:0 0 12px"><img src="/assets/proof/{f}" alt="{e(r["name"])}, photographed by SeedOilFree on {d}" loading="lazy" style="width:100%;max-width:560px;height:auto;border-radius:12px">'
        f'<figcaption style="font-size:13px">Taken by us on {d}</figcaption></figure>' for f, d in shots) + "</section>"


def evidence_html(r):
    src_txt, when = evidence(r)
    rows_ = [("Oil on record", r["fat"]), ("Who says so", src_txt)] + ([("When", when)] if when else []) + [
        ("Seen in person by us", "Yes" if r["verified"] else "Not yet")]
    return ('<section class="info-section"><h2>How we know</h2><table style="width:100%;border-collapse:collapse;font-size:14px"><tbody>'
            + "".join(f'<tr><th align="left" scope="row" style="padding:6px 12px 6px 0;vertical-align:top;white-space:nowrap">{e(k)}</th><td style="padding:6px 0">{e(v)}</td></tr>' for k, v in rows_)
            + f'</tbody></table><p style="font-size:13px">Heard something different at {e(r["name"])}? <a href="{FORM}" target="_blank" rel="noopener">Tell us what they said</a> and we will check it. '
              '<a href="/what-oil/">Look up another restaurant</a></p></section>')


def next_picks(r):
    pool = sorted((x for x in by_hood[r["hood"]] if x["id"] != r["id"] and x["status"] == "clean"), key=rank)[:4]
    where = r["hood"]
    if len(pool) < 2:
        where = BOROUGHS.get(r["area"], "NYC")
        pool = sorted((x for x in by_borough[r["area"]] if x["id"] != r["id"] and x["status"] == "clean"), key=rank)[:4]
    if not pool:
        return ""
    lab = lambda x: "verified in person" if x["verified"] else "confirmed by the restaurant" if x["confirmed"] else "reported"
    more = f'<p><a href="/nyc/{slugify(r["hood"])}/">All {e(r["hood"])} listings</a></p>' if r["hood"] in hood_pages else ""
    return (f'<section class="info-section"><h2>Listed as cooking without seed oils {e(in_area(where))}</h2>' + "".join(
        f'<p><a href="{url_for("restaurants", x["id"])}">{e(x["name"])}</a>: {e(re.sub(r" *[(](reported|confirmed[^)]*)[)]$", "", x["fat"]))} ({lab(x)})</p>' for x in pool) + more + "</section>")


for r in nyc:
    b = r["area"]
    path = url_for("restaurants", r["id"])
    if r["verified"]:
        status_line = "Verified in person by SeedOilFree."
    elif r["confirmed"]:
        status_line = "Confirmed seed-oil-free directly with the restaurant by SeedOilFree, not yet verified in person."
    elif r["status"] != "clean":
        status_line = "Not yet verified in person. See the listing note for what is known."
    else:
        status_line = "Reported as seed-oil-free but not yet verified in person."
    body = card(r, link=False) + evidence_html(r) + photos_html(r) + next_picks(r) + also_on(r)
    hood_crumb = [(r["hood"], f'/nyc/{slugify(r["hood"])}/')] if r["hood"] in hood_pages else []
    page(path,
         (lambda a, b: a + b if len(a + b) <= 62 else a)(f"Is {r['name']} Seed Oil Free?", f" {'What It Fries In' if re.search('fr(y|ies)', r['fat'], re.I) else 'What It Cooks In'}"),
         (lambda a, b: a + b if len(a + b) <= 160 else a)(f"{verdict(r)} {r['name']}, {r['hood']}, NYC: {r['fat'].rstrip('.')}.", f" {how_line(r)}"),
         f"Is {r['name']} Seed Oil Free?",
         f"<strong>{e(verdict(r))}</strong> On record for {e(r['name'])} in {e(r['hood'])}: {e(r['fat'].rstrip('.'))}. {e(how_line(r))}",
         body,
         [rest_ld(r)],
         [("Home", "/"), (BOROUGHS.get(b, "NYC"), f"/nyc/{b}/")] + hood_crumb + [(r["name"], path)],
         [(f"What oil does {r['name']} cook with?", f"{r['fat']}. {status_line}"),
          (f"Is {r['name']} seed oil free?", f"{verdict(r)} {r['note']}")]
         # a question people really search for this one place (Search Console, #42)
         + ([(f"Does {r['name']} use peanut oil?", f"Our listing for {r['name']} does not mention peanut oil. The oil on record is: {r['fat']}. {status_line}")]
            if r["id"] == "7th-street-burger" else []))
    urls.append((path, "0.6"))
    n_rest += 1

# ---------- chain pages ----------
# (group name, matching NYC topic page, its link text, chain ids)
CHAIN_GROUPS = [
    ("Burger chains", "/nyc/burgers/", "NYC burger spots", ["elevation-burger", "steak-n-shake", "hopdoddy-burger-bar", "culver-s", "five-guys", "shake-shack", "in-n-out", "mcdonalds"]),
    ("Bowls, salads and burritos", "/nyc/healthy-bowls/", "NYC bowl and salad spots", ["true-food-kitchen", "sweetgreen", "crisp-green", "corelife-eatery", "chipotle", "cava", "dig", "naya"]),
    ("Chicken and wings", "/nyc/fryer-oil-nyc-restaurants/", "What NYC restaurants fry in", ["popeyes", "el-pollo-loco", "buffalo-wild-wings", "chick-fil-a"]),
    ("Steakhouse chains", "/nyc/steakhouses/", "NYC steakhouses", ["texas-roadhouse", "outback-steakhouse"]),
    ("Pizza, subs and donuts", "/nyc/pizza-and-italian/", "NYC pizza and Italian spots", ["blaze-pizza", "penn-station-east-coast-subs", "jersey-mikes", "dunkin-krispy-kreme"]),
]
chain_by_id = {r["id"]: r for r in chains}
_grouped = [i for g in CHAIN_GROUPS for i in g[3]]
assert sorted(_grouped) == sorted(chain_by_id), "put every chain in exactly one CHAIN_GROUPS entry"
CH_LABEL = {"clean": "Listed as seed-oil-free", "partial": "Partial", "hack": "Order-around only"}


def chain_oil(r):
    """The oil on record without its source link, for one-line answers."""
    return r["fat"].split(". Source:")[0].rstrip(".")


CHAIN_VERDICT = {"cava": "No, it blends sunflower oil into many recipes.",
                 "naya": "No, it uses canola oil in most recipes."}  # we cannot yet say which items avoid it


def chain_verdict(r):
    if r["id"] in CHAIN_VERDICT:
        return CHAIN_VERDICT[r["id"]]
    if "unconfirmed" in r["fat"].lower():
        return "Not confirmed."
    if r["status"] == "clean":
        return "Yes, verified in person." if r["verified"] else "Reportedly yes."
    if r["status"] == "hack" and not SEED.search(r["fat"]):  # peanut or palm: the label stands, the oil speaks for itself
        return "Listed as order-around only."
    return "Only partly." if r["status"] == "partial" else "Not fully, but you can order around it."


CHAIN_USES = {"cava": "Yes, it blends sunflower oil into many recipes.", "naya": "Yes, canola oil in most recipes.",
              "five-guys": "It fries in peanut oil, which some people count as a seed oil.",
              "penn-station-east-coast-subs": "It fries in a peanut oil blend, which some people count as a seed oil.",
              "dunkin-krispy-kreme": "The fryers usually run palm shortening, which is not a seed oil."}


def chain_uses(r):
    """Short answer to 'does it use seed oils?', the way people search (Search Console, Dec 2026)."""
    if r["id"] in CHAIN_USES:
        return CHAIN_USES[r["id"]]
    if "unconfirmed" in r["fat"].lower():
        return "Not confirmed."
    if r["status"] == "clean":
        return "No, verified in person." if r["verified"] else "Reportedly no."
    if r["status"] == "partial":
        return "Yes, for part of the menu." if re.search(r"seed.oil", r["fat"] + r["note"], re.I) else "Not in the items on record, but the rest of the menu is unchecked."
    return "Yes, but you can order around it." if SEED.search(r["fat"]) else "Listed as order-around only."


def chain_related(r):
    gname, nyc_url, nyc_text, ids = next(g for g in CHAIN_GROUPS if r["id"] in g[3])
    same = [chain_by_id[i] for i in ids if i != r["id"]]
    clean = [x for x in chains if x["status"] == "clean" and x["id"] != r["id"] and x not in same]
    li = lambda x: f'<li><a href="{url_for("chains", x["id"])}">{e(x["name"])}</a> ({e(CH_LABEL[x["status"]].lower())}): {e(chain_oil(x))}</li>'
    out = f'<section class="info-section"><h2>How it compares: {e(gname.lower())}</h2><ul>{"".join(map(li, same))}</ul></section>'
    if clean:
        out += f'<section class="info-section"><h2>Chains listed as seed-oil-free</h2><ul>{"".join(map(li, clean))}</ul></section>'
    local = '<a href="/restaurants/popeyes-upper-east-side/">What the Upper East Side Popeyes told us</a> ' if r["id"] == "popeyes" else ""
    return out + (f'<section class="info-section"><h2>Eating in New York?</h2><p class="navlinks">{local}<a href="{nyc_url}">{e(nyc_text)}</a> '
                  '<a href="/nyc/no-seed-oil-restaurants/">No seed oil restaurants in NYC</a> <a href="/chains/">All chain restaurant guides</a></p></section>')


for r in chains:
    path = url_for("chains", r["id"])
    oil = chain_oil(r)
    page(path,
         (lambda a, b: a + b if len(a + b) <= 62 else a)(f"Does {r['name']} Use Seed Oils?", " What It Cooks In"),
         f"{chain_uses(r)} {r['name']}: {oil}. {r['note']}",
         f"Does {r['name']} Use Seed Oils?",
         f"<strong>{e(chain_uses(r))}</strong> Oil on record for {e(r['name'])}: {e(oil)}. Ingredients and practices change by location, so confirm with your store.",
         card(r, link=False) + chain_related(r),
         [{"@type": "Article", "headline": f"Does {r['name']} use seed oils?", "dateModified": TODAY,
           "author": {"@type": "Organization", "name": "SeedOilFree", "url": SITE + "/"}, "mainEntityOfPage": SITE + path}],
         [("Home", "/"), ("Chains", "/chains/"), (r["name"], path)],
         [(f"Is {r['name']} seed oil free?", f"{chain_verdict(r)} Oil on record: {oil}."),
          (f"What oil does {r['name']} use?", f"{oil}."),
          (f"How do I order seed oil free at {r['name']}?" if r["status"] != "clean" else f"Is everything at {r['name']} seed oil free?", r["note"])])
    urls.append((path, "0.7"))
    n_chain += 1

ch_sorted = sorted(chains, key=lambda r: (r["status"] != "clean", r["status"], r["name"]))
ch_clean = [r for r in chains if r["status"] == "clean" and not r["uses_seed_oil"]]
ch_ver = [r for r in chains if r["verified"]]
ch_part = [r for r in chains if r["status"] == "partial" and not r["uses_seed_oil"]]
ch_hack = [r for r in chains if r["status"] == "hack"]
names = lambda L: ", ".join(r["name"] for r in L)
ch_tallow = [r for r in chains if "tallow" in r["fat"].lower()]
ch_groups = "".join(f'<section class="info-section"><h2>{e(g)}</h2><ul>' + "".join(
    f'<li><a href="{url_for("chains", i)}">{e(chain_by_id[i]["name"])}</a>: {e(chain_verdict(chain_by_id[i]))} {e(chain_oil(chain_by_id[i]))}</li>' for i in ids) + "</ul></section>"
    for g, _, _, ids in CHAIN_GROUPS)
ch_table = ('<section class="info-section"><h2>Chain comparison</h2><div style="overflow-x:auto"><table class="t3" style="width:100%;border-collapse:collapse;font-size:14px">'
            '<thead><tr><th align="left">Chain</th><th align="left">Status</th><th align="left">Oil on record</th></tr></thead><tbody>'
            + "".join(f'<tr><td style="padding:6px 8px 6px 0"><a href="{url_for("chains", r["id"])}">{e(r["name"])}</a></td>'
                      f'<td style="padding:6px 8px 6px 0">{e(CH_LABEL[r["status"]] + (", verified in person" if r["verified"] else ""))}</td><td style="padding:6px 0">{e(r["fat"])}</td></tr>' for r in ch_sorted)
            + '</tbody></table></div><p style="font-size:13px">At chains marked verified in person, we visited and asked what they cook in. The other statuses come from public information and reports. Practices can vary by location, so ask your store.</p></section>')
page("/chains/",
     f"Seed Oil Free Fast Food and Chain Restaurants: {len(chains)} Compared",
     f"{names(ch_clean[:3])} and {len(ch_clean) - 3} more cook without seed oils. See who fries in beef tallow and what to order at {len(chains) - len(ch_clean)} other chains.",
     "Seed Oil Free Fast Food and Chain Restaurants",
     f"{len(ch_clean)} of the {len(chains)} chains we list are listed as cooking without seed oils: {e(names(ch_clean))}. {len(ch_part)} are partial and {len(ch_hack)} are order-around only. We visited {len(ch_ver)} and asked what they cook in; the rest come from public information.",
     ch_table + "\n".join(card(r) for r in ch_sorted),
     [{"@type": "ItemList", "name": "Chain restaurants listed as seed-oil-free", "itemListElement": [
         {"@type": "ListItem", "position": i + 1, "name": r["name"], "url": SITE + url_for("chains", r["id"])} for i, r in enumerate(ch_clean)]}],
     [("Home", "/"), ("Chains", "/chains/")],
     [("Which fast food and restaurant chains cook with beef tallow?",
       "Our listings name tallow at " + "; ".join(f"{r['name']}: {chain_oil(r)}" for r in ch_tallow) + ". These are partial listings, so check the rest of the menu."),
      ("What fast food and chain restaurants don't use seed oils?",
       f"Listed as cooking without seed oils: {names(ch_clean)}. Practices can vary by location, so confirm with your store."),
      ("Which chains cook their fries without seed oils?",
       "Our listings name the fries at " + "; ".join(f"{r['name']}: {chain_oil(r)}" for r in chains if "fries" in r["fat"].lower() and re.search("tallow|olive", r["fat"], re.I) and not SEED.search(r["fat"])) + ". Ask your store, because fryer oil can change by location."),
      ("Which chains are only partly seed-oil-free?",
       (f"{names(ch_part)}. " if ch_part else "None are listed as partial right now. ") + "Check each guide for which items still use seed oil."),
      ("Which chains can I order around seed oils at?",
       (f"{names(ch_hack)}. " if ch_hack else "None right now. ") + "These use seed oils in some items, so each guide says what to order and what to skip.")],
     extra_html=ch_groups)
urls.append(("/chains/", "0.8"))


# ---------- how we verify (facts: existing site copy + live counts) ----------
n_ver = sum(r["verified"] for r in nyc)
n_told = sum(told_us(r) and not r["verified"] for r in nyc)
n_other = len(nyc) - n_ver - n_told
vp = "/how-we-verify/"
verify_body = f"""<section class="info-section"><h2>What the labels mean</h2>
<p><strong>Verified in person.</strong> SeedOilFree confirmed the listing in person. These carry a verified tag. Right now that is {n_ver} of {len(nyc)} NYC independent listings.</p>
<p><strong>CLEAN</strong> means the restaurant cooks without seed oils. <strong>PARTIAL</strong> means some items or the fryer still use seed oil. <strong>HACK ONLY</strong> means it uses seed oils, but you can order around them.</p>
<p><strong>CONFIRMED</strong> means the restaurant told us directly, by phone or email, that it cooks without seed oils. We have not visited yet, so it is not verified in person.</p>
<p><strong>REPORTED</strong> means the restaurant is listed as seed-oil-free by other sources but we have not confirmed it yet.</p></section>
<section class="info-section"><h2>Who each answer comes from</h2>
<p>Of our {len(nyc)} independent NYC listings:</p>
<ul><li><strong>{n_ver}</strong> were <a href="/nyc/verified-seed-oil-free-restaurants/">checked in person</a>.</li>
<li><strong>{n_told}</strong> rest on <a href="/nyc/restaurants-we-asked/">what the restaurant said</a> by email, by phone or face to face.</li>
<li><strong>{n_other}</strong> come from other directories, press coverage, reviews and social media posts, or are still unconfirmed. We have not checked these with the restaurant yet.</li></ul>
<p>We email and call kitchens to move listings out of that last group. Each restaurant page has a "How we know" box that says who gave the answer, and when if we have the date.</p></section>
<section class="info-section"><h2>Where unverified listings come from</h2>
<p>Reported listings come from other seed oil free directories, community posts, and press coverage. We show them because they can help you, and we label them so you know they are unconfirmed. Chain listings come from public databases and community reports unless they are marked verified in person, and they can change.</p></section>
<section class="info-section"><h2>Corrections and new listings</h2>
<p>Readers help keep the directory accurate. If a listing is wrong, or you know a spot we are missing, send it through the <a href="{FORM}" target="_blank" rel="noopener">restaurant submission form</a> with the restaurant name, neighborhood, and what oil it cooks with.</p></section>
<section class="info-section"><h2>Limits</h2>
<p>Kitchens change suppliers and fryer oils without notice, and a verified tag shows what we confirmed at the time. Confirm with the restaurant before you go, especially if you are avoiding seed oils for a medical reason.</p>
<p><a href="/nyc/manhattan/">Manhattan</a> · <a href="/nyc/brooklyn/">Brooklyn</a> · <a href="/nyc/queens/">Queens</a> · <a href="/chains/">Chain guides</a></p></section>"""
page(vp,
     "How SeedOilFree Verifies Restaurants | SeedOilFree",
     f"How SeedOilFree labels NYC restaurants: {n_ver} of {len(nyc)} independent listings verified in person, plus what REPORTED, CLEAN, PARTIAL and HACK ONLY mean.",
     "How SeedOilFree Verifies Restaurants",
     "Every listing shows how much we know about it. Here is what each label means and where the unverified ones come from.",
     "", [{"@type": "AboutPage", "name": "How SeedOilFree verifies restaurants", "url": SITE + vp}],
     [("Home", "/"), ("How we verify", vp)], extra_html=verify_body)
urls.append((vp, "0.5"))

# ---------- guides (evergreen explainers; no medical claims, no statistics) ----------
GUIDES = [
 ("what-are-seed-oils", "What Are Seed Oils? A Plain-English Guide for Eating Out",
  "Which oils people mean by 'seed oils', where they show up in restaurant kitchens, and how to ask about them without being awkward.",
  "What Are Seed Oils?",
  "A plain-English guide to the oils people mean by 'seed oils' and why restaurants are the hard place to avoid them.",
  """<section class="info-section"><h2>The short version</h2>
<p>When people say <strong>seed oils</strong>, they usually mean oils pressed from seeds and refined at scale: canola (rapeseed), soybean, sunflower, safflower, corn, cottonseed and grapeseed. Some lists add rice bran oil. These are the default fryer and sauté oils in a lot of commercial kitchens because they are inexpensive and stable at high heat.</p>
<p>People who avoid them usually cook with fats like beef tallow, butter, ghee, olive oil, avocado oil, coconut oil or lard instead. Whether to avoid seed oils is a personal choice, and the science is debated, so SeedOilFree does not make health claims. We help you find out what a kitchen actually uses.</p></section>
<section class="info-section"><h2>Why eating out is the hard part</h2>
<p>At home you read the label. At a restaurant the oil is rarely on the menu. The same kitchen may use one fat for the fryer, another for the flat top, and a third in dressings and sauces. A dish that sounds simple, like a steak, can be seared in one oil and finished in another.</p></section>
<section class="info-section"><h2>Why "vegetable oil" tells you little</h2>
<p>On a label or a kitchen's answer, "vegetable oil" is a generic term. It can be a single oil or a blend, and it is not a promise of any one ingredient. If a restaurant says it uses vegetable oil, ask which one.</p></section>
<section class="info-section"><h2>How SeedOilFree helps</h2>
<p>Every NYC listing is labeled by how much we know: <a href="/how-we-verify/">verified in person, confirmed with the restaurant, or reported</a>. Start with the <a href="/nyc/upper-east-side/">Upper East Side</a>, <a href="/nyc/west-village/">West Village</a> or <a href="/nyc/manhattan/">all of Manhattan</a>, and see the <a href="/guides/questions-to-ask-restaurants/">questions to ask</a> before you order.</p></section>""",
  [("What counts as a seed oil?", "People usually mean canola (rapeseed), soybean, sunflower, safflower, corn, cottonseed and grapeseed oil, and sometimes rice bran oil."),
   ("Is 'vegetable oil' a seed oil?", "It can be. 'Vegetable oil' is a generic label that may be a single oil or a blend, so ask the kitchen which oil it is."),
   ("What do people cook with instead?", "Common choices are beef tallow, butter, ghee, olive oil, avocado oil, coconut oil and lard."),
   ("Does SeedOilFree make health claims?", "No. Whether to avoid seed oils is a personal choice and the research is debated. We focus on labeling what each restaurant tells us or what we verify.")]),
 ("questions-to-ask-restaurants", "Questions to Ask Before You Order If You Avoid Seed Oils",
  "Seven questions to ask a restaurant about cooking oils, in the order that gets you a clear answer, plus how to word an email or DM.",
  "Questions to Ask a Restaurant About Cooking Oils",
  "Seven short questions that get a clear answer from a kitchen, and an easy way to word them.",
  """<section class="info-section"><h2>Ask these, in this order</h2>
<ol>
<li><strong>What do you cook with in the fryer?</strong> Fryers are where the most oil is used, and many kitchens use a single oil for everything fried.</li>
<li><strong>Is the fryer shared?</strong> Fries cooked in tallow can share a basket or oil with items cooked in something else.</li>
<li><strong>What do you sear or sauté with?</strong> Steaks, burgers and vegetables are often cooked on a flat top or in a pan with a different fat than the fryer.</li>
<li><strong>What is in the dressings, aioli and sauces?</strong> House sauces and mayo-based items are commonly made with a neutral oil.</li>
<li><strong>Is the olive oil 100% olive oil?</strong> Some "olive oil" is a blend. Ask whether it is pure olive oil, not a mix.</li>
<li><strong>What about the bread, buns and marinades?</strong> Oils can show up in dough, glazes and marinades.</li>
<li><strong>Can the kitchen cook my dish in butter or olive oil instead?</strong> Many will, and it is a normal request.</li>
</ol></section>
<section class="info-section"><h2>Copy and paste: email or DM</h2>
<p>Keep it short and friendly. One clear question usually gets a clear answer. Tap to copy, then paste it into an email or Instagram DM.</p>
<h3>Email (subject: <em>Cooking oil question</em>)</h3>
<blockquote id="ask-email" style="margin:8px 0;padding:12px 14px;border-left:3px solid var(--sage);background:var(--bg-alt);border-radius:8px">Hi!<br><br>I'm planning to come in and I avoid seed oils like canola and vegetable oil. Do you use either in the fryer, saut&eacute;, or generally with your dishes? Is the fryer shared?<br><br>Thanks so much!</blockquote>
<button type="button" class="copy-btn" data-target="ask-email" style="padding:8px 14px;border:1px solid var(--sage);background:var(--sage);color:#fff;border-radius:10px;font:inherit;font-weight:600;cursor:pointer">Copy email</button>
<h3 style="margin-top:20px">Instagram DM</h3>
<blockquote id="ask-dm" style="margin:8px 0;padding:12px 14px;border-left:3px solid var(--sage);background:var(--bg-alt);border-radius:8px">Hi! Quick question before I come in: do you cook with canola or vegetable oil in the fryer or with your dishes? Thank you!</blockquote>
<button type="button" class="copy-btn" data-target="ask-dm" style="padding:8px 14px;border:1px solid var(--sage);background:var(--sage);color:#fff;border-radius:10px;font:inherit;font-weight:600;cursor:pointer">Copy DM</button>
<script>document.querySelectorAll('.copy-btn').forEach(function(b){b.addEventListener('click',function(){var t=document.getElementById(b.dataset.target).innerText.trim();var o=b.textContent;function done(){b.textContent='Copied \u2713';setTimeout(function(){b.textContent=o},1800)}if(navigator.clipboard){navigator.clipboard.writeText(t).then(done,function(){})}if(window.gtag)gtag('event','copy_ask_script',{script:b.dataset.target})})})</script>
</section>
<section class="info-section"><h2>Heard back? Tell us.</h2>
<p>When a restaurant answers, reply to us with what they said and we will check it and add it to the directory with the date. We also email what we confirm each week in <a href="https://seedoilfreenyc.substack.com/subscribe">The Oil Report</a>, which is free.</p></section>
<section class="info-section"><h2>Remember that answers change</h2>
<p>Kitchens change suppliers and recipes. An answer is a snapshot, which is why we label <a href="/how-we-verify/">what we confirmed and when</a>. If you are avoiding an oil for a medical reason, confirm directly with the restaurant on the day.</p>
<p>New to this? Read <a href="/guides/what-are-seed-oils/">what seed oils are</a>, or see <a href="/guides/where-seed-oils-hide-in-restaurants/">where they hide</a>.</p></section>""",
  [("What is the best question to ask a restaurant about oils?", "Ask what they use in the fryer and for searing, whether the fryer is shared, and what is in the sauces and dressings."),
   ("Why ask about the fryer separately?", "Fryers use a lot of oil and are often shared between items, so the fryer oil can differ from what a dish is cooked in elsewhere in the kitchen."),
   ("Is it rude to ask a kitchen what oil they use?", "No. Short, friendly questions are common and many kitchens answer them directly."),
   ("Will the answer stay true?", "Not necessarily. Kitchens change suppliers and recipes, so confirm again if it matters to you.")]),
 ("where-seed-oils-hide-in-restaurants", "Where Seed Oils Hide in Restaurant Food",
  "The places seed oils commonly show up in restaurant cooking: fryers, flat tops, dressings, aioli, marinades, bread and 'olive oil' blends.",
  "Where Seed Oils Hide in Restaurant Food",
  "A dish can look simple and still involve several fats. These are the usual places to ask about.",
  """<section class="info-section"><h2>Common places to check</h2>
<ul>
<li><strong>Fryers.</strong> The default fry oil in many commercial kitchens is a neutral seed oil. Fries, wings, chicken and anything breaded are often cooked in it.</li>
<li><strong>Flat tops and sauté pans.</strong> Cooks often wipe a griddle or coat a pan with a neutral oil before searing, even when the menu highlights butter or olive oil.</li>
<li><strong>Dressings and aioli.</strong> House vinaigrettes and mayo-style sauces are frequently made with a neutral oil, sometimes mixed with olive oil.</li>
<li><strong>"Olive oil" blends.</strong> Ask whether a restaurant's olive oil is pure or a blend.</li>
<li><strong>Marinades and glazes.</strong> Oil is a common ingredient in marinades for meat and vegetables.</li>
<li><strong>Bread and buns.</strong> Some doughs and toppings contain oil.</li>
<li><strong>Pre-made sauces and sides.</strong> Items that arrive prepared from a supplier can list oils on the ingredient label even when the kitchen finishes them in butter.</li>
</ul></section>
<section class="info-section"><h2>What this means for ordering</h2>
<p>You do not have to avoid a place just because one item uses a seed oil. Our <a href="/how-we-verify/">CLEAN, PARTIAL and HACK ONLY labels</a> show when a restaurant cooks without seed oils, when part of the menu does not, and when you can order around them. See the <a href="/guides/questions-to-ask-restaurants/">questions to ask</a> for what to say.</p></section>""",
  [("Where do seed oils usually hide in restaurants?", "Most often in fryers, on flat tops and sauté pans, in dressings and aioli, in 'olive oil' blends, in marinades, and in bread and pre-made sauces."),
   ("Can a restaurant that uses butter or tallow still use a seed oil?", "Yes. A kitchen may fry in one fat, sear in another, and make sauces with a third, so ask about each."),
   ("What do PARTIAL and HACK ONLY mean on SeedOilFree?", "PARTIAL means some items or the fryer still use seed oil. HACK ONLY means the restaurant uses seed oils, but you can order around them.")]),
 ("steakhouse-seed-oils", "Do Steakhouses Cook With Seed Oils? What to Ask Before You Order",
  "A steak can be seared in butter, tallow, olive oil or a neutral seed oil. Here is what to ask a steakhouse about the sear, the sides and the sauces.",
  "Do Steakhouses Cook With Seed Oils?",
  "A steakhouse menu says little about cooking fat. These are the questions that get a clear answer.",
  """<section class="info-section"><h2>The steak is only part of the plate</h2>
<p>Steakhouses are a popular place to look for seed-oil-free food, but there is no single rule. Some finish steaks in butter or sear them in tallow. Others use a neutral oil on a hot flat top and add butter at the end. Both can be called "butter-basted" on a menu. The only reliable way to know is to ask.</p></section>
<section class="info-section"><h2>Four things to ask</h2>
<ol>
<li><strong>What is the steak seared in?</strong> Butter, tallow, olive oil or a neutral oil.</li>
<li><strong>What is in the fryer?</strong> Fries, onion rings and tempura-style sides are often fried in a different oil than the one used for steak.</li>
<li><strong>Is the fryer shared?</strong> If several items go in one fryer, ask what the oil is and whether it is the same for all of them.</li>
<li><strong>What is in the dressings, sauces and sides?</strong> Caesar dressing, b&eacute;arnaise, creamed spinach and house steak sauces can all be made with different fats.</li>
</ol></section>
<section class="info-section"><h2>Simple orders that make it easier</h2>
<p>Ask for the steak cooked in butter if the kitchen can do that, and choose sides that are baked, steamed or roasted rather than fried. Oil and vinegar on the side is easier to check than a house dressing. Kitchens can say no, and an honest "we use canola" is useful information too.</p>
<p>Not sure how to word it? Copy the scripts in our <a href="/guides/questions-to-ask-restaurants/">questions to ask guide</a>, or browse <a href="/nyc/manhattan/">Manhattan listings</a> and see <a href="/how-we-verify/">how we label what we know</a>.</p></section>
<section class="info-section"><h2>Answers change</h2>
<p>Kitchens switch suppliers and recipes, and one location of a group can differ from another. If you avoid an oil for a medical reason, confirm directly with the restaurant on the day.</p></section>""",
  [("Do steakhouses use seed oils?", "Some do and some do not. The sear, the fryer, the dressings and the sides can each use a different fat, so ask about each one."),
   ("Is a butter-basted steak seed oil free?", "Not always. A steak can be seared in a neutral oil and finished with butter, so ask what it is seared in."),
   ("What should I order at a steakhouse to avoid seed oils?", "Ask for the steak cooked in butter if possible, choose baked, steamed or roasted sides, and ask what is in the fryer and sauces."),
   ("Is the fryer at a steakhouse shared?", "It often is. Ask what oil is in the fryer and which items share it.")]),
 ("is-it-a-seed-oil", "Is It a Seed Oil? Avocado, Peanut, Palm, Rice Bran and More",
  "Which cooking oils are seed oils and which are not: canola, soybean, peanut, sesame, rice bran, palm, coconut, avocado and olive oil, sorted.",
  "Is It a Seed Oil? Common Cooking Oils, Sorted",
  "Canola, soybean, sunflower, corn, cottonseed, safflower and grapeseed oil are seed oils. Olive and avocado oil come from fruit, and butter, tallow and lard are animal fats. A few, like peanut and rice bran, depend on whose list you use.",
  """<section class="info-section"><h2>Oils people mean by "seed oils"</h2>
<ul>
<li><strong>Canola oil</strong> (rapeseed). See <a href="/nyc/restaurants-that-use-canola-oil/">NYC restaurants that use canola oil</a>.</li>
<li><strong>Soybean oil</strong>. See <a href="/nyc/restaurants-that-use-soybean-or-vegetable-oil/">NYC restaurants that use soybean or vegetable oil</a>.</li>
<li><strong>Sunflower oil</strong></li><li><strong>Safflower oil</strong></li>
<li><strong>Corn oil</strong></li><li><strong>Cottonseed oil</strong></li><li><strong>Grapeseed oil</strong></li>
</ul>
<p>"Vegetable oil" is usually one of these or a blend of them, so ask which one.</p></section>
<section class="info-section"><h2>Oils that depend on whose list you use</h2>
<ul>
<li><strong>Rice bran oil</strong> comes from the outer layer of the rice grain. Many seed oil lists include it, and so do our listings.</li>
<li><strong>Peanut oil</strong> comes from a legume. Some people avoid it with the seed oils and some do not, so our listings name it and you can decide.</li>
<li><strong>Sesame oil</strong> is pressed from seeds. It is often used in small amounts for flavor, and people differ on whether they avoid it.</li>
</ul></section>
<section class="info-section"><h2>Fats that are not seed oils</h2>
<ul>
<li><strong>Olive oil</strong> is pressed from the fruit. See <a href="/nyc/olive-oil-restaurants/">NYC restaurants that cook with olive oil</a>.</li>
<li><strong>Avocado oil</strong> is pressed from the fruit. See <a href="/nyc/avocado-oil-restaurants/">NYC restaurants that cook with avocado oil</a>.</li>
<li><strong>Coconut oil</strong> comes from the white flesh, and <strong>palm oil</strong> from the fruit. Neither is usually counted as a seed oil.</li>
<li><strong>Beef tallow, duck fat, lard, butter and ghee</strong> are animal fats. See <a href="/nyc/beef-tallow-restaurants/">beef tallow restaurants in NYC</a>.</li>
<li><strong>Cultured oil</strong> is made by fermentation. Zero Acre, the brand our listings name, <a href="https://www.zeroacre.com/page/faq" target="_blank" rel="noopener">says</a> it stopped making and selling its Cultured Oil in December 2026.</li>
<li><strong>Fera fruit oil</strong> is a different oil that Zero Acre now offers restaurants. It is pressed from the fruit of a palm tree. See <a href="/nyc/zero-acre-cultured-oil-restaurants/">NYC listings that name either oil</a>.</li>
</ul></section>
<section class="info-section"><h2>Why the name on the menu is not enough</h2>
<p>An "olive oil blend" can be mostly another oil. <a href="/chains/cava/">CAVA</a> says it blends sunflower oil with its olive oil in many recipes. Ask whether the oil is pure, and ask about the fryer separately. Whether to avoid any of these is a personal choice, and we do not make health claims.</p></section>""",
  [("Is avocado oil a seed oil?", "No. Avocado oil is pressed from the fruit of the avocado, not the seed."),
   ("Is peanut oil a seed oil?", "It depends on whose list you use. Peanuts are legumes, and some people avoid peanut oil along with the seed oils while others do not."),
   ("Is rice bran oil a seed oil?", "Many seed oil lists include it. It comes from the outer layer of the rice grain, and our listings treat it as one to know about."),
   ("Is palm oil a seed oil?", "Not usually. Palm oil comes from the fruit of the oil palm. Palm kernel oil is a separate oil that comes from the kernel."),
   ("Is olive oil a seed oil?", "No. Olive oil is pressed from the olive fruit. Ask whether a restaurant uses pure olive oil or a blend.")]),
]
guide_links = []
for slug, title, desc, h1, intro, body_html, faqs in GUIDES:
    gp = f"/guides/{slug}/"
    page(gp, title + " | SeedOilFree", desc, h1, intro, "",
         [{"@type": "Article", "headline": title, "url": SITE + gp, "dateModified": TODAY,
           "author": {"@type": "Organization", "name": "SeedOilFree"}, "publisher": {"@type": "Organization", "name": "SeedOilFree"}}],
         [("Home", "/"), ("Guides", "/guides/"), (h1, gp)], extra_faq=faqs, extra_html=body_html)
    urls.append((gp, "0.7"))
    guide_links.append((gp, h1, intro))
gi = "/guides/"
page(gi, "Seed Oil Free Eating Guides | SeedOilFree",
     "Plain-English guides for eating out without seed oils in NYC: what they are, where they hide, and what to ask a restaurant.",
     "Seed Oil Free Eating Guides",
     "Short guides for finding restaurants that cook without seed oils.",
     "", [{"@type": "CollectionPage", "name": "SeedOilFree guides", "url": SITE + gi}],
     [("Home", "/"), ("Guides", gi)],
     extra_html='<section class="info-section"><h2>Guides</h2>' + "".join(
         f'<h3><a href="{u}">{e(t)}</a></h3><p>{e(i)}</p>' for u, t, i in guide_links) + "</section>")
urls.append((gi, "0.6"))

# ---------- newsletter + post archive ----------
IG_PROFILE = "https://www.instagram.com/seedoilfree.io/"
nl_path = "/newsletter/"
issues = json.loads((ROOT / "newsletter" / "issues.json").read_text(encoding="utf-8")) if (ROOT / "newsletter" / "issues.json").exists() else []
if issues:
    issue_html = '<ul class="issue-list">' + "".join(
        f'<li><a href="{e(i["url"])}"><strong>{e(i["title"])}</strong><br><span style="color:var(--ink-soft);font-size:13px">{e(i["date"])} · {e(i["summary"])}</span></a></li>'
        for i in issues) + "</ul>"
else:
    issue_html = "<p>The first issue is on its way. Subscribe above and it lands in your inbox.</p>"
# Cover images live in /assets/posts/. Captions are the card headline only; nothing else is claimed.
POSTS = [
    ("A1", "Ask this before you order", "Carousel"), ("B1", "Honest lists only", "Carousel"),
    ("C1", "4 places to eat without seed oils, Upper East Side", "Carousel"),
    ("D1", "4 places oils hide when you eat out", "Carousel"), ("E1", "Spots we checked in person", "Carousel"),
    ("F1", "Hearth, East Village (verified in person)", "Spotlight"), ("F2", "3 questions that change your order", "Ask first"),
    ("F3", "Thanksgiving week", "Community"), ("F4", "Beef tallow burgers and fries", "Burger night"),
    ("F5", "Chains, labeled per our listings", "Chain check"), ("F6", "Even good spots have a fryer", "Read the caveat"),
    ("F7", "West Village picks", "Neighborhood"), ("F8", "Brooklyn spots on our radar (reported)", "Neighborhood"),
    ("F9", "Flatiron picks (verified in person)", "Neighborhood"), ("F10", "Know a spot we're missing?", "Submit"),
    ("F11", "Astoria, Queens (reported)", "Neighborhood"), ("G1", "4 questions to ask about the oil", "Ask first"),
    ("G2", "Three levels, never blurred", "How we label"), ("G3", "Straight from the kitchen", "Confirmed by the restaurant"),
]
post_grid = '<ul class="post-grid">' + "".join(
    f'<li><a href="{IG_PROFILE}" target="_blank" rel="noopener"><img src="/assets/posts/{k}.jpg" width="432" height="540" loading="lazy" '
    f'alt="{e(t)}: SeedOilFree Instagram post"><div class="cap"><b>{e(t)}</b>{e(kind)}</div></a></li>'
    for k, t, kind in POSTS) + "</ul>"
nl_body = f"""{newsletter_box("newsletter-page")}
<section class="info-section"><h2>What's in every issue</h2>
<p><strong>One restaurant, with its label.</strong> A NYC spot from the directory, marked verified in person, confirmed by the restaurant, or reported.</p>
<p><strong>One question to ask the kitchen.</strong> What do you fry in, what do you sear with, what is in the dressings.</p>
<p><strong>One place to double-check.</strong> Fryers and suppliers change, so we flag what to confirm before you go.</p>
<p>Read <a href="/how-we-verify/">how we verify</a> or browse the <a href="/nyc/manhattan/">Manhattan</a>, <a href="/nyc/brooklyn/">Brooklyn</a> and <a href="/nyc/queens/">Queens</a> lists.</p></section>
<section class="info-section"><h2>Past issues</h2>{issue_html}</section>
<section class="info-section"><h2>From our Instagram</h2>
<p>Every post we've shared, from the questions to ask to the restaurants we checked. <a href="{IG_PROFILE}" target="_blank" rel="noopener">Follow @seedoilfree.io</a></p>{post_grid}</section>"""
page(nl_path,
     "The Oil Report: Weekly Seed Oil Free NYC Newsletter | SeedOilFree",
     "A short weekly email with a NYC restaurant we checked, one question to ask the kitchen, and a place to double-check. Free.",
     "The Oil Report: Seed Oil Free NYC, Weekly",
     "A short weekly email for people who want to eat out in New York without guessing about the oil.",
     "", [{"@type": "CollectionPage", "name": "The Oil Report newsletter", "url": SITE + nl_path}],
     [("Home", "/"), ("Newsletter", nl_path)],
     [("What is The Oil Report?", "A free weekly email from SeedOilFree with a NYC restaurant we checked, one question to ask the kitchen, and a place to double-check."),
      ("How do you decide which restaurants to feature?", "Each pick comes from the directory and carries its label: verified in person, confirmed by the restaurant, or reported.")],
     extra_html=nl_body + explore_block(), nl=False)
urls.append((nl_path, "0.7"))

# ---------- free cheat sheet (lead magnet) ----------
fg_path = "/free-guide/"
fg_body = """<section class="info-section"><h2>Download the one-page cheat sheet</h2>
<p>Four questions to ask the kitchen, a line you can use, how to read the answer, and how we label every listing. Free, one page, easy to keep on your phone.</p>
<p><a class="btn" href="/assets/guides/nyc-eat-out-cheat-sheet.pdf" download onclick="if(window.gtag)gtag('event','cheat_sheet_download')">Download the PDF</a></p>
<p><img src="/assets/guides/nyc-eat-out-cheat-sheet.png" width="408" height="528" loading="lazy" alt="The Eat-Out Cheat Sheet: four questions to ask a NYC kitchen about cooking oil" style="max-width:100%;height:auto;border:1px solid #d9d4c2;border-radius:8px"></p></section>
<section class="info-section"><h2>Want new spots in your inbox?</h2>
<p>The Oil Report is one short email a week with a restaurant we checked and one question to ask. Join below, or <a href="/guides/questions-to-ask-restaurants/">read the full list of questions</a> and <a href="/nyc/manhattan/">browse the Manhattan listings</a>.</p></section>"""
page(fg_path,
     "Free NYC Eat-Out Cheat Sheet: Questions to Ask About Cooking Oil | SeedOilFree",
     "A free one-page cheat sheet with four questions to ask a NYC kitchen about the fryer, sauces and olive oil, plus how we label every listing.",
     "The Eat-Out Cheat Sheet",
     "Four questions to ask the kitchen before you order, in one printable page.",
     "", [{"@type": "WebPage", "name": "The Eat-Out Cheat Sheet", "url": SITE + fg_path}],
     [("Home", "/"), ("Free cheat sheet", fg_path)],
     [("What is in the cheat sheet?", "Four questions to ask a restaurant kitchen about the fryer, grill, sauces and olive oil, a line to use, how to read the answer, and how SeedOilFree labels listings."),
      ("Is it free?", "Yes. You can download the PDF without signing up. The newsletter is optional.")],
     extra_html=fg_body)
urls.append((fg_path, "0.7"))

# ---------- cuisine pages (match how people search: "seed oil free steakhouse nyc") ----------
cat_links = []
by_id = {r["id"]: r for r in nyc}
for slug, title, noun, ids in CATEGORIES:
    items = [by_id[i] for i in ids if i in by_id]
    if len(items) < 3:
        continue
    ver = sum(r["verified"] for r in items)
    path = f"/nyc/{slug}/"
    cat_links.append((slug, title))
    cc = [r for r in sorted(items, key=rank) if r["status"] == "clean"]
    rest = [r for r in sorted(items, key=rank) if r["status"] != "clean"]
    fries = slug == "tallow-and-duck-fat-fries"  # about the fryer fat, so it never claims the place is seed-oil-free
    heading = "Beef Tallow Fries and Duck Fat Fries in NYC" if fries else f"Seed Oil Free {title} in NYC"
    cat_title = (f"Beef Tallow Fries in NYC (and Duck Fat): {len(items)} Places" if fries
                 else f"{heading}: {len(cc)} Listed{f', {ver} Verified' if ver else ''}")
    lead = (f"Fries listed as cooked in beef tallow, beef fat or duck fat: {', '.join(r['name'] for r in items)}. " if fries
            else f"Listed as cooking without seed oils: {', '.join(r['name'] for r in cc[:4])}{' and more' if len(cc) > 4 else ''}. ")
    page(path,
         cat_title + " | SeedOilFree",
         lead + ("Each is labeled by how we know." if fries else f"{len(cc)} listed{f', {ver} verified in person' if ver else ''}. See what each cooks in."),
         heading,
         f"{e(lead)}{len(items)} NYC {noun}s and what they cook in: {mix(items)}. Each is labeled by how we know. Last updated {TODAY}.",
         "\n".join(card(r) for r in sorted(items, key=rank)),
         clean_list_ld(f"Seed oil free {title.lower()} in NYC", items),
         [("Home", "/"), (f"{title} in NYC", path)],
         [(f"Where can I find {'beef tallow or duck fat fries' if fries else 'a seed oil free ' + noun} in NYC?",
           (lead if fries else f"Listed as cooking without seed oils: {', '.join(r['name'] for r in cc)}. "
            + (f"We also cover {', '.join(r['name'] for r in rest)}, which {'is' if len(rest) == 1 else 'are'} not listed as seed-oil-free. " if rest else "")) + "Each listing shows the cooking fat and whether we verified it in person, confirmed it with the restaurant, or only have a report."),
          ("How do you know what they cook with?",
           "Each listing carries a label. Verified in person means we visited. Confirmed by the restaurant means they told us directly. Reported means other sources say so and we have not confirmed it yet.")],
         extra_html=CAT_EXTRA.get(slug, "") + glance_html(items, 'this list') + labels_html() + '<p><a href="/nyc/manhattan/">Manhattan</a> · <a href="/nyc/brooklyn/">Brooklyn</a> · <a href="/nyc/queens/">Queens</a> · <a href="/how-we-verify/">How we verify</a></p>')
    urls.append((path, "0.8"))

# ---------- high-intent search pages ----------
clean_nyc = [r for r in nyc if r["status"] == "clean"]
part_nyc = [r for r in nyc if r["status"] == "partial"]
n_ver = sum(r["verified"] for r in clean_nyc)
n_conf = sum(r["confirmed"] and not r["verified"] for r in clean_nyc)
def label_of(r):
    return "verified in person" if r["verified"] else "confirmed by the restaurant" if r["confirmed"] else "reported, not yet verified"
names_ver = ", ".join(r["name"] for r in clean_nyc if r["verified"])

path = "/nyc/no-seed-oil-restaurants/"
# only listings that really cook without seed oils (data-status clean, not flagged as uses/unknown)
nso = sorted([r for r in clean_nyc if not r["uses_seed_oil"] and not r["unknown"]], key=rank)
nso_conf = sum(1 for r in nso if r["confirmed"] and not r["verified"])
nso_ver = sum(1 for r in nso if r["verified"])
nso_rep = len(nso) - nso_ver - nso_conf
nso_hoods = sorted({r["hood"] for r in nso})
nso_lab = lambda r: "Verified in person" if r["verified"] else "Confirmed by the restaurant" if r["confirmed"] else "Reported, not yet verified"
nso_table = ('<section class="info-section"><h2>Best-known no seed oil restaurants in NYC</h2>'
             '<div style="overflow-x:auto"><table style="width:100%;border-collapse:collapse;font-size:14px">'
             '<thead><tr><th align="left">Restaurant</th><th align="left">Area</th><th align="left">How we know</th><th align="left">Cooks in</th></tr></thead><tbody>'
             + "".join(f'<tr><td style="padding:6px 8px 6px 0"><a href="{url_for("restaurants", r["id"])}">{e(r["name"])}</a></td>'
                       f'<td style="padding:6px 8px 6px 0">{e(r["hood"])}</td><td style="padding:6px 8px 6px 0">{e(nso_lab(r))}</td>'
                       f'<td style="padding:6px 0">{e(r["fat"])}</td></tr>' for r in nso[:12])
             + '</tbody></table></div><p style="font-size:13px">Kitchens change suppliers, so confirm with the restaurant before you go. '
               '<a href="/guides/questions-to-ask-restaurants/">Questions to ask</a> · <a href="/how-we-verify/">How we verify</a></p></section>')
nso_nav = ('<section class="info-section"><h2>No seed oil restaurants by area</h2><p class="navlinks">'
           + "".join(f'<a href="/nyc/{slugify(h)}/">{e(h)}</a> ' for h in nso_hoods if h in hood_pages)
           + '<a href="/nyc/manhattan/">Manhattan</a> <a href="/nyc/verified-seed-oil-free-restaurants/">Verified in person only</a> '
             '<a href="/nyc/seed-oil-free-food-near-me/">Seed oil free food near me</a></p></section>')
page(path,
     f"No Seed Oil Restaurants in NYC: {len(nso)} Listed, {nso_ver} Verified | SeedOilFree",
     f"{len(nso)} NYC restaurants listed as cooking with no seed oils, {nso_ver} verified in person. Best-known first, with area, label and what each cooks in.",
     "No Seed Oil Restaurants in NYC",
     f"SeedOilFree lists {len(nso)} NYC restaurants as cooking with no seed oils: {nso_ver} verified in person ({', '.join(r['name'] for r in nso if r['verified'])[:90].rsplit(', ', 1)[0]} and more), {nso_conf} confirmed by the restaurant and {nso_rep} reported. The other {len(nyc) - len(nso)} NYC listings are partial, unconfirmed or use seed oil, and each says which. Last updated {TODAY}.",
     nso_table + "\n".join(card(r) for r in nso),
     [{"@type": "ItemList", "name": "No seed oil restaurants in NYC",
       "itemListElement": [{"@type": "ListItem", "position": i + 1, "item": rest_ld(r)} for i, r in enumerate(nso)]}],
     [("Home", "/"), ("No seed oil restaurants in NYC", path)],
     [("Which NYC restaurants have no seed oils?",
       f"We verified these in person: {names_ver}. The list also includes places confirmed by the restaurant and places reported but not yet verified. Each is labeled."),
      ("Which neighborhoods have no seed oil restaurants?",
       "Listed in: " + ", ".join(nso_hoods) + ". Neighborhood pages are linked on this page."),
      ("What does no seed oil mean here?",
       "The restaurant cooks and fries in fats like beef tallow, butter, olive oil or duck fat instead of canola, soybean, sunflower or other seed oils. Sauces and dressings can differ, so ask the kitchen."),
      ("How do you check?",
       "Each listing is labeled. Verified in person means we visited and asked. Confirmed by the restaurant means they told us directly. Reported means other sources say so and we have not confirmed it yet.")],
     extra_html=nso_nav + labels_html() + '<p><a href="/nyc/seed-oil-free-food-near-me/">Find seed oil free food near you, by neighborhood →</a></p>')
urls.append((path, "0.9"))
cat_links.append(("no-seed-oil-restaurants", "No seed oil restaurants"))

path = "/nyc/seed-oil-free-food-near-me/"
hood_secs = []
for h in sorted(by_hood):
    its = [r for r in by_hood[h] if r["status"] == "clean"]
    if not its:
        continue
    li = "".join(f'<li><a href="{url_for("restaurants", r["id"])}">{e(r["name"])}</a>: {e(r["fat"])} ({label_of(r)})</li>' for r in sorted(its, key=lambda r: (not r["verified"], r["name"])))
    hood_secs.append(f'<section class="info-section"><h2>Seed oil free food {e(in_area(h))}</h2><ul>{li}</ul>'
                     + (f'<p><a href="/nyc/{slugify(h)}/">All {e(h)} listings →</a></p>' if h in hood_pages else "") + "</section>")
page(path,
     "Seed Oil Free Food Near Me in NYC: By Neighborhood | SeedOilFree",
     f"Find seed oil free food near you in NYC. {len(clean_nyc)} restaurants by neighborhood, each labeled verified, confirmed or reported. Use Near me on the home page to sort by distance.",
     "Seed Oil Free Food Near Me in NYC",
     f"Looking for seed oil free food near you? Pick your neighborhood below, or tap <a href=\"/\">Near me on the home page</a> to sort every listing by distance. {len(clean_nyc)} restaurants are listed as seed-oil-free, each labeled by how we know. Last updated {TODAY}.",
     "\n".join(hood_secs),
     [], [("Home", "/"), ("Seed oil free food near me", path)],
     [("How do I find seed oil free food near me?",
       "Open the home page and tap Near me to sort the listings by distance, or choose your neighborhood on this page. Each listing shows the cooking fat and how we know."),
      ("Can I trust the listings?",
       "Every listing carries a label: verified in person, confirmed by the restaurant, reported, partial, uses seed oil or unconfirmed. Only the first three count as seed-oil-free, and reported means we have not confirmed it yet, so ask the kitchen when you order.")],
     extra_html=labels_html() + '<p><a href="/nyc/no-seed-oil-restaurants/">See the full list of no seed oil restaurants →</a></p>')
urls.append((path, "0.9"))
cat_links.append(("seed-oil-free-food-near-me", "Seed oil free food near me"))

# ---------- Midtown steakhouses (what each restaurant told us) ----------
path = "/nyc/midtown-steakhouses/"
ms = [by_id[i] for i in ["wolfgangs-steakhouse-park-ave", "keens-steakhouse", "bobby-vans"] if i in by_id]
if len(ms) >= 3:
    page(path,
         f"Midtown Steakhouses and Seed Oils: What {len(ms)} Told Us | SeedOilFree",
         f"What Wolfgang's, Keens and Bobby Van's told us about seed oils in their kitchens. Each is labeled by how we know. Updated {TODAY}.",
         "Midtown Steakhouses and Seed Oils",
         f"We asked Midtown steakhouses what they cook with. None of the {len(ms)} is listed as seed-oil-free: Wolfgang's fryer uses vegetable oil, Keens uses canola oil, and Bobby Van's can cook only some items in butter. Each answer is shown as the restaurant gave it, so you can decide what to order. Last updated {TODAY}.",
         "\n".join(card(r) for r in ms),
         [{"@type": "ItemList", "name": "Midtown steakhouses and seed oils",
           "itemListElement": [{"@type": "ListItem", "position": i + 1, "item": rest_ld(r)} for i, r in enumerate(ms)]}],
         [("Home", "/"), ("Midtown steakhouses", path)],
         [("Do Midtown steakhouses use seed oils?",
           "None of the three is listed as seed-oil-free. Wolfgang's Steakhouse (Park Ave) told us it uses vegetable oil for fried food and olive oil for sauté dishes; it did not say what the steaks are cooked in. Keens told us they use canola oil. Bobby Van's told us some items can be cooked in butter on request, but fried items are not adjustable."),
          ("Does Keens Steakhouse use canola oil?",
           "They told us by email (Nov 2026) that they use canola oil. They did not say which dishes or whether they can adjust, so ask before you order. We have not verified it in person."),
          ("What oil does Wolfgang's Steakhouse cook with?",
           "Wolfgang's Steakhouse (Park Ave) told us by email (Nov 2026) that it uses vegetable oil for fried food and olive oil for sauté dishes. It did not mention the steaks, so ask about those and avoid the fried items. We have not verified it in person."),
          ("How do you know what they cook with?",
           "Each listing carries a label. Verified in person means we visited. Confirmed means the restaurant told us directly. Reported means other sources say so and we have not confirmed it. These three are confirmed with the restaurant, not verified in person.")],
         extra_html=labels_html() + '<p><a href="/nyc/steakhouses/">Seed oil free steakhouses in NYC</a> · <a href="/nyc/midtown/">All Midtown listings</a> · <a href="/guides/steakhouse-seed-oils/">What to ask a steakhouse</a> · <a href="/how-we-verify/">How we verify</a></p>')
    urls.append((path, "0.8"))
    cat_links.append(("midtown-steakhouses", "Midtown steakhouses"))

# ---------- Upper East Side cafes and sweets (neighborhood x cuisine) ----------
path = "/nyc/upper-east-side-cafes-and-sweets/"
uc = [by_id[i] for i in ["goodsugar", "isle-of-us", "daily-sprouts-cafe"] if i in by_id]
if len(uc) >= 3:
    page(path,
         f"Seed Oil Free Cafes and Sweets on the Upper East Side ({len(uc)} Listings) | SeedOilFree",
         f"goodsugar, Isle of Us and Daily Sprouts Cafe: Upper East Side cafes and sweets listed as seed-oil-free, each labeled by how we know. Updated {TODAY}.",
         "Seed Oil Free Cafes and Sweets on the Upper East Side",
         f"{len(uc)} Upper East Side cafes and sweets are listed as seed-oil-free. Two were verified in person, goodsugar and Isle of Us, and Daily Sprouts Cafe was confirmed by phone but not yet visited. Each label is shown on its listing. Last updated {TODAY}.",
         "\n".join(card(r) for r in sorted(uc, key=lambda r: (not r["verified"], r["name"]))),
         [{"@type": "ItemList", "name": "Seed oil free cafes and sweets on the Upper East Side",
           "itemListElement": [{"@type": "ListItem", "position": i + 1, "item": rest_ld(r)} for i, r in enumerate(uc)]}],
         [("Home", "/"), ("Upper East Side", "/nyc/upper-east-side/"), ("Cafes and bakeries", path)],
         [("Where can I find a seed oil free cafe on the Upper East Side?",
           "SeedOilFree lists three: goodsugar and Isle of Us, both verified in person, and Daily Sprouts Cafe, which we confirmed by phone but have not yet verified in person."),
          ("Which Upper East Side sweets spot is listed as seed-oil-free?",
           "goodsugar. Our listing says it is vegan with no refined sugar and reported as fully seed-oil-free certified, and that we verified it in person."),
          ("Where is Daily Sprouts Cafe?",
           "On East 92nd Street in Carnegie Hill. It is a health-focused coffee shop and bakery that bakes with sprouted grains. We confirmed by phone that it is seed-oil-free and have not yet verified it in person."),
          ("What is Isle of Us?",
           "A farm-to-table cafe and market on Third Avenue in Lenox Hill. We verified in person that it is seed-oil-free."),
          ("How do you know what they cook with?",
           "Each listing carries a label. Verified in person means we visited. Confirmed means the restaurant told us directly. Reported means other sources say so and we have not confirmed it.")],
         extra_html=labels_html() + '<p><a href="/nyc/upper-east-side/">All Upper East Side listings</a> · <a href="/nyc/cafes-and-sweets/">Cafes and sweets across NYC</a> · <a href="/nyc/healthy-bowls/">Bowls and healthy</a> · <a href="/how-we-verify/">How we verify</a></p>')
    urls.append((path, "0.8"))
    cat_links.append(("upper-east-side-cafes-and-sweets", "Upper East Side cafes and sweets"))

# ---------- NYC restaurants that told us they use canola oil (what each kitchen said) ----------
path = "/nyc/restaurants-that-use-canola-oil/"
# every listing the restaurant answered itself, picked from the listing data so new answers show up here on their own
answered = [r for r in nyc if re.search(r"confirmed with the restaurant", r["loc"], re.I) and r["status"] != "clean"]
cn = [r for r in answered if "canola" in r["fat"].lower()]
cn_fry = [r for r in cn if re.search(r"fryer|frying", r["fat"] + " " + r["note"], re.I)]
if len(cn) >= 3:
    # keep the homepage's own badge wording (USES SEED OIL) where the listing carries it
    uses_badge = set(re.findall(r'id="([^"]+)"[^>]*>(?:(?!\n    </div>\n).)*?<div class="pill partial">USES SEED OIL</div>', src, re.S))
    def cn_card(r):
        h = card(r)
        return h.replace('<div class="pill partial">PARTIAL</div>', '<div class="pill partial">USES SEED OIL</div>') if r["id"] in uses_badge else h
    cn_names = ", ".join(r["name"] for r in cn)
    page(path,
         f"NYC Restaurants That Told Us They Use Canola Oil ({len(cn)}) | SeedOilFree",
         f"{len(cn)} NYC restaurants told us by email that they use canola oil, with what each said about the fryer and accommodations. Updated {TODAY}.",
         "NYC Restaurants That Told Us They Use Canola Oil",
         f"We emailed NYC kitchens to ask what they cook with. These {len(cn)} told us they use canola oil. None is listed as seed-oil-free. Each answer is shown as the restaurant gave it, so you can decide what to order. All are confirmed by the restaurant, and none is verified in person. Last updated {TODAY}.",
         "\n".join(cn_card(r) for r in cn),
         [{"@type": "ItemList", "name": "NYC restaurants that told us they use canola oil",
           "itemListElement": [{"@type": "ListItem", "position": i + 1, "item": rest_ld(r)} for i, r in enumerate(cn)]}],
         [("Home", "/"), ("Restaurants that use canola oil", path)],
         [("Which NYC restaurants use canola oil?",
           f"These {len(cn)} told us by email that they use it: {cn_names}. None is listed as seed-oil-free. Estela also named sunflower oil, and Boucherie and Russ & Daughters Cafe said they use other oils or blends as well."),
          ("Which of them use canola oil in the fryer?",
           f"{', '.join(r['name'] for r in cn_fry)} told us canola oil is used for frying. Boucherie uses it in a blend with other oils, and Brasserie Boulud, Iara and Oxomoco named vegetable oil as well. Russ & Daughters Cafe also said it uses olive and canola oil blends in many dishes. Olio e Più said it uses olive oil elsewhere in the kitchen. The others did not mention the fryer."),
          ("Can these restaurants cook a dish without seed oils?",
           "Their answers differ. Cookshop said it is still possible to have a meal there without seed oils and to ask your server which dishes can be cooked another way. Estela said it can omit these oils from most dishes but not all, and cannot guarantee zero cross-contamination because seed oils are used in the pans. Red Rooster Harlem asked that you tell your server about your allergy when you arrive. Boucherie said it could not safely accommodate a seed oil allergy. Russ & Daughters Cafe said it has no alternative oil to substitute. Olea can make a few items with only olive oil on request. Brasserie Boulud can prepare certain sautéed dishes in olive oil, but not fried ones. Miss Ada said four dips and one salad are safe. Oxomoco said it may have one or two options, which it would need to confirm with the chef. Iara said it cannot safely accommodate a seed oil allergy. Café Boulud said some items can be modified and others are already cooked in those oils. Keens, Sistina, Olio e Più and Cafe Luxembourg did not say whether dishes can be adjusted."),
          ("Have you verified these in person?",
           "No. Every answer here came from the restaurant by email in November or December 2026, so each is labeled confirmed by the restaurant, not verified in person. Listings can change, so ask the kitchen when you order.")],
         extra_html=labels_html() + '<p><a href="/nyc/no-seed-oil-restaurants/">NYC restaurants listed as seed-oil-free</a> · <a href="/nyc/midtown-steakhouses/">Midtown steakhouses</a> · <a href="/guides/questions-to-ask-restaurants/">Questions to ask a restaurant</a> · <a href="/how-we-verify/">How we verify</a></p>')
    urls.append((path, "0.8"))
    cat_links.append(("restaurants-that-use-canola-oil", "Restaurants that use canola oil"))

# ---------- soybean / vegetable oil (from listing data: restaurants that named it) ----------
path = "/nyc/restaurants-that-use-soybean-or-vegetable-oil/"
sv = [r for r in answered if re.search(r"soybean|vegetable oil", r["fat"], re.I)]
if len(sv) >= 3:
    uses_badge_sv = set(re.findall(r'id="([^"]+)"[^>]*>(?:(?!\n    </div>\n).)*?<div class="pill partial">USES SEED OIL</div>', src, re.S))
    def sv_card(r):
        h = card(r)
        return h.replace('<div class="pill partial">PARTIAL</div>', '<div class="pill partial">USES SEED OIL</div>') if r["id"] in uses_badge_sv else h
    sv_names = ", ".join(r["name"] for r in sv)
    page(path,
         f"NYC Restaurants That Told Us They Use Soybean or Vegetable Oil ({len(sv)}) | SeedOilFree",
         f"{len(sv)} NYC restaurants that told us they use soybean or vegetable oil, with what each said about the fryer and accommodations. Updated {TODAY}.",
         "NYC Restaurants That Told Us They Use Soybean or Vegetable Oil",
         f"We asked NYC kitchens what they cook with. These {len(sv)} named soybean or vegetable oil. None is listed as seed-oil-free, and each answer is shown as the restaurant gave it, so you can decide what to order. None is verified in the kitchen. Last updated {TODAY}.",
         "\n".join(sv_card(r) for r in sv),
         [{"@type": "ItemList", "name": "NYC restaurants that told us they use soybean or vegetable oil",
           "itemListElement": [{"@type": "ListItem", "position": i + 1, "item": rest_ld(r)} for i, r in enumerate(sv)]}],
         [("Home", "/"), ("Restaurants that use soybean or vegetable oil", path)],
         [("Which NYC restaurants told you they use soybean or vegetable oil?",
           f"These {len(sv)} named it: {sv_names}. None is listed as seed-oil-free."),
          ("Which of them named it for the fryer?",
           "Wolfgang's Steakhouse (Park Ave) told us by email that it uses vegetable oil for fried food and olive oil for sauté dishes; it did not say what the steaks are cooked in. L'incontro by Rocco's fryer uses vegetable oil, and the restaurant told a diner in person that it can accommodate a seed oil allergy; the diner had a baked chicken cutlet instead of the fried one."),
          ("Which ones use soybean oil?",
           "Sarabeth's Central Park South uses a soybean-oil blend for fries, sauté and salad dressing, and told us it can sauté with other oils. Win Son said it uses predominantly soybean oil for frying and cooking, plus grapeseed, sesame and rapeseed oil. Genesis House said its kitchen cooks with soybean oil and uses sesame and perilla seed oil as finishing oils."),
          ("Can these restaurants accommodate a seed oil allergy?",
           "Their answers differ. Iara said canola and vegetable oil are in almost every dish and it cannot safely accommodate a seed oil allergy. Genesis House called its options very limited and asks guests to note the allergy on the reservation. Win Son said a severe seed oil allergy may be tricky to navigate on its menu. Oxomoco said it may have one or two options but would need to review the recipes with the chef. Brasserie Boulud can prepare certain sautéed dishes in olive oil on request, but not fried dishes. Wolfgang's told us which oil it uses for fried food and for sauté dishes, and Sarabeth's described which parts of the kitchen can be adjusted."),
          ("Have you verified these in person?",
           f"No. {len(sv) - 1} answers came from the restaurants by email in November or December 2026, and one was told to a diner in person, so each is labeled confirmed with the restaurant, not verified in the kitchen. Listings can change, so ask the kitchen when you order.")],
         extra_html=labels_html() + '<p><a href="/nyc/restaurants-that-use-canola-oil/">Restaurants that use canola oil</a> · <a href="/nyc/restaurants-that-accommodate-seed-oil-allergy/">Restaurants that work with a seed oil allergy</a> · <a href="/nyc/no-seed-oil-restaurants/">NYC restaurants listed as seed-oil-free</a> · <a href="/guides/questions-to-ask-restaurants/">Questions to ask a restaurant</a> · <a href="/how-we-verify/">How we verify</a></p>')
    urls.append((path, "0.8"))
    cat_links.append(("restaurants-that-use-soybean-or-vegetable-oil", "Restaurants that use soybean or vegetable oil"))

# ---------- West Village beef tallow (neighborhood x ingredient, from listing data) ----------
path = "/nyc/west-village-beef-tallow/"
wt = [by_id[i] for i in ["4-charles-prime-rib", "daddies", "burgerhead", "pubkey"] if i in by_id]
if len(wt) >= 3:
    wt_names = ", ".join(r["name"] for r in wt)
    wt_ver = [r for r in wt if r["verified"]]
    page(path,
         f"Beef Tallow Restaurants in the West Village ({len(wt)} Listings) | SeedOilFree",
         f"{len(wt)} West Village spots whose listings name beef tallow: {wt_names}. Each is labeled by how we know. Updated {TODAY}.",
         "Beef Tallow Restaurants in the West Village",
         f"{len(wt)} West Village listings name beef tallow as a cooking fat. {len(wt_ver)} were verified in person (4 Charles Prime Rib and Daddies). Burgerhead and Pubkey are reported by reviews and not yet visited, and Pubkey is listed as partial because it is a bar menu where other items likely vary. Last updated {TODAY}.",
         "\n".join(card(r) for r in sorted(wt, key=lambda r: (not r["verified"], r["name"]))),
         [{"@type": "ItemList", "name": "Beef tallow restaurants in the West Village",
           "itemListElement": [{"@type": "ListItem", "position": i + 1, "item": rest_ld(r)} for i, r in enumerate(wt)]}],
         [("Home", "/"), ("West Village", "/nyc/west-village/"), ("Beef tallow", path)],
         [("Where can I find beef tallow in the West Village?",
           f"SeedOilFree lists {len(wt)} West Village spots that name beef tallow: {wt_names}. 4 Charles Prime Rib and Daddies were verified in person. Burgerhead and Pubkey are reported by reviews and we have not visited."),
          ("Which West Village tallow spots are verified in person?",
           "4 Charles Prime Rib (beef tallow, butter, ghee and pork lard) and Daddies (beef tallow and olive oil)."),
          ("What do Burgerhead and Pubkey cook in?",
           "Our listings say reviews cite beef tallow for the fries and burgers at both. We have not visited either. Pubkey is listed as partial because it is a bar menu, so other items likely vary."),
          ("How do you know what they cook with?",
           "Each listing carries a label. Verified in person means we visited. Confirmed means the restaurant told us directly. Reported means other sources say so and we have not confirmed it. Ask the kitchen before you order.")],
         extra_html=glance_html(wt, "West Village") + labels_html() + '<p><a href="/nyc/west-village/">All West Village listings</a> · <a href="/nyc/tallow-and-duck-fat-fries/">Tallow and duck fat fries</a> · <a href="/nyc/burgers/">Burgers</a> · <a href="/how-we-verify/">How we verify</a></p>')
    urls.append((path, "0.8"))
    cat_links.append(("west-village-beef-tallow", "West Village beef tallow"))

# ---------- beef tallow restaurants citywide (from listing data) ----------
path = "/nyc/beef-tallow-restaurants/"
bt = [by_id[i] for i in bt_ids if i in by_id]
if len(bt) >= 3:
    bt_ver = [r for r in bt if r["verified"]]
    bt_clean = [r for r in bt if r["status"] == "clean"]
    bt_part = [r for r in bt if r["status"] == "partial"]
    bt_ver_names = ", ".join(r["name"] for r in bt_ver)
    bt_fries = [r for r in bt if "fries" in r["fat"].lower() or "steak frites" in r["fat"].lower()]
    page(path,
         f"Beef Tallow Restaurants in NYC ({len(bt)} Listings) | SeedOilFree",
         f"{len(bt)} NYC listings that name beef tallow as a cooking fat, from the West Village to Astoria. Each is labeled by how we know. Updated {TODAY}.",
         "Beef Tallow Restaurants in NYC",
         f"{len(bt)} NYC listings name beef tallow (Dynamo Room says beef fat) as a cooking fat. {len(bt_ver)} were verified in person ({bt_ver_names}). {len(bt_clean) - len(bt_ver)} more are reported and not yet visited, and {len(bt_part)} are listed as partial, meaning the listing covers only the fries, the fryer or part of the menu. Last updated {TODAY}.",
         "\n".join(card(r) for r in sorted(bt, key=lambda r: (r["status"] != "clean", not r["verified"], r["name"]))),
         [{"@type": "ItemList", "name": "Beef tallow restaurants in NYC",
           "itemListElement": [{"@type": "ListItem", "position": i + 1, "item": rest_ld(r)} for i, r in enumerate(bt)]}],
         [("Home", "/"), ("Beef tallow restaurants in NYC", path)],
         [("Which NYC restaurants cook in beef tallow?",
           f"SeedOilFree lists {len(bt)} whose listings name beef tallow: " + ", ".join(r["name"] for r in bt) + ". Each carries its own label, so check how we know before you go."),
          ("Which beef tallow spots are verified in person?",
           f"{bt_ver_names}. The others are reported by reviews, menus or press, or told to us by phone, and we have not visited them."),
          ("Is tallow used for everything at these places?",
           "Not always. The Binc, Dynamo Room and Balthazar are listed for their fries only. Pubkey is a bar menu, so other items likely vary. Popeyes (Upper East Side) told us by phone that its fryer is beef tallow, but we did not ask about sauces, biscuits or other items. Those five are partial, so ask what the kitchen cooks everything else in."),
          ("How do you know what they cook with?",
           "Each listing carries a label. Verified in person means we visited. Confirmed means the restaurant told us directly. Reported means other sources say so and we have not confirmed it. Ask the kitchen before you order.")],
         extra_html=glance_html(bt, "this list") + labels_html() + '<p><a href="/nyc/tallow-and-duck-fat-fries/">Tallow and duck fat fries</a> · <a href="/nyc/burgers/">Burgers</a> · <a href="/nyc/no-seed-oil-restaurants/">No seed oil restaurants</a> · <a href="/how-we-verify/">How we verify</a></p>')
    urls.append((path, "0.8"))
    cat_links.append(("beef-tallow-restaurants", "Beef tallow restaurants"))

# ---------- change log (from the homepage CHANGES feed, which search engines only see as script) ----------
HOME_HTML = (ROOT / "index.html").read_text(encoding="utf-8")
CHANGES = []
_page_of = {**{r["id"]: url_for("restaurants", r["id"]) for r in nyc}, **{r["id"]: url_for("chains", r["id"]) for r in chains}}
for d, cid, href, q, t in re.findall(r"""^    \{ d: '([\d-]+)', id: (null|'[^']+')(?:, href: '([^']+)')?, t: (['"])(.*)\4 \},?$""", HOME_HTML, re.M):
    t = re.sub(r"\\u([0-9a-fA-F]{4})", lambda m: chr(int(m[1], 16)), t).replace("\\'", "'").replace('\\"', '"')
    cid = cid.strip("'")
    CHANGES.append((d, href or _page_of.get(cid), t))
assert len(CHANGES) == len(re.findall(r"^    \{ d: '", HOME_HTML, re.M)), "a CHANGES entry did not parse"
path = "/updates/"
up_days = "".join(
    f'<h3>{datetime.fromisoformat(d):%B} {int(d[8:])}, {d[:4]}</h3><ul>'
    + "".join(f'<li>{e(t)}{f' <a href="{u}">See the page</a>' if u else ""}</li>' for dd, u, t in CHANGES if dd == d) + "</ul>"
    for d in sorted({c[0] for c in CHANGES}, reverse=True))
page(path,
     "New Seed Oil Free Listings and Corrections in NYC | SeedOilFree",
     f"What changed on SeedOilFree: {len(CHANGES)} dated updates with new NYC restaurants, chain guides, corrections and removals, newest first.",
     "New Listings and Corrections",
     "Restaurants we added, corrected or removed, newest first. When a kitchen changes its oil or we get something wrong, it goes here.",
     "", [{"@type": "CollectionPage", "name": "SeedOilFree updates", "url": SITE + path}],
     [("Home", "/"), ("Updates", path)],
     extra_html=f'<section class="info-section"><h2>Updates</h2>{up_days}</section><p>Know something that changed? <a href="{FORM}" target="_blank" rel="noopener">Tell us</a>. See also <a href="/how-we-verify/">how we verify</a>.</p>')
urls.append((path, "0.6"))

# ---------- one page per cooking fat (from listing data) ----------
for slug, h1, fat, rx, extra, para in FAT_PAGES:
    items = sorted(fat_items(rx, extra), key=rank)
    if len(items) < 3:
        continue
    path = f"/nyc/{slug}/"
    fv = [r for r in items if r["verified"]]
    news, news_faq = FAT_NEWS.get(slug, ("", []))
    lead = f"{len(items)} NYC listings name {fat}: {', '.join(r['name'] for r in items[:4])}{' and more' if len(items) > 4 else ''}. "
    page(path,
         f"{h1} ({len(items)}) | SeedOilFree",
         lead + "See which fat each one uses and how we know.",
         h1,
         f"{e(lead)}{e(mix(items))}. {news}Last updated {TODAY}.",
         "\n".join(card(r) for r in items),
         clean_list_ld(h1, items),
         [("Home", "/"), (h1, path)],
         news_faq + [(f"Which NYC restaurants cook with {fat}?",
           f"Our listings name {fat} at " + "; ".join(f"{r['name']} ({r['hood']}): {r['fat']}" for r in items) + "."),
          ("Which of these are verified in person?",
           (", ".join(r["name"] for r in fv) + (" is" if len(fv) == 1 else " are") + " verified in person. The others are" if fv else "None yet. They are")
           + " confirmed by the restaurant or reported by other sources, and each listing says which."),
          ("Could the kitchen still use another oil?",
           "Yes. A listing names the fats we have on record, and a sauce, dressing or fryer can differ. Ask the kitchen before you order.")],
         extra_html=f'<section class="info-section"><h2>Before you go</h2><p>{para}</p></section>' + glance_html(items, "this list") + labels_html()
         + '<p><a href="/nyc/beef-tallow-restaurants/">Beef tallow restaurants</a> · <a href="/nyc/no-seed-oil-restaurants/">No seed oil restaurants</a> · <a href="/nyc/fryer-oil-nyc-restaurants/">What NYC restaurants fry in</a></p>')
    urls.append((path, "0.8"))
    cat_links.append((slug, h1.replace(" in NYC", "")))

# ---------- restaurants whose listings say they will work with a seed oil allergy (from listing data) ----------
path = "/nyc/restaurants-that-accommodate-seed-oil-allergy/"
ac_ids = ["cookshop", "estela", "red-rooster-harlem", "olea", "brasserie-boulud", "lincontro-by-rocco", "levanto"]
ac = [by_id[i] for i in ac_ids if i in by_id]
if len(ac) >= 3:
    ac_names = ", ".join(r["name"] for r in ac)
    page(path,
         f"NYC Restaurants That Work With a Seed Oil Allergy ({len(ac)}) | SeedOilFree",
         f"{len(ac)} NYC restaurants told us they can work with a seed oil allergy: {ac_names}. Each is partial, with exactly what they said. Updated {TODAY}.",
         "NYC Restaurants That Said They Can Work With a Seed Oil Allergy",
         f"These {len(ac)} NYC restaurants told us they can adjust at least some dishes for a seed oil allergy. None is listed as seed-oil-free: every one is labeled PARTIAL because the fryer or some dishes still use seed oil. Each answer is shown as the restaurant gave it, and none is verified in the kitchen. Last updated {TODAY}.",
         "\n".join(card(r) for r in ac),
         [{"@type": "ItemList", "name": "NYC restaurants that said they can work with a seed oil allergy",
           "itemListElement": [{"@type": "ListItem", "position": i + 1, "item": rest_ld(r)} for i, r in enumerate(ac)]}],
         [("Home", "/"), ("Restaurants that work with a seed oil allergy", path)],
         [("Which NYC restaurants said they can work with a seed oil allergy?",
           f"{ac_names}. Each is labeled PARTIAL, not seed-oil-free, because the fryer or some dishes still use seed oil."),
          ("What did each restaurant say?",
           "Cookshop said the fryer uses canola oil but a meal without seed oils is still possible, so ask your server which dishes can be cooked another way. Estela said it can omit canola and sunflower oils from most dishes but not all, and cannot guarantee zero cross-contamination because seed oils are used in the pans. Red Rooster Harlem asked that you tell your server about your allergy when you arrive. Olea said a few items can be made with only olive oil on request, such as the branzino or sauteed Arctic char, and warned the selection is limited. Levanto said it barely uses seed oils and will use clean tools to avoid cross-contamination, without saying which dishes. Brasserie Boulud said the chef can prepare certain sautéed dishes in olive oil instead, but not deep-fried dishes. L'incontro by Rocco told a diner in person that it can accommodate a seed oil allergy even though the fryer uses vegetable oil."),
          ("Which of these have a seed oil fryer?",
           "Cookshop (canola), Olea (pure canola), Brasserie Boulud (canola and vegetable oil) and L'incontro by Rocco (vegetable oil) told us about their fryers. Skip fried items at those four. The other listings did not name a fryer oil."),
          ("Are any of these verified in person?",
           "No. Six were confirmed with the restaurant by email, and L'incontro by Rocco was confirmed in person by a diner. None is verified in the kitchen. Listings can change, so tell the staff about your allergy when you order.")],
         extra_html=labels_html() + '<p><a href="/nyc/restaurants-that-use-canola-oil/">Restaurants that use canola oil</a> · <a href="/nyc/no-seed-oil-restaurants/">NYC restaurants listed as seed-oil-free</a> · <a href="/guides/questions-to-ask-restaurants/">Questions to ask a restaurant</a> · <a href="/how-we-verify/">How we verify</a></p>')
    urls.append((path, "0.8"))
    cat_links.append(("restaurants-that-accommodate-seed-oil-allergy", "Restaurants that work with a seed oil allergy"))

# ---------- verified in person only (from listing data) ----------
path = "/nyc/verified-seed-oil-free-restaurants/"
vf = [r for r in nyc if r["verified"] and r["status"] == "clean"]
if len(vf) >= 3:
    vf_hoods = sorted({r["hood"] for r in vf})
    vf_names = ", ".join(r["name"] for r in vf)
    vf_tal = [r["name"] for r in vf if "tallow" in r["fat"].lower()]
    vf_olive = [r["name"] for r in vf if "olive oil" in r["fat"].lower()]
    vf_site = [r for r in vf if re.search(r"own website also", r["note"], re.I)]
    def vf_back(r):
        """Anything on record beyond our visit, read from the listing's own note."""
        when = evidence(r)[1]
        return "; ".join(x for x in (f"We visited on {when}" if when else "", "Its own website says the same" if r in vf_site else "",
                                     "Also listed on LocalFats.com" if "LocalFats" in r["note"] else "", "Also reported as certified seed-oil-free" if "certified" in r["note"] else "") if x)
    vf_table = ('<section class="info-section"><h2>More than our word for it</h2><p>We visited every restaurant on this page. For these, you can check more than our visit:</p><ul>'
                + "".join(f'<li><a href="{url_for("restaurants", r["id"])}">{e(r["name"])}</a>: {e(vf_back(r))}.</li>' for r in sorted(vf, key=lambda r: r["name"]) if vf_back(r))
                + '</ul><p>Want to see for yourself? Ask the staff what the kitchen cooks with. <a href="/how-we-verify/">How we verify</a></p></section>')
    page(path,
         f"Verified Seed Oil Free Restaurants in NYC ({len(vf)} Visited) | SeedOilFree",
         f"{len(vf)} NYC restaurants we verified in person and list as seed-oil-free, across {len(vf_hoods)} neighborhoods. Each listing says what it cooks in. Updated {TODAY}.",
         "Verified Seed Oil Free Restaurants in NYC",
         f"{len(vf)} NYC restaurants we visited and list as seed-oil-free, in {len(vf_hoods)} neighborhoods. This page leaves out anything we only know from reviews, press or a phone call. Kitchens change suppliers, so confirm with the restaurant before you go. Last updated {TODAY}.",
         "\n".join(card(r) for r in sorted(vf, key=lambda r: (r["hood"], r["name"]))),
         [{"@type": "ItemList", "name": "Verified seed oil free restaurants in NYC",
           "itemListElement": [{"@type": "ListItem", "position": i + 1, "item": rest_ld(r)} for i, r in enumerate(vf)]}],
         [("Home", "/"), ("Verified seed oil free restaurants", path)],
         [("Which NYC restaurants are verified seed-oil-free?",
           f"SeedOilFree lists {len(vf)} that we verified in person: {vf_names}. Each listing says what the kitchen cooks in."),
          ("What does verified in person mean?",
           "It means we visited and checked what the kitchen cooks in. It is stronger than Confirmed (the restaurant told us by phone or email) and Reported (public sources say so and we have not confirmed it). This page includes only verified listings."),
          ("Which neighborhoods are they in?", ", ".join(vf_hoods) + "."),
          ("Which NYC restaurants genuinely cook without seed oils and can prove it?",
           f"We visited all {len(vf)} on this page. " + (f"{' and '.join(r['name'] for r in vf_site)} also say so on their own websites. " if len(vf_site) == 2 else "")
           + "The best proof is still asking to see what the kitchen cooks with. This page also shows which ones have a second source."),
          ("Which of these name beef tallow or olive oil?",
           "Beef tallow: " + ", ".join(vf_tal) + ". Olive oil: " + ", ".join(vf_olive) + ". Other listings name butter, ghee or say fully seed-oil-free; see each card."),
          ("Can a verified listing still change?",
           "Yes. Kitchens change suppliers and menus, so tell the staff about your preference when you order.")],
         extra_html=vf_table + glance_html(vf, "this list") + labels_html() + '<p><a href="/nyc/no-seed-oil-restaurants/">NYC restaurants listed as seed-oil-free</a> · <a href="/nyc/manhattan/">Manhattan</a> · <a href="/guides/questions-to-ask-restaurants/">Questions to ask a restaurant</a> · <a href="/how-we-verify/">How we verify</a></p>')
    urls.append((path, "0.8"))
    cat_links.append(("verified-seed-oil-free-restaurants", "Verified seed oil free restaurants"))

# ---------- fryer oil by restaurant (only listings whose own text names the fryer or fries) ----------
path = "/nyc/fryer-oil-nyc-restaurants/"
FR_GROUPS = [
    ("Animal fat: beef tallow, beef fat or duck fat",
     ["burgerhead", "smasha", "springy-burgers", "massis", "pubkey", "popeyes-upper-east-side", "the-binc", "balthazar", "dynamo-room", "raouls", "berks-bar"]),
    ("Cultured, fruit or avocado oils",
     ["santo-taco", "hudson-clearwater", "creamline", "metro-marche", "coqodaq"]),
    ("Canola, vegetable, soybean or sunflower oil",
     ["cookshop", "olea", "cafe-luxembourg", "oxomoco", "russ-and-daughters-cafe", "olio-e-piu", "7th-street-burger",
      "sarabeths-central-park-south", "wolfgangs-steakhouse-park-ave", "lincontro-by-rocco", "bar-pitti", "brasserie-boulud", "boucherie-west-village", "iara", "win-son"]),
]
fr_groups = [(t, [by_id[i] for i in ids if i in by_id]) for t, ids in FR_GROUPS]
fr_all = [r for _, g in fr_groups for r in g]
if len(fr_all) >= 3:
    def fr_status(r):
        if r["unknown"]:
            return "Unconfirmed"
        if r["uses_seed_oil"]:
            return "Uses seed oil"
        if r["status"] == "clean":
            return "Seed-oil-free, verified in person" if r["verified"] else "Seed-oil-free, " + ("confirmed by the restaurant" if r["confirmed"] else "reported")
        return "Partial"
    def fr_table(g):
        rows_ = "".join(
            f'<tr><td style="padding:8px;border-bottom:1px solid #ddd"><a href="/restaurants/{r["id"]}/">{e(r["name"])}</a><br><span style="font-size:12px;opacity:.7">{e(r["hood"])}</span></td>'
            f'<td style="padding:8px;border-bottom:1px solid #ddd">{e(r["fat"])}</td>'
            f'<td style="padding:8px;border-bottom:1px solid #ddd">{e(fr_status(r))}</td></tr>' for r in sorted(g, key=rank))
        return ('<div style="overflow-x:auto"><table style="width:100%;border-collapse:collapse;font-size:14px"><thead><tr>'
                '<th style="text-align:left;padding:8px;border-bottom:2px solid #999">Restaurant</th>'
                '<th style="text-align:left;padding:8px;border-bottom:2px solid #999">Fryer or fries, as listed</th>'
                '<th style="text-align:left;padding:8px;border-bottom:2px solid #999">Listing status</th></tr></thead><tbody>' + rows_ + '</tbody></table></div>')
    fr_body = "".join(f'<section class="info-section"><h2>{e(t)} ({len(g)})</h2>{fr_table(g)}</section>' for t, g in fr_groups if g)
    g_an, g_cu, g_sd = (len(g) for _, g in fr_groups)
    page(path,
         f"What Oil Do NYC Restaurants Fry In? {len(fr_all)} Listings | SeedOilFree",
         f"{len(fr_all)} NYC restaurants and what we have on their fryer or fries: {g_an} animal fat, {g_cu} cultured or avocado oil, {g_sd} canola, vegetable, soybean or sunflower oil. Updated {TODAY}.",
         "What Oil Do NYC Restaurants Fry In?",
         f"For {len(fr_all)} NYC restaurants, our listings say what the fryer or the fries are cooked in: {g_an} name beef tallow, beef fat or duck fat, {g_cu} name a cultured, fruit or avocado oil, and {g_sd} name canola, vegetable, soybean or sunflower oil. {sum(told_us(r) for r in fr_all)} of them told us directly and the rest are reported. {sum(r["verified"] for r in fr_all) or "None"} of the {len(fr_all)} are verified in person, and some cover the fries only, so ask the kitchen. Last updated {TODAY}.",
         fr_body,
         [{"@type": "ItemList", "name": "Fryer oil at NYC restaurants",
           "itemListElement": [{"@type": "ListItem", "position": i + 1, "item": rest_ld(r)} for i, r in enumerate(fr_all)]}],
         [("Home", "/"), ("Fryer oil at NYC restaurants", path)],
         [("Which NYC restaurants fry in beef tallow?",
           "Our listings name beef tallow or beef fat for the fries or fryer at " + ", ".join(r["name"] for r in fr_groups[0][1] if "duck" not in r["fat"].lower()) + ". Berks Bar and Raoul's list duck fat fries. Several cover the fries only, and none of these is verified in person."),
          ("Which NYC restaurants fry in canola, vegetable or soybean oil?",
           "Our listings name these oils for the fryer or fries at " + ", ".join(r["name"] for r in fr_groups[2][1]) + ". They are listed as partial or as using seed oil, never as seed-oil-free. Several told us so in their own email replies; others are reported."),
          ("Is a restaurant with a tallow fryer seed-oil-free?",
           "Not necessarily. Many of these listings cover the fries or the fryer only, and the listing says when we have not checked the rest of the menu. Ask about the pan, the sauces and the dressings."),
          ("How do you know what each fryer uses?",
           "From the restaurant's own reply, its menu, or published reports, as each listing says. Verified in person means we visited; confirmed by the restaurant means they told us directly; reported means we have not confirmed it yet. Kitchens change oils, so ask when you order.")],
         extra_html=labels_html() + '<p><a href="/nyc/beef-tallow-restaurants/">Beef tallow restaurants</a> · <a href="/nyc/tallow-and-duck-fat-fries/">Tallow and duck fat fries</a> · <a href="/nyc/restaurants-that-use-canola-oil/">Restaurants that use canola oil</a> · <a href="/nyc/restaurants-that-use-soybean-or-vegetable-oil/">Soybean or vegetable oil</a> · <a href="/guides/questions-to-ask-restaurants/">Questions to ask a restaurant</a> · <a href="/how-we-verify/">How we verify</a></p>')
    urls.append((path, "0.8"))
    cat_links.append(("fryer-oil-nyc-restaurants", "Fryer oil at NYC restaurants"))

# ---------- Restaurant Week (dates from nyctourism.com/rw, checked 2026-12-26; no participation claims) ----------
path = "/nyc/restaurant-week-seed-oils/"
RW_IDS = ["lusardis", "hearth", "ecce", "frena", "daddies", "4-charles-prime-rib", "cote-korean-steakhouse", "motek", "pil-pil", "loi-estiatorio"]
rw = sorted((by_id[i] for i in RW_IDS if i in by_id and by_id[i]["status"] == "clean" and (by_id[i]["verified"] or by_id[i]["confirmed"])), key=rank)
if len(rw) >= 3:
    rw_v = sum(r["verified"] for r in rw)
    page(path,
         "NYC Restaurant Week 2027 Without Seed Oils: How to Book | SeedOilFree",
         "Restaurant Week runs January 19 to February 11, 2027, and booking opens January 6 at 10 AM. What to ask about the oil, and places to check first.",
         "NYC Restaurant Week 2027 Without Seed Oils",
         f"NYC Restaurant Week runs January 19 to February 11, 2027. Reservations open January 6 at 10 AM ET, when the official restaurant list goes up. A set menu gives you fewer choices, so ask about the oil before you book. Below are the questions and {len(rw)} sit-down places from our directory to look for on the list.",
         "\n".join(card(r) for r in rw),
         [{"@type": "ItemList", "name": "Sit-down NYC restaurants listed as cooking without seed oils",
           "itemListElement": [{"@type": "ListItem", "position": i + 1, "item": rest_ld(r)} for i, r in enumerate(rw)]}],
         [("Home", "/"), ("Restaurant Week 2027", path)],
         [("When is NYC Restaurant Week winter 2027?", "January 19 to February 11, 2027. Reservations open January 6 at 10 AM ET. Saturdays are excluded and Sundays are optional for restaurants, according to NYC Tourism."),
          ("Are these restaurants taking part in Restaurant Week?", "We do not know yet. The official list opens January 6. These are places from our directory that we verified in person or that confirmed with us, so check the list for them."),
          ("What should I ask before booking a set menu?", "Ask what the kitchen fries in, what it sears and sautés with, and what is in the dressings and sauces. Then ask whether the set menu can be made without canola, soybean or vegetable oil.")],
         extra_html='<section class="info-section"><h2>Send this before you book</h2><p>"Hi, I would like to book for Restaurant Week. Which dishes on the set menu are cooked without canola, soybean or vegetable oil? Is anything finished or dressed with them?"</p><p>Ask by email or in the reservation note, a day or more ahead, so the kitchen has time to answer.</p></section>'
         + f'<section class="info-section"><h2>How we picked these</h2><p>{rw_v} of the {len(rw)} are verified in person and {len(rw) - rw_v} told us directly. We do not say any of them is taking part. Check the <a href="https://www.nyctourism.com/rw" target="_blank" rel="noopener">official Restaurant Week page</a> from January 6.</p></section>'
         + labels_html() + '<p><a href="/nyc/restaurants-we-asked/">What restaurants told us</a> · <a href="/nyc/fryer-oil-nyc-restaurants/">What they fry in</a> · <a href="/guides/questions-to-ask-restaurants/">All the questions to ask</a></p>')
    urls.append((path, "0.8"))
    cat_links.insert(0, ("restaurant-week-seed-oils", "Restaurant Week 2027"))

# ---------- for restaurants (free badge and sticker) ----------
path = "/for-restaurants/"
fr_body = """<section class="info-section"><h2>Free, and it never changes your label</h2>
<p>If your restaurant is listed on SeedOilFree.io, you are welcome to show it. There is no cost, no sign-up and no paid placement. Showing the badge does not change how we label you: the label stays verified in person, confirmed by the restaurant, or reported, and it follows what the kitchen actually cooks in.</p>
<p>The badge is meant for restaurants whose listing you are happy with. If anything on your listing is out of date, tell us and we will correct it with the date.</p></section>
<section class="info-section"><h2>Window sticker with a QR code</h2>
<p>Print it at about 4 by 4 inches. The QR code opens SeedOilFree.io so guests can see how each NYC restaurant is labeled.</p>
<p><a href="/assets/badge/seedoilfree-window-sticker.png" download>Download the window sticker (PNG)</a></p>
<p><img src="/assets/badge/seedoilfree-window-sticker.png" alt="Listed on SeedOilFree.io window sticker with QR code" width="240" height="240" loading="lazy"></p></section>
<section class="info-section"><h2>Badge for your website</h2>
<p><img src="/assets/badge/seedoilfree-listed-badge.png" alt="Listed on SeedOilFree.io" width="300" height="80" loading="lazy"></p>
<p>Copy this into your site, and swap in your listing page:</p>
<p><code style="display:block;white-space:pre-wrap;overflow-wrap:anywhere">&lt;a href="https://seedoilfree.io/"&gt;&lt;img src="https://seedoilfree.io/assets/badge/seedoilfree-listed-badge.png" alt="Listed on SeedOilFree.io" width="300"&gt;&lt;/a&gt;</code></p></section>
<section class="info-section"><h2>Not listed yet, or want a correction?</h2>
<p>Send us the restaurant name, neighborhood and what the kitchen cooks in through the <a href="%s" target="_blank" rel="noopener">submission form</a>. We label every listing by how we know, and we list restaurants that use some seed oil too, with exactly what they told us.</p></section>""" % FORM
page(path,
     "For Restaurants: Free Listed on SeedOilFree.io Badge and Sticker",
     "Free window sticker with a QR code and a website badge for restaurants listed on SeedOilFree.io. No cost, no paid placement, labels never change.",
     "For Restaurants Listed on SeedOilFree.io",
     "A free window sticker and website badge for listed restaurants. No cost and no paid placement, and your label stays based on what your kitchen cooks in.",
     fr_body, [], [("Home", "/"), ("For restaurants", path)],
     [("Does the badge cost anything?", "No. The sticker and badge are free, and SeedOilFree.io has no paid placement."),
      ("Does showing the badge change our label?", "No. Labels depend only on what the kitchen cooks in and how we know: verified in person, confirmed by the restaurant, or reported.")],
     nl=False)
urls.append((path, "0.5"))
cat_links.append(("../for-restaurants", "For restaurants"))

# ---------- press ----------
path = "/press/"
n_ver = sum(1 for r in nyc if r["verified"])
n_conf = sum(1 for r in nyc if r["confirmed"])
n_rep = sum(1 for r in nyc if r["status"] == "clean") - n_ver - n_conf
# Email outreach counts: counted from Gmail on 2026-12-16 (threads with subject "allergy to oils", restaurants only).
EM_KITCHENS = 44      # distinct kitchen addresses emailed (a non-restaurant test thread excluded)
EM_BOUNCED = 2        # delivery failures
EM_REPLIED = 19       # replied with an answer about their oils
EM_CLEAN = 2          # Pil Pil, Loi
EM_NOT_CLEAN = EM_REPLIED - EM_CLEAN
def _ex(rid):
    r = next((x for x in nyc if x["id"] == rid), None)
    return f'<li><strong>{e(r["name"])}</strong>: {e(r["fat"])}. <a href="{url_for("restaurants", r["id"])}">Listing</a></li>' if r else ""
press_body = f"""<section class="info-section"><h2>What SeedOilFree.io is</h2>
<p>SeedOilFree.io is a free directory of New York City restaurants and what they cook in. There is no paid placement and no sponsored listings, and money never touches a label. Every listing says how we know what it says.</p></section>
<section class="info-section"><h2>How the labels work</h2>
<p><strong>Verified in person</strong>: we visited and checked. <strong>Confirmed by the restaurant</strong>: the restaurant told us directly by phone or email, and we have not visited. <strong>Reported</strong>: public sources say so and we have not confirmed it yet. Listings also carry CLEAN, PARTIAL or HACK ONLY, and restaurants that use seed oil are listed too, with who said so. <a href="/how-we-verify/">How we verify</a></p></section>
<section class="info-section"><h2>The numbers</h2>
<p>As of {TODAY}, the directory lists {len(nyc)} independent NYC restaurants: {n_ver} verified in person, {n_conf} confirmed by the restaurant as seed-oil-free, {n_rep} reported as seed-oil-free, and {len(nyc) - n_ver - n_conf - n_rep} that are partial, use seed oil or are unconfirmed. In all, {n_told} listings we have not visited rest on what the restaurant told us; {n_other} still rest on other sources. It also has {len(chains)} chain restaurant guides.</p></section>
<section class="info-section"><h2>The headline finding: we asked NYC kitchens what is in the fryer</h2>
<p>We emailed more than 40 NYC kitchens ({EM_KITCHENS} addresses, {EM_BOUNCED} of which bounced) with the same short question about seed oils like canola and vegetable oil: do you use them in the fryer, sauté or with your dishes? (Our early emails said we had an allergy to them. That was inaccurate and we no longer send it; newer emails say who we are.) Counted from our sent mail on December 16, 2026, {EM_REPLIED} gave an answer about their oils, a little under half. One more replied that it was checking with the kitchen.</p>
<p>Of the {EM_REPLIED} that answered, {EM_CLEAN} (Pil Pil and Loi) cook without seed oils and {EM_NOT_CLEAN} were not clean: seed oil in the fryer or in some dishes, or cross-contamination they could not rule out. Replies we list appear with the kitchen's own wording, including the ones that use seed oil. The takeaway for diners: ask before you book, because the answer varies by kitchen.</p></section>
<section class="info-section"><h2>Examples of how replies appear on listings</h2>
<p>These lines are our summaries of what each kitchen told us, not direct quotes.</p>
<ul>{_ex("cookshop")}{_ex("wolfgangs-steakhouse-park-ave")}{_ex("boucherie-west-village")}</ul></section>
<section class="info-section"><h2>Contact</h2>
<p>Press and corrections: <a href="mailto:maxholm21@gmail.com">maxholm21@gmail.com</a>. Restaurants can ask for a correction with the date, or see <a href="/for-restaurants/">the free badge and sticker</a>.</p></section>
<section class="info-section"><h2>Links</h2>
<p class="navlinks"><a href="/nyc/restaurants-we-asked/">Every answer, by restaurant</a> <a href="/">All NYC listings</a> <a href="/how-we-verify/">How we verify</a> <a href="/nyc/no-seed-oil-restaurants/">No seed oil restaurants in NYC</a> <a href="/free-guide/">Free eat-out cheat sheet</a> <a href="/newsletter/">The Oil Report</a> <a href="/for-restaurants/">For restaurants</a></p></section>"""
page(path,
     "Press: SeedOilFree.io, the Free NYC Seed Oil Free Restaurant Directory",
     f"Press facts for SeedOilFree.io: free directory, no paid placement, how labels work, {len(nyc)} NYC listings and what we found when we emailed NYC kitchens about their oils.",
     "Press",
     "Facts and numbers for journalists and bloggers covering SeedOilFree.io, a free NYC directory with no paid placement.",
     press_body, [], [("Home", "/"), ("Press", path)],
     [("Is SeedOilFree.io free?", "Yes. The directory is free and has no paid placement. Money never affects a label."),
      ("How do you label restaurants?", "Verified in person, confirmed by the restaurant, or reported for seed-oil-free listings. Partial, uses seed oil and unconfirmed labels are never counted as seed-oil-free. Each listing shows which one applies."),
      ("How do I contact SeedOilFree.io?", "Email maxholm21@gmail.com.")])
urls.append((path, "0.5"))

path = "/about/"
about_body = f"""<section class="info-section"><h2>How this started</h2>
<p>I'm Max, and I run SeedOilFree.io.</p>
<p>My wife was pregnant, seed oils were making her nauseous, and we needed restaurants where we could both eat. So we started a shared doc of places that cook with clean oils.</p>
<p>Calling restaurants one by one got to be too much. I figured, why not build a website and let other people add what they know? That is what this is.</p>
<p>That was our own experience, not medical advice.</p></section>
<section class="info-section"><h2>Where it stands today</h2>
<p>The site lists {len(nyc)} independent NYC restaurants. We checked {n_ver} in person. Another {n_told} rest on what the restaurant told us. The other {n_other} come from other sources or are still unconfirmed, and each listing says which. <a href="/how-we-verify/">How we verify</a></p></section>
<section class="info-section"><h2>What I promise</h2><ul>
<li>Nobody can pay to be listed or to change a label.</li>
<li>Restaurants that use seed oil are listed too, so you know before you go.</li>
<li>When we get one wrong, we fix it and say so on the <a href="/updates/">updates page</a>.</li></ul></section>
<section class="info-section"><h2>Help add to it</h2>
<p>Asked a restaurant what it cooks with? <a href="{FORM}" target="_blank" rel="noopener">Tell me what they said</a> and I will check it. Run a restaurant? <a href="/for-restaurants/">Start here</a>.</p></section>"""
page(path, "About SeedOilFree.io: Who Runs It and Why", "SeedOilFree.io is run by Max, who started it as a shared doc of NYC restaurants he and his wife could eat at. Free, with no paid placement.",
     "About SeedOilFree.io", "Who runs this site, why it exists, and how far you can trust it.",
     about_body, [], [("Home", "/"), ("About", path)])
urls.append((path, "0.5"))

cat_links.append(("../press", "Press"))

# ---------- restaurants we asked (the linkable answer list) ----------
asked = [r for r in nyc if not r["verified"] and (r["confirmed"] or re.search(r"confirmed with the restaurant", r["loc"], re.I))]
a_clean = [r for r in asked if r["status"] == "clean"]
a_part = [r for r in asked if r["status"] != "clean" and not r["uses_seed_oil"]]
a_uses = [r for r in asked if r["uses_seed_oil"]]


def _answers(title, intro, items):
    if not items:
        return ""
    lis = "".join(f'<li><a href="{url_for("restaurants", r["id"])}"><strong>{e(r["name"])}</strong></a> ({e(r["hood"])}): {e(r["fat"])}</li>'
                  for r in sorted(items, key=lambda r: r["name"]))
    return f'<section class="info-section"><h2>{title} ({len(items)})</h2><p>{intro}</p><ul>{lis}</ul></section>'


path = "/nyc/restaurants-we-asked/"
page(path,
     f"What Oil Do NYC Restaurants Cook With? {len(asked)} Answered | SeedOilFree",
     f"We asked NYC restaurants what oil they cook with. {len(asked)} answers, listed by name: {len(a_clean)} cook without seed oils, {len(a_part)} partial, {len(a_uses)} use seed oil.",
     "What Oil Do NYC Restaurants Cook With? We Asked",
     f"{len(asked)} NYC restaurants told us what they cook in, by email, by phone or in person. {len(a_clean)} said they cook without seed oils, {len(a_part)} are partial and {len(a_uses)} use seed oil. Every answer is below. Updated {TODAY}.",
     "",
     [], [("Home", "/"), ("Restaurants we asked", path)],
     [("What oil do most NYC restaurants cook with?",
       f"We can only speak for the ones that answered us. Of {len(asked)} listed here, {len(a_clean)} told us they cook without seed oils. The others named canola, soybean, vegetable or another oil, or said only some dishes can be made without it."),
      ("How did you ask?", "Mostly by email, with the same short question about canola and vegetable oil in the fryer, the sauté pan and the dishes. A few answers came by phone or in person. The answers are the restaurants' own and we have not verified these kitchens."),
      ("Can I use this list?", "Yes. Please credit SeedOilFree.io and link to this page, because answers change when kitchens change suppliers.")],
     extra_html=_answers("Told us they cook without seed oils", "Confirmed by the restaurant, not yet verified in person.", a_clean)
     + _answers("Partial: ask before you order", "Seed oil in the fryer or in some dishes. Open a listing to see what can be adjusted.", a_part)
     + _answers("Uses seed oil", "Listed so you know before you go. Open a listing to see what the kitchen told us.", a_uses)
     + '<section class="info-section"><h2>Places we checked ourselves</h2><p><a href="/nyc/verified-seed-oil-free-restaurants/">See the restaurants we verified in person</a>, or <a href="/guides/questions-to-ask-restaurants/">copy the questions to ask</a>.</p></section>')
urls.append((path, "0.9"))
cat_links.insert(0, ("restaurants-we-asked", "Restaurants we asked"))

# ---------- monthly data story (numbers counted from the outreach inbox on 2027-01-01; fixed snapshot, update monthly) ----------
ds_path = "/nyc/what-nyc-kitchens-told-us-january-2027/"
_td = 'style="padding:6px 8px 6px 0"'
def _ds_table(head, rows_, note=""):
    return ('<div style="overflow-x:auto"><table style="width:100%;border-collapse:collapse;font-size:14px"><thead><tr>'
            + "".join(f'<th align="left" style="padding:6px 8px 6px 0">{h}</th>' for h in head) + '</tr></thead><tbody>'
            + "".join("<tr>" + "".join(f'<td {_td}>{c}</td>' for c in r_) + "</tr>" for r_ in rows_)
            + "</tbody></table></div>" + (f'<p style="font-size:13px">{note}</p>' if note else ""))
ds_html = (
 '<section class="info-section"><h2>The short version</h2>'
 '<p>Of 34 NYC kitchens that answered us, 4 said they cook without seed oils, 2 said the fryer is the only place they use them, and 18 said they use them beyond the fryer. Another 4 said they could not accommodate a seed oil request and 6 did not name an oil. These are the restaurants\' own answers. We have not checked them in the kitchen unless a listing says <a href="/how-we-verify/">verified in person</a>.</p></section>'
 '<section class="info-section"><h2>How many we asked and how many answered</h2>'
 + _ds_table(["", "Emails sent", "Delivered", "Answered", "Share answered"],
     [["Everyone, Nov 21 to Dec 31, 2026", "153", "149", "34", "23%"],
      ["Sent Dec 24 or earlier (at least a week old)", "71", "69", "34", "49%"],
      ["Sent Dec 25 to Dec 31 (under a week old)", "82", "80", "0", "0% so far"]],
     "Four addresses bounced. Automatic replies, reservation auto-answers and messages that named no oil are not counted as answers. The newest emails have had little time to be answered, so the overall 23% understates how many kitchens reply.")
 + '</section>'
 '<section class="info-section"><h2>What the 34 answers said</h2>'
 + _ds_table(["What the kitchen told us", "Kitchens", "Share"],
     [["No seed oils named (one answer covers only its pizzas and salads)", "4", "12%"],
      ["Seed oil in the fryer only", "2", "6%"],
      ["Seed oil in the fryer and beyond it, sometimes with an offer to adjust some dishes", "18", "53%"],
      ["Said they could not accommodate, or do not recommend their menu", "4", "12%"],
      ["Did not name an oil, or answered for part of the menu", "6", "18%"]],
     "Shares are rounded. Labels are ours, based on the wording of each reply. Each restaurant\'s wording is on <a href=\"/nyc/restaurants-we-asked/\">its listing</a>.")
 + '</section>'
 '<section class="info-section"><h2>By borough</h2>'
 + _ds_table(["Where", "Answers", "No seed oils", "Fryer only", "Uses seed oil", "Could not accommodate", "Unclear"],
     [["Manhattan", "25", "4", "2", "12", "3", "4"],
      ["Brooklyn", "4", "0", "0", "4", "0", "0"],
      ["Queens, Bronx, Staten Island", "0", "0", "0", "0", "0", "0"],
      ["Not tagged in the directory", "5", "0", "0", "2", "1", "2"]],
     "Boroughs come from our directory listings. Five answering restaurants are not in the directory yet, so we did not tag them. Brooklyn is only 4 answers and we have no answers at all from the other three boroughs, so read this as a description of who replied and not as a comparison of boroughs. We did not tag every unanswered email by borough, so we cannot give reply rates by borough.")
 + '</section>'
 '<section class="info-section"><h2>By cuisine</h2>'
 '<p>Only one group reached 5 answers. Of 5 French-style brasseries and bistros that answered (our label, from the restaurant\'s name and menu), all 5 said they use seed oils. Every other cuisine group had fewer than 5 answers, so we do not split them out.</p></section>'
 '<section class="info-section"><h2>What to take from it</h2><ul>'
 '<li>Asking works. Roughly half the kitchens we emailed at least a week ago wrote back.</li>'
 '<li>Seed oil beyond the fryer was the most common answer (18 of 34). A kitchen that says the fryer is fine may still use canola or soybean oil in the sauté pan or dressings, so ask about each separately.</li>'
 '<li>Only 2 kitchens told us the fryer was the only place. Ask about the fryer, the sauté pan and the dressings one at a time.</li>'
 '<li>About 1 in 8 answers was a clear no seed oils. Those are the listings you can <a href="/nyc/no-seed-oil-restaurants/">browse here</a>, each labeled by how we know.</li>'
 '<li>Almost all the answers came from Manhattan. We have none from Queens, the Bronx or Staten Island, so this data says nothing about them.</li></ul></section>'
 '<section class="info-section"><h2>How we counted (methodology)</h2><ul>'
 '<li>Source: our outreach inbox, counted on January 1, 2027. We counted the first email to each restaurant address, Nov 21 to Dec 31, 2026. We left out non-restaurant addresses and one restaurant outside NYC.</li>'
 '<li>Two wordings were used. From Nov 21 to Dec 22 the email asked as a diner with a seed oil allergy. Since Dec 22 it says we run SeedOilFree.io and asks what the kitchen cooks in. The newer wording has 1 answer so far, and most of those emails are under a week old, so we cannot yet compare the two.</li>'
 '<li>A follow-up is sent once if there is no answer. An answer after the follow-up counts as one answer.</li>'
 '<li>Answers are self-reported, in the kitchen\'s or staff\'s own words, and we did not verify them unless a listing says so. Replies from a reservations team may not reflect every dish.</li>'
 '<li>This is a small sample of restaurants that chose to reply, found in our outreach. It is not a survey of NYC restaurants and we make no claim about all NYC kitchens.</li>'
 '<li>Replies that arrived outside the original email thread may be missed, so 34 is a minimum.</li>'
 '<li>The <a href="/nyc/restaurants-we-asked/">restaurants we asked</a> page counts only answers already listed in the directory, so its numbers are smaller.</li></ul></section>'
 '<section class="info-section"><p><a href="/nyc/restaurants-we-asked/">Every answer, by restaurant</a> <a href="/guides/questions-to-ask-restaurants/">Questions to ask</a> <a href="/how-we-verify/">How we verify</a> <a href="/press/">Press</a></p></section>')
page(ds_path,
     "What NYC Kitchens Told Us About Seed Oils, January 2027",
     "We emailed 153 NYC kitchens and 34 answered: 4 cook without seed oils, 2 use them only in the fryer, 18 beyond it. Counts, limits and methodology.",
     "What NYC Kitchens Told Us About Seed Oils, January 2027",
     "We emailed 153 NYC restaurants from Nov 21 to Dec 31, 2026 and asked what they cook in. 34 answered. Here is what they said, with the limits of the data. Counted January 1, 2027.",
     "", [{"@type": "Article", "headline": "What NYC Kitchens Told Us About Seed Oils, January 2027", "url": SITE + ds_path, "dateModified": TODAY,
           "author": {"@type": "Organization", "name": "SeedOilFree.io"}}],
     [("Home", "/"), ("What NYC kitchens told us, January 2027", ds_path)],
     [("How many NYC kitchens said they cook without seed oils?", "4 of the 34 that answered us by Dec 31, 2026 named no seed oils. 18 said they use them beyond the fryer. This is a small, self-reported sample and not a survey of all NYC restaurants."),
      ("How did you collect this?", "We emailed restaurants a short question about the oil in their fryer, sauté pan and dressings, and counted the replies in our inbox. Answers are the restaurants' own and are not verified unless a listing says so.")],
     extra_html=ds_html)
urls.append((ds_path, "0.7"))

# ---------- free oil lookup: any listed restaurant or chain, or a ready-made message to ask one we do not have ----------
path = "/what-oil/"
PLACES = json.loads((ROOT / "what-oil" / "places.json").read_text(encoding="utf-8"))["places"]  # made by build_places.py
assert {p[4] for p in PLACES if p[4]} <= set(chain_by_id), "places.json names a chain we have no guide for"
n_places, n_chain_loc = len(PLACES) // 1000 * 1000, sum(bool(p[4]) for p in PLACES) // 100 * 100
_street = lambda r: (re.search(r"\((\d+ [^)]*)\)", r["loc"]) or [0, ""])[1]
look = [dict(a=_street(r), n=r["name"], h=r["hood"] or "", u=url_for("restaurants", r["id"]), v=verdict(r), o=r["fat"].rstrip("."), s=evidence(r)[0], d=evidence(r)[1]) for r in sorted(nyc, key=rank)]
look += [dict(c=r["id"], n=r["name"], h="Chain", u=url_for("chains", r["id"]), v=chain_verdict(r), o=chain_oil(r),
              s="Checked in person by SeedOilFree" if r["verified"] else "Public information, not checked in person", d="") for r in sorted(chains, key=lambda r: r["name"])]
look_json = json.dumps(look, ensure_ascii=False).replace("<", "\\u003c")
look_html = """<style>
  .lk input { width: 100%; box-sizing: border-box; padding: 14px 16px; border: 1px solid var(--line); border-radius: 12px; font: inherit; font-size: 17px; background: var(--card); color: var(--ink); }
  .lk label { display: block; font-weight: 700; margin: 0 0 8px; }
  .lk-hit { border: 1px solid var(--line); border-radius: 20px; background: var(--card); padding: 18px 20px; margin: 12px 0 0; }
  .lk-hit p { margin: 0 0 6px; }
  .lk-msg { white-space: pre-wrap; background: var(--sage-soft); border-radius: 10px; padding: 12px 14px; margin: 8px 0; }
  .lk button, .lk a.btn { display: inline-flex; align-items: center; min-height: 44px; padding: 8px 16px; margin: 4px 8px 4px 0; border: 0; border-radius: 999px; background: var(--bg-alt); color: var(--ink); font: inherit; font-size: 15px; font-weight: 700; text-decoration: none; cursor: pointer; }
</style>
<section class="info-section lk"><label for="lk-q">Restaurant name</label>
<input id="lk-q" type="search" autocomplete="off" placeholder="Try Balthazar, Keens or Chipotle">
<div id="lk-out" aria-live="polite"></div></section>
<script type="application/json" id="lk-data">@@DATA@@</script>
<script>
(function () {
  var D = JSON.parse(document.getElementById('lk-data').textContent), q = document.getElementById('lk-q'), out = document.getElementById('lk-out'), timer;
  function norm(t) { return t.toLowerCase().normalize('NFD').replace(/[\\u0300-\\u036f]/g, '').replace(/&/g, ' and ').replace(/['\\u2019`]/g, '').replace(/[^a-z0-9]+/g, ' ').trim(); }
  var P = null, asked = false, BY = {};
  D.forEach(function (r) { r.k = norm(r.n); r.w = norm(r.n + ' ' + r.h); if (r.c) BY[r.c] = r; });
  function loadPlaces() {
    if (asked) return; asked = true;
    fetch('/what-oil/places.json').then(function (x) { if (!x.ok) throw 0; return x.json(); }).then(function (j) {
      P = j.places.map(function (p) { return { n: p[0], a: p[1], b: p[2], t: p[3], c: p[4], k: norm(p[0]), w: norm(p[0] + ' ' + p[1] + ' ' + p[2]) }; });
      if (q.value) run();
    }).catch(function () { P = []; if (q.value) run(); });
  }
  function twin(p) { return D.filter(function (r) { return !r.c && (p.k + ' ').indexOf(r.k + ' ') === 0; })[0]; }
  function only(r) { if (r.solo === undefined) r.solo = P.filter(function (p) { return (p.k + ' ').indexOf(r.k + ' ') === 0; }).length < 2; return r.solo; }
  function sameSpot(p, r) { return r.a ? norm(r.a).split(' ')[0] === norm(p.a).split(' ')[0] : only(r); }
  function el(tag, text, cls) { var x = document.createElement(tag); if (text) x.textContent = text; if (cls) x.className = cls; return x; }
  function track(n, p) { try { if (window.gtag) gtag('event', n, p); } catch (e) {} }
  function hit(r) {
    var b = el('div', '', 'lk-hit'), p = el('p'), a = el('a', r.n); a.href = r.u;
    p.appendChild(a); p.appendChild(document.createTextNode(' (' + r.h + ')')); b.appendChild(p);
    p = el('p'); p.appendChild(el('strong', r.v)); b.appendChild(p);
    b.appendChild(el('p', 'Oil on record: ' + r.o));
    b.appendChild(el('p', 'How we know: ' + r.s + (r.d ? ', ' + r.d : '')));
    return b;
  }
  function place(p) {
    var g = p.c && BY[p.c], b;
    if (!g) return ask(p.n, p, twin(p));
    b = el('div', '', 'lk-hit'); var h = el('p'), a = el('a', p.n); a.href = g.u;
    h.appendChild(a); h.appendChild(document.createTextNode(' (' + p.a + ', ' + p.b + ')')); b.appendChild(h);
    h = el('p'); h.appendChild(el('strong', g.v)); b.appendChild(h);
    b.appendChild(el('p', 'Oil on record for the chain: ' + g.o));
    b.appendChild(el('p', 'We have not checked this address.'));
    return b;
  }
  function ask(name, p, T) {
    var b = el('div', '', 'lk-hit'), t = 'Hi! I am hoping to eat at ' + name + ' and I avoid seed oils like canola, soybean and vegetable oil. What do you use in the fryer, and what do you saut\\u00e9 with? Thank you!';
    var lead = 'We have nothing on record for \\u201c' + name + '\\u201d yet, so we will not guess. Ask them with this message:';
    if (p) {
      var h = el('p'); h.appendChild(el('strong', p.n)); h.appendChild(document.createTextNode(' (' + p.a + ', ' + p.b + ')')); b.appendChild(h);
      lead = 'No answer on record for this address yet. Be the first to ask:';
    }
    if (T) { var o = el('p', 'We do have an answer for '), l = el('a', T.n); l.href = T.u; o.appendChild(l); o.appendChild(document.createTextNode(' (' + T.h + '). Other locations can differ.')); b.appendChild(o); if (p && !T.a) lead = 'We did not record an address for that answer, so check with this location:'; }
    b.appendChild(el('p', lead));
    var box = el('div', t, 'lk-msg'); box.hidden = !!p; b.appendChild(box);
    if (p && p.t) { var ph = el('a', 'Call', 'btn'); ph.href = 'tel:+1' + p.t; ph.addEventListener('click', function () { track('lookup_call', { restaurant: name.slice(0, 80) }); }); b.appendChild(ph); }
    var c = el('button', 'Copy message'); c.type = 'button';
    c.addEventListener('click', function () {
      track('lookup_copy', { restaurant: name.slice(0, 80) });
      function ok() { c.textContent = 'Copied'; setTimeout(function () { c.textContent = 'Copy message'; }, 1800); }
      function hand() { box.hidden = false; c.textContent = 'Press and hold the text to copy'; }
      if (navigator.clipboard) navigator.clipboard.writeText(t).then(ok, hand);
      else hand();
    });
    b.appendChild(c);
    var m = el('a', 'Open in email', 'btn'); m.href = 'mailto:?subject=' + encodeURIComponent('Cooking oil question') + '&body=' + encodeURIComponent(t); b.appendChild(m);
    var f = el('a', 'Send us their answer', 'btn'); f.href = '@@FORM@@'; f.target = '_blank'; f.rel = 'noopener'; b.appendChild(f);
    return b;
  }
  function run() {
    var raw = q.value.trim().slice(0, 80), k = norm(raw); out.textContent = '';
    if (k.length < 2) return;
    var words = k.split(' '), hits = D.filter(function (r) { return words.every(function (w) { return (' ' + r.w).indexOf(' ' + w) > -1; }); });
    hits.sort(function (a, b) { return (b.k.indexOf(k) === 0) - (a.k.indexOf(k) === 0); });
    hits.slice(0, 6).forEach(function (r) { out.appendChild(hit(r)); });
    if (hits.length > 6) out.appendChild(el('p', (hits.length - 6) + ' more match. Keep typing to narrow it down.'));
    var more = [];
    if (k.length > 2) {
      loadPlaces();
      if (!P) { if (!hits.length) out.appendChild(el('p', 'Looking through NYC restaurants\\u2026')); }
      else {
        more = P.filter(function (p) { return words.every(function (w) { return (' ' + p.w).indexOf(' ' + w) > -1; }) && !hits.some(function (r) { return !r.c && (p.k + ' ').indexOf(r.k + ' ') === 0 && sameSpot(p, r); }); });
        more.sort(function (a, b) { return (b.k.indexOf(k) === 0) - (a.k.indexOf(k) === 0) || (b.c ? 1 : 0) - (a.c ? 1 : 0); });
        more.slice(0, 5).forEach(function (p) { out.appendChild(place(p)); });
        if (more.length > 5) out.appendChild(el('p', (more.length - 5) + ' more places match. Add the street or borough to narrow it down.'));
        if (!hits.length && !more.length) out.appendChild(ask(raw));
      }
    }
    clearTimeout(timer);
    timer = setTimeout(function () { if (k.length > 2) track('oil_lookup', { search_term: raw, found: hits.length ? 'yes' : more.length ? 'place only' : 'no' }); }, 1200);
  }
  q.addEventListener('focus', loadPlaces);
  q.addEventListener('input', run);
  var start = new URLSearchParams(location.search).get('q'); if (start) { q.value = start; run(); }
})();
</script>""".replace("@@DATA@@", look_json).replace("@@FORM@@", FORM)
look_all = ('<section class="info-section"><h2>Every restaurant with an answer on record</h2><p class="navlinks">'
            + "".join(f'<a href="{url_for("restaurants", r["id"])}">{e(r["name"])}</a>' for r in sorted(nyc, key=lambda r: r["name"]) if not r["unknown"])
            + '</p><h2>Chains</h2><p class="navlinks">' + "".join(f'<a href="{url_for("chains", r["id"])}">{e(r["name"])}</a>' for r in sorted(chains, key=lambda r: r["name"])) + "</p></section>")
page(path,
     "What Oil Does a Restaurant Use? Free Lookup, No App",
     f"Type a restaurant and see what oil it cooks with, who told us and when. {len(nyc)} NYC restaurants and {len(chains)} chains. Free, with no app and no account.",
     "What Oil Does This Restaurant Use?",
     f"Type a name to see the oil on record, who said so and, where we have it, the date. It covers {len(nyc)} NYC restaurants and {len(chains)} chains, free, with no app or account. It also finds {n_places:,}+ other NYC places to eat. We have no answer for most of those yet, and it helps you ask.",
     "", [], [("Home", "/"), ("Oil lookup", path)],
     [("How do I find out what oil a restaurant uses?",
       "Look it up here first. If it is not listed, ask the restaurant two things: what is in the fryer, and what they sauté with. The lookup writes that message for you."),
      ("Is this free?", "Yes. There is no app, no account and no paid placement."),
      ("Where do the answers come from?",
       "Some we checked in person, some the restaurants told us by email or phone, and some come from public sources we have not confirmed. Every result says which."),
      ("Do you have an answer for every NYC restaurant?",
       f"No. We have answers for most of our {len(nyc)} NYC listings and {len(chains)} chains, whose guides also cover about {n_chain_loc:,} NYC locations. For everywhere else the lookup says we have no answer yet and helps you ask.")],
     extra_html=look_html + newsletter_box("page") + look_all + '<p style="font-size:13px">Names, addresses and phone numbers of places we have not listed come from <a href="https://overturemaps.org/" target="_blank" rel="noopener">Overture Maps Foundation</a> (<a href="https://cdla.dev/permissive-2-0/" target="_blank" rel="noopener">CDLA-Permissive-2.0</a>). Some may have closed or moved.</p>' + explore_block(), nl=False)  # lookup first, signup after
urls.append((path, "0.9"))
cat_links.insert(0, ("../what-oil", "Look up a restaurant's oil"))

# ---------- comparison with Seed Oil Scout (their facts: their own pages and App Store listing, website read on SOS_READ, App Store copy from Nov 2026) ----------
SOS_READ = "December 28, 2026"
path = "/compare/seed-oil-scout/"
n_dated = sum(1 for r in nyc if evidence(r)[1])
cmp_rows = [
    ("Price", "Free to download with a 3-day trial of every feature. Its App Store page lists SOS Pro at $5.99 a month or $29.99 a year, among other plans.", "Free. There is nothing to buy."),
    ("How you use it", "iPhone and Android app, plus a public blog.", "Website. No download or account."),
    ("Coverage", "National. It says 44,000+ restaurants.", f"New York City only: {len(nyc)} restaurants, plus {len(chains)} chain guides."),
    ("Where answers come from", "Reports from diners who asked the kitchen, reviewed by its team. Restaurants can also apply to be verified.",
     f"{n_ver} checked in person by us, {len(asked)} answered by the restaurant, and the rest reported or unconfirmed, each labeled."),
    ("Restaurants that use seed oil", "Rated on a scale, with notes such as avoiding the fryer.", "Listed by name with the oil on record."),
    ("Grocery scanner", "Yes.", "No."),
    ("Paid programs", "Certifies packaged products for brands. Restaurant verification is described as free to start.", "None. No paid placement, and the restaurant badge is free."),
]
cmp_table = ('<section class="info-section"><h2>Side by side</h2><div style="overflow-x:auto"><table style="width:100%;border-collapse:collapse;font-size:14px">'
             '<thead><tr><th align="left"></th><th align="left">Seed Oil Scout</th><th align="left">SeedOilFree.io</th></tr></thead><tbody>'
             + "".join(f'<tr><th align="left" scope="row" style="padding:8px 10px 8px 0;vertical-align:top">{e(a)}</th><td style="padding:8px 10px 8px 0;vertical-align:top">{e(b)}</td><td style="padding:8px 0;vertical-align:top">{e(c)}</td></tr>' for a, b, c in cmp_rows)
             + f'</tbody></table></div><p style="font-size:13px">Seed Oil Scout details come from <a href="https://www.seedoilscout.com/" rel="nofollow noopener" target="_blank">its website</a> and <a href="https://apps.apple.com/app/id1627514527" rel="nofollow noopener" target="_blank">App Store page</a>. We read the website on {SOS_READ} and used a November 2026 copy of the App Store page. Prices and features change, so check with them. SeedOilFree.io is not affiliated with Seed Oil Scout, and its name is its own trademark. Something out of date? <a href="mailto:{NEWSLETTER_FALLBACK_EMAIL}">Tell us</a> and we will fix it.</p></section>')
cmp_pick = f"""<section class="info-section"><h2>Which one should you use?</h2>
<p><strong>Use Seed Oil Scout</strong> if you travel, eat outside New York or want to scan groceries. We do not cover any of that.</p>
<p><strong>Use SeedOilFree.io</strong> if you are eating in New York and want to see who said what about the oil before you book, without paying or installing anything. {n_dated} of our {len(nyc)} NYC listings also show when the answer was given.</p>
<p class="navlinks"><a href="/what-oil/">Look up a restaurant</a> <a href="/nyc/restaurants-we-asked/">What {len(asked)} kitchens told us</a> <a href="/nyc/verified-seed-oil-free-restaurants/">Checked in person</a> <a href="/how-we-verify/">How we verify</a></p></section>"""
page(path,
     "Free Seed Oil Scout Alternative for NYC: How They Compare",
     f"Seed Oil Scout is a national app with a paid plan. SeedOilFree.io is a free NYC website that shows who told us what each kitchen cooks in. Compared side by side.",
     "Seed Oil Scout vs SeedOilFree.io",
     "Seed Oil Scout is a national app with a free trial and a paid plan. SeedOilFree.io is a free website for New York City that shows where each answer came from. We run SeedOilFree.io, so here is where each one is the better pick, including where they beat us.",
     "", [], [("Home", "/"), ("Compared with Seed Oil Scout", path)],
     [("Is there a free alternative to Seed Oil Scout?",
       "For New York City, yes: SeedOilFree.io is free and needs no app or account. It does not cover other cities, apart from its chain guides."),
      ("Is Seed Oil Scout free?",
       f"It is free to download and advertises a 3-day free trial. Its App Store page lists paid plans, including $5.99 a month and $29.99 a year. Those prices are from November 2026, so check before you subscribe."),
      ("Which has more restaurants?",
       f"Seed Oil Scout, by a wide margin. It says it has 44,000+ restaurants nationwide. SeedOilFree.io lists {len(nyc)} in New York City.")],
     extra_html=cmp_table + cmp_pick)
urls.append((path, "0.6"))
cat_links.append(("../compare/seed-oil-scout", "Compared with Seed Oil Scout"))

# ---------- merged pages (301s live in vercel.json) ----------
MERGED = {"/nyc/west-village-beef-tallow/"}
urls = [u for u in urls if u[0] not in MERGED]
cat_links = [c for c in cat_links if f"/nyc/{c[0]}/" not in MERGED]
for _p in MERGED:
    shutil.rmtree(ROOT / _p.strip("/"), ignore_errors=True)

# ---------- not-found page (Vercel serves 404.html for unknown addresses) ----------
(ROOT / "404.html").write_text(f'''<!DOCTYPE html>
<html lang="en">
<head>
{GTAG}
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>Page not found | SeedOilFree</title>
<meta name="robots" content="noindex">
<link rel="icon" href="/favicon.svg" type="image/svg+xml">
{FONTS}
<style>{CSS}</style>
</head>
<body>
<div class="page">
  {HEADER}
  <main>
  <div class="hero">
  <h1 class="page-title">We could not find that page</h1>
  <p class="sub">It may have moved. <a href="/">Search every NYC listing</a> or start with one of these.</p>
  </div><!-- /hero -->
  {explore_block()}
  </main>
</div>
</body>
</html>
''', encoding="utf-8")

# ---------- Pinterest feed (pins/pins.json -> /pins.xml, auto-published by Pinterest) ----------
def write_pins():
    import json as _j
    from datetime import datetime as _dt
    from email.utils import format_datetime as _fd
    from html import escape as _x
    src = ROOT / "pins" / "pins.json"
    if not src.exists():
        return
    items = []
    for p in _j.loads(src.read_text(encoding="utf-8")):
        img = ROOT / "pins" / p["image"]
        link = "https://www.seedoilfree.io" + p["link"]
        url = "https://www.seedoilfree.io/pins/" + p["image"]
        assert img.exists() and (ROOT / p["link"].strip("/") / "index.html").exists(), p
        items.append(f'<item><title>{_x(p["title"])}</title><link>{link}</link><guid isPermaLink="false">{url}</guid>'
                     f'<pubDate>{_fd(_dt.fromisoformat(p["date"]))}</pubDate><description>{_x(p["description"])}</description>'
                     f'<enclosure url="{url}" length="{img.stat().st_size}" type="image/jpeg"/><media:content url="{url}" medium="image" type="image/jpeg" width="1000" height="1500"/></item>')
    (ROOT / "pins.xml").write_text('<?xml version="1.0" encoding="UTF-8"?>\n<rss version="2.0" xmlns:media="http://search.yahoo.com/mrss/"><channel><title>SeedOilFree.io</title><link>https://www.seedoilfree.io/</link><description>What NYC restaurants cook in</description>' + "".join(items) + "</channel></rss>\n", encoding="utf-8")
write_pins()

# ---------- homepage internal links (idempotent) ----------
A, B = "<!-- seo-browse:start -->", "<!-- seo-browse:end -->"
blk = [A, '<section class="info-section" id="browse"><h2>Browse seed oil free restaurants</h2><p class="navlinks">']
for b, label in BOROUGHS.items():
    if by_borough.get(b):
        blk.append(f'<a href="/nyc/{b}/">{label}</a>')
blk.append("</p><p class=\"navlinks\">")
for h in sorted(hood_pages):
    blk.append(f'<a href="/nyc/{slugify(h)}/">{e(h)}</a>')
blk.append('</p><p class="navlinks">' + ''.join(f'<a href="{sl[2:] if sl.startswith("../") else "/nyc/" + sl}/">{e(t)}</a>' for sl, t in cat_links) + '</p><p class="navlinks"><a href="/chains/">Chain restaurant guides</a> <a href="/guides/">Guides</a> <a href="/how-we-verify/">How we verify</a> <a href="/newsletter/">Newsletter</a></p></section>')
blk.append(B)
block = "\n".join(blk)
if A in src:
    src = re.sub(re.escape(A) + ".*?" + re.escape(B), block.replace("\\", "\\\\"), src, flags=re.S)
else:
    src = src.replace('<section class="submit-box">', block + '\n\n  <section class="submit-box">', 1)
# unverified "clean" independents show REPORTED on the homepage too
def _fix_home_pill(m):
    blk = m.group(0)
    if re.search(r"confirmed (with the restaurant|by phone|by email)", re.search(r'class="row-fat">(.*?)</div>', blk, re.S).group(1).lower()) and 'data-status="clean"' in blk and "✓ verified in person" not in blk:
        return blk.replace('<div class="pill clean">CLEAN</div>', '<div class="pill confirmed">CONFIRMED</div>')
    if "reported, unverified" in blk:
        blk = blk.replace('<div class="pill clean">CLEAN</div>', '<div class="pill reported">REPORTED</div>')
    return blk
src = pat.sub(_fix_home_pill, src)
# homepage signup box (idempotent)
NA, NB = "<!-- nl-box:start -->", "<!-- nl-box:end -->"
nl_block = NA + "\n" + newsletter_box("home") + "\n" + NB
if NA in src:
    src = re.sub(re.escape(NA) + ".*?" + re.escape(NB), nl_block.replace("\\", "\\\\"), src, flags=re.S)
else:
    src = src.replace('<section class="submit-box">', nl_block + '\n\n  <section class="submit-box">', 1)
# compact top-of-page signup strip (idempotent)
TA, TB = "<!-- nl-top:start -->", "<!-- nl-top:end -->"
nl_top = TA + """
  <form class="nl-top" action="https://seedoilfreenyc.substack.com/api/v1/free?nojs=true" method="post" target="_blank" onsubmit="if(window.gtag)gtag('event','newsletter_signup',{location:'home-top'})">
    <span class="nl-top-label">""" + NL_HOME + """</span>
    <input type="email" name="email" required autocomplete="email" placeholder="you@email.com" aria-label="Email address">
    <button type="submit">Subscribe</button>
  </form>
  """ + TB
if TA in src:
    src = re.sub(re.escape(TA) + ".*?" + re.escape(TB), nl_top.replace("\\", "\\\\"), src, flags=re.S)
else:
    src = src.replace('\n  <h2 class="sr-only">Restaurant listings</h2>', "\n  " + nl_top + '\n\n  <h2 class="sr-only">Restaurant listings</h2>', 1)
# answer-first homepage intro (idempotent): top picks from data-status clean listings only
IA, IB = "<!-- home-intro:start -->", "<!-- home-intro:end -->"
_top = [r for r in sorted(nso, key=rank) if r["verified"]][:5]
_intro = (IA + '\n  <section class="home-intro"><p><strong>Seed oil free restaurants in NYC:</strong> '
          f'{len(nso)} are listed as cooking without seed oils ({nso_ver} verified in person, {nso_conf} confirmed by the restaurant, '
          f'{nso_rep} reported, not yet verified). Tap <em>Near me</em> to sort by distance.</p>'
          '<p class="hi-picks"><strong>Checked in person first:</strong> '
          + ", ".join(f'<a href="{url_for("restaurants", r["id"])}">{e(r["name"])}</a> ({e(r["hood"])})' for r in _top)
          + '. <a href="/nyc/verified-seed-oil-free-restaurants/">All verified spots</a> · <a href="/nyc/no-seed-oil-restaurants/">Full list with a comparison table</a> · '
          f'<a href="/nyc/manhattan/">Manhattan</a> · <a href="/nyc/restaurants-we-asked/">What {len(asked)} kitchens told us</a></p></section>\n  ' + IB)
if IA in src:
    src = re.sub(re.escape(IA) + ".*?" + re.escape(IB), _intro.replace("\\", "\\\\"), src, flags=re.S)
else:
    src = src.replace('\n  <h2 class="sr-only">Restaurant listings</h2>', "\n  " + _intro + '\n\n  <h2 class="sr-only">Restaurant listings</h2>', 1)
# homepage title/description: keep the listing count current and within length limits
_c = sum(1 for r in nyc if r["status"] == "clean")
_title = f"Seed Oil Free Restaurants Near Me, NYC: {_c} Listed, {n_ver} Verified"
_desc = (f"{_c} NYC restaurants listed as cooking without seed oils, {n_ver} verified in person, plus "
         f"{len(nyc) - _c} more that are partial, use seed oil or are unconfirmed.")
_share = f"What {len(nyc)} NYC restaurants actually cook in. {n_ver} verified in person, every one labeled by how we know."
_alt = "SeedOilFree logo with the text: What NYC restaurants actually cook in."
src = re.sub(r"<title>.*?</title>", f"<title>{_title}</title>", src, count=1)
for attr, val in (('name="description"', _desc), ('property="og:title"', _title), ('property="og:description"', _share),
                  ('name="twitter:title"', _title), ('name="twitter:description"', _share),
                  ('property="og:image:alt"', _alt), ('name="twitter:image:alt"', _alt)):
    src = re.sub(rf'<meta {attr} content=".*?">', f'<meta {attr} content="{e(val)}">', src, count=1)
_ld = re.search(r'<script type="application/ld\+json">\n(.*?)\n</script>', src, re.S)
_g = json.loads(_ld.group(1))
for node in _g["@graph"]:
    if node.get("@type") == "WebPage":
        node["name"], node["dateModified"] = _title, TODAY
    if node.get("@id", "").endswith("#list"):
        node["name"], node["numberOfItems"] = "Seed oil free restaurants in NYC", _c
        node["itemListElement"] = [{"@type": "ListItem", "position": i + 1, "url": SITE + url_for("restaurants", r["id"]), "name": r["name"]}
                                   for i, r in enumerate(sorted((x for x in nyc if x["status"] == "clean"), key=rank))]
src = src.replace(_ld.group(1), json.dumps(_g, ensure_ascii=False, indent=1))
# homepage: every listing name links to its own page (idempotent)
PAGE_OF = {r["id"]: url_for("chains" if r["type"] == "chain" else "restaurants", r["id"]) for r in nyc + chains}


def _link_name(m):
    rid = m.group(2)
    if rid not in PAGE_OF or "<a " in m.group(4):
        return m.group(0)
    name, badge = re.match(r"(.*?)(\s*<span.*)?$", m.group(4), re.S).groups()
    return f'{m.group(1)}{m.group(3)}<a href="{PAGE_OF[rid]}">{name}</a>{badge or ""}</h3>'


src = re.sub(r'(<div class="row" id="([^"]+)")((?:(?!<h3).)*<h3 class="row-name">)(.*?)</h3>', _link_name, src, flags=re.S)
if ".row-name a {" not in src:
    src = src.replace("</style>", "  .row-name a { color: inherit; text-decoration: none; }\n  .row-name a:hover { text-decoration: underline; }\n</style>", 1)
# homepage: neighborhood index, from the listing data
_rl = lambda r: f'<a href="{PAGE_OF[r["id"]]}">{e(r["name"])}</a>' + (" (verified)" if r["verified"] else " (confirmed)" if r["confirmed"] else "")
_hh = lambda h: f'<a href="/nyc/{slugify(h)}/">{e(h)}</a>' if h in hood_pages else e(h)
_sec = ['<section class="info-section" id="by-neighborhood">', "    <h2>Seed oil free restaurants by neighborhood</h2>",
        "    <p>Independent NYC restaurants listed as cooking without seed oils. Verified means we checked in person, confirmed means the restaurant told us, and the rest are reported.</p>"]
for b, label in BOROUGHS.items():
    hs = sorted({r["hood"] for r in nso if r["area"] == b})
    if hs:
        _sec.append(f'    <h3><a href="/nyc/{b}/">{label}</a></h3>')
        _sec += [f'    <p class="hood"><strong>{_hh(h)}:</strong> {", ".join(_rl(r) for r in nso if r["hood"] == h and r["area"] == b)}</p>' for h in hs]
src, _n = re.subn(r'<section class="info-section" id="by-neighborhood">.*?</section>', lambda m: "\n".join(_sec) + "\n  </section>", src, count=1, flags=re.S)
assert _n == 1, "homepage neighborhood section not found"
# homepage questions: two answers from the listing data, and a link from each chain question to its guide
_bk = [r for r in nso if r["area"] == "brooklyn"]
HOME_QA = {
    "Which NYC restaurants are seed oil free?":
        f"The restaurants we have verified in person as cooking without seed oils are {', '.join(r['name'] for r in nso if r['verified'])}. "
        f"{nso_conf} more told us so directly, and {nso_rep} are reported but not verified yet. Each listing shows which.",
    "Are there seed oil free restaurants in Brooklyn?":
        f"Yes. {len(_bk)} Brooklyn restaurants are listed as cooking without seed oils: {', '.join(r['name'] + ' (' + r['hood'] + ')' for r in _bk)}. "
        + (f"{sum(r['verified'] for r in _bk)} verified in person." if any(r["verified"] for r in _bk) else "None is verified in person yet, so ask the kitchen before you go."),
}
for q, a in HOME_QA.items():
    src, _n = re.subn(rf"(<h3>{re.escape(q)}</h3>\s*<p>).*?</p>", lambda m: m.group(1) + e(a) + "</p>", src, count=1, flags=re.S)
    assert _n == 1, q
    for node in _g["@graph"]:
        for item in node.get("mainEntity", []) if node.get("@type") == "FAQPage" else []:
            if item["name"] == q:
                item["acceptedAnswer"]["text"] = a
src = re.sub(r'(<script type="application/ld\+json">\n).*?(\n</script>)', lambda m: m.group(1) + json.dumps(_g, ensure_ascii=False, indent=1) + m.group(2), src, count=1, flags=re.S)
for r in chains:
    more = f' <a href="{PAGE_OF[r["id"]]}">{e(r["name"])} guide</a>'
    if more not in src:
        src = re.sub(rf"(<h3>Does {re.escape(r['name'])} use seed oil\?</h3>\s*<p>.*?)</p>", lambda m: m.group(1) + more + "</p>", src, count=1, flags=re.S)
src = re.sub(r"See \d+ chain guides", f"See {len(chains)} chain guides", src)
(ROOT / "index.html").write_text(keep_date("/", src, OLD_HOME), encoding="utf-8")

# ---------- sitemap ----------
sm = ['<?xml version="1.0" encoding="UTF-8"?>', '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
for p, pr in urls:
    sm.append(f"  <url><loc>{SITE}{p}</loc><lastmod>{LASTMOD.get(p, TODAY)}</lastmod><priority>{pr}</priority></url>")
sm.append("</urlset>\n")
(ROOT / "sitemap.xml").write_text("\n".join(sm), encoding="utf-8")

print(f"{len(rows)} listings -> {len(urls)} URLs "
      f"({n_hood} neighborhoods, {len(by_borough)} boroughs, {n_rest} restaurants, {n_chain} chains)")
