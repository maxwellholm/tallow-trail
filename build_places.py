"""Builds what-oil/places.json: names, addresses and phones of NYC places to eat, so the lookup can find a place we have no answer for.

Source: Overture Maps places (CDLA-Permissive-2.0). It says nothing about cooking oil, and neither do we unless a chain guide covers it.
Usage: pip install pyarrow; python3 build_places.py [release], e.g. 2026-12-16.0. Then run build_seo.py.
"""
import html, json, os, re, sys, unicodedata
from pathlib import Path

RELEASE = sys.argv[1] if len(sys.argv) > 1 else "2026-12-16.0"
KINDS = {"restaurant", "casual_eatery", "fast_food_restaurant", "cafe", "coffee_shop", "smoothie_juice_bar"}
MIN_CONFIDENCE = 0.95  # Overture's own score that the place exists; lower scores are full of closed and joke entries
# exact names only, so "Cava Restaurant" is not taken for CAVA
CHAINS = {
    "blaze-pizza": r"blaze pizza", "buffalo-wild-wings": r"buffalo wild wings( go)?", "cava": r"cava", "chick-fil-a": r"chick fil a",
    "chipotle": r"chipotle( mexican grill)?", "dig": r"dig( inn)?", "dunkin-krispy-kreme": r"dunkin( donuts)?|krispy kreme( doughnuts)?",
    "elevation-burger": r"elevation burger", "five-guys": r"five guys", "jersey-mikes": r"jersey mikes( subs)?", "mcdonalds": r"mcdonalds",
    "naya": r"naya( express)?", "outback-steakhouse": r"outback steakhouse", "popeyes": r"pope+yes( louisiana kitchen)?",
    "shake-shack": r"shake shack", "sweetgreen": r"sweetgreen"}


def norm(s):
    s = "".join(c for c in unicodedata.normalize("NFD", s.lower()) if not unicodedata.combining(c)).replace("&", " and ")
    return re.sub(r"[^a-z0-9]+", " ", re.sub(r"['’`®™]", "", s)).strip()


def boro(z):
    return ("Staten Island" if z[:3] == "103" else "Bronx" if z[:3] == "104" else "Brooklyn" if z[:3] == "112"
            else "Manhattan" if z[:3] in ("100", "101", "102") else "Queens" if z[:3] in ("111", "113", "114", "116") or z in ("11004", "11005") else None)


def load():
    import pyarrow.dataset as ds, pyarrow.fs as fs, pyarrow.compute as pc
    ca = os.environ.get("SSL_CERT_FILE") or os.path.expanduser("~/.ccr/ca-bundle.crt")
    kw = {"tls_ca_file_path": ca} if os.path.exists(ca) else {}
    s3 = fs.S3FileSystem(anonymous=True, region="us-west-2", proxy_options=os.environ.get("HTTPS_PROXY"), **kw)
    d = ds.dataset(f"overturemaps-us-west-2/release/{RELEASE}/theme=places/type=place/", filesystem=s3, format="parquet")
    b = lambda k: pc.field("bbox", k)
    box = (b("xmin") > -74.26) & (b("xmin") < -73.69) & (b("ymin") > 40.49) & (b("ymin") < 40.92)
    return d.to_table(columns=["names", "basic_category", "confidence", "phones", "addresses", "operating_status"],
                      filter=box & (pc.field("confidence") >= MIN_CONFIDENCE)).to_pylist()


out, seen = [], set()
for r in sorted(load(), key=lambda r: (-r["confidence"], (r["names"] or {}).get("primary") or "")):
    a = (r["addresses"] or [None])[0] or {}
    name, street, zipc = html.unescape((r["names"] or {}).get("primary") or "").strip(), (a.get("freeform") or "").strip(), (a.get("postcode") or "")[:5]
    b = boro(zipc)
    if (r["basic_category"] not in KINDS or r["operating_status"] == "permanently_closed" or a.get("region") not in ("US-NY", "NY")
            or not b or not street or not re.search(r"[a-z0-9]", norm(name)) or len(name) > 70):
        continue
    n = norm(name)
    key = (n.split()[0], norm(street))  # "Joe's Pizza" and "Joe's Pizza NYC" at one address are one place
    if key in seen:
        continue
    seen.add(key)
    ph = re.sub(r"\D", "", (r["phones"] or [""])[0] or "")[-10:]
    out.append([name, street, b, ph if len(ph) == 10 else "", next((c for c, rx in CHAINS.items() if re.fullmatch(rx, n)), "")])
out.sort(key=lambda p: (p[0].lower(), p[1]))
path = Path(__file__).parent / "what-oil" / "places.json"
path.write_text(json.dumps({"release": RELEASE, "places": out}, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
print(len(out), "places,", sum(bool(p[4]) for p in out), "at chains we have a guide for,", path.stat().st_size, "bytes")
