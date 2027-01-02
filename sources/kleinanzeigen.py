"""Kleinanzeigen.de, Germany's largest classifieds site: camper vans ("Kastenwagen").

robots.txt (read 1 January 2027) leaves the category's vehicle type filter (art_s:kastenwagen) and brand filter
open, but disallows the price filter, the registration year filter, every sort order and result pages above 5.
So year and price are checked here, and one query never goes past page 5. The site's default order is newest first
(a few paid top adverts come before that). With more pages to spend, the same list is read per brand.
"""
import json
import re
import urllib.parse

from . import base
from .base import LayoutError, SearchResult

KEY = "kleinanzeigen"
NAME = "Kleinanzeigen.de"
BASE = "https://www.kleinanzeigen.de"
TYPE = "c220+wohnwagen_mobile.art_s:kastenwagen"
LINK = f"{BASE}/s-wohnwagen-mobile/kastenwagen/{TYPE}"
COUNTRIES = ["DE"]
DEEP_PAGES = 25  # pages in the daily full scan; robots.txt allows five pages per query, so this spreads over brands
NOTES = ("Duitse advertentiesite met veel particuliere verkopers. De site staat alleen de eerste 5 resultaatpagina's per "
         "zoekopdracht toe, dus vooral de nieuwste advertenties worden gelezen. Kilometerstand staat vaak pas in de advertentie.")
LAST_PAGE = 5      # robots.txt: Disallow /*seite:6* and up
PAGE_SIZE = 25
BRANDS = ["fiat", "hymer-eriba", "poessl", "weinsberg", "knaus", "sunlight", "carado", "buerstner", "dethleffs", "adria",
          "globecar", "volkswagen", "ford", "mercedes_benz", "lmc", "chausson", "carthago", "eura_mobil", "rapido", "andere"]

# The robots.txt rules "/*/k0*r1", "/*/l*r20", "/*/c*r5" ... can also match the words in an advert's address.
_DISALLOWED_AD = re.compile(r"^/.*/(?:k0|l|c).*r(?:1|2|30|5)|\.json|@lt")
_RENTAL = re.compile(r"\bvermieten?\b|\bmieten?\b|\b(?:wohnmobil|camper|bus)?-?vermietung\b|\b(?:ver|aus)?leihen\b|\bverleih\b"
                     r"|(?:€|\beuro?)\s*(?:pro|je|am|/)\s*(?:tag|nacht)\b", re.I)
_NO_RENTAL = re.compile(r"\b(?:nie|niemals|nicht|kein\w*|ohne|aus|ehem\w*|ex|früher\w*|für)\W+(?:\w+\W+){0,2}$", re.I)
_WANTED = re.compile(r"^\W*(?:suchen?|gesucht?|ankauf|wir (?:kaufen|suchen))\b"
                     r"|\b(?:camper|campervan|wohnmobil|reisemobil|kastenwagen|van|bus)\s+gesucht\W*$", re.I)
_FOR_SALE = re.compile(r"besitzer|eigentümer|halter|liebhaber|käufer|nachfolger|zuhause|hände", re.I)
RENTAL_PRICE = 2000     # nobody asks more per day or week, and a van for sale can also be offered "zur Miete"


def _rental(text):
    return any(not _NO_RENTAL.search(text[:m.start()]) for m in _RENTAL.finditer(text))


def _url(page=1, brand=""):
    part = f"seite:{page}/" if page > 1 else ""
    return f"{BASE}/s-wohnwagen-mobile/kastenwagen/{part}{TYPE}" + (f"+wohnwagen_mobile.marke_s:{brand}" if brand else "")


def _text(node):
    return " ".join(node.get_text(" ", strip=True).split()) if node else ""


def _longer_text(node, snippet):
    """The picture data of a card holds the first 250 characters of the advert, the card itself shows about 100."""
    script = node.find("script", type="application/ld+json")
    try:
        text = json.loads(script.string)["description"] if script else ""
    except (ValueError, TypeError, KeyError):
        text = ""
    return text if isinstance(text, str) and len(text) > len(snippet) else snippet


def _card(node):
    """One <article data-adid>. Returns a listing, or None for wanted ads, rentals and adverts without an address."""
    ad_id, heading = node.get("data-adid"), node.find(["h2", "h3"])
    link = node.get("data-href") or (heading and heading.a and heading.a.get("href"))
    if not ad_id or not heading or not link:
        return None
    title, price, snippet, seller, pro = _text(heading), None, "", "", False
    for p in heading.find_all_next("p"):
        if node not in p.parents:
            break
        t = _text(p)
        if "line-through" in (p.get("class") or []) or not t:
            continue
        if re.fullmatch(r"[\d.,]+\s*€(?:\s*VB)?|VB|Zu verschenken", t):
            price = price if price is not None else base.digits(t)
        elif not snippet and not p.find("span"):
            snippet = t
    year = city = when = None
    for s in node.find_all("span"):
        t = _text(s)
        if t == "Gesuch":
            return None
        if m := re.fullmatch(r"EZ\s*(?:\d{1,2}/)?(\d{4})", t):
            year = year or int(m[1])
        elif m := re.fullmatch(r"\d{5}\s+(\S.*)", t):
            city = city or m[1]
        elif re.match(r"(?:Heute|Gestern)\b|\d{2}\.\d{2}\.\d{4}$", t):
            when = when or t
        elif t == "PRO":
            pro = True
    shop = node.select_one('a[href^="/pro/"]')
    if shop:
        pro, seller = True, re.sub(r"^PRO\s*", "", _text(shop))
    if _WANTED.search(title) and not _FOR_SALE.search(title):
        return None
    if (price or 0) < RENTAL_PRICE and (_rental(title) or _rental(snippet)):
        return None
    if price is not None and price < 500:     # "1 €" placeholders
        price = None
    img = node.find("img")
    src = (img.get("src") or "") if img else ""
    return base.make_listing(
        # no year or mileage from the text: "Motor neu 12.000 km" would win from the advert's own field
        KEY, ad_id, urllib.parse.urljoin(BASE, link), title, price, description=_longer_text(node, snippet),
        year=year, city=city, country="DE", seller=seller,
        seller_type="dealer" if pro else "", listed_at=base.parse_date(when), body="Kastenwagen",
        image=re.sub(r"\?rule=\$_\d+\.\w+", "?rule=$_59.AUTO", src) if src.startswith("https://") else None)


def parse_page(page):
    """Returns (listings, site ids of all adverts on the page, total the site states for the query or None)."""
    doc = base.soup(page)
    nodes = doc.select("article[data-adid]")
    m = re.search(r"\d[\d.]*\s*-\s*\d[\d.]*\s+von\s+(\d[\d.]*)", page)
    total = base.digits(m[1]) if m else None
    if not nodes:
        if total is None and "Es wurden leider keine Ergebnisse für" in _text(doc):
            return [], set(), 0
        raise LayoutError(f"{NAME}: advertentielijst niet gevonden")
    if not any(n.find(["h2", "h3"]) for n in nodes):
        raise LayoutError(f"{NAME}: advertenties niet leesbaar")
    return [x for x in map(_card, nodes) if x], {n["data-adid"] for n in nodes}, total


def _wanted(item, limits):
    year, price = item["year"], item["price"]
    return not (year and year < (limits.get("year_from") or 0)) and not (price and limits.get("price_to") and price > limits["price_to"])


def _plan():
    """Newest adverts first, then page 1 of every brand, page 2 of every brand, ..."""
    yield from (("", p) for p in range(1, LAST_PAGE + 1))
    yield from ((b, p) for p in range(1, LAST_PAGE + 1) for b in BRANDS)


def search(limits, max_pages):
    if limits.get("countries") and "DE" not in limits["countries"]:
        return SearchResult([], 0, True)
    found, finished, seen, requests = {}, set(), set(), 0
    for brand, page in _plan():
        if requests >= max_pages:
            break
        if brand in finished:
            continue
        if requests:
            base.pause()
        items, ids, total = parse_page(base.fetch(_url(page, brand), NAME))
        requests += 1
        for item in items:
            if _wanted(item, limits):
                found.setdefault(item["id"], item)
        if not brand:
            seen |= ids
            if total is not None and len(seen) >= total:
                return SearchResult(list(found.values()), len(found), True)
        if len(ids) < PAGE_SIZE or total is None or page * PAGE_SIZE >= total:
            finished.add(brand)     # nothing more to ask for, which does not prove that everything was read
    # The site's own total has no year or price filter, so it would not say how many adverts match.
    return SearchResult(list(found.values()), None, False)


def parse_details(page, listing):
    doc = base.soup(page)
    box = doc.find(id="viewad-description-text")
    if not box:
        raise LayoutError(f"{NAME}: advertentie niet leesbaar")
    for br in box.find_all("br"):
        br.replace_with("\n")
    text = re.sub(r"\n{3,}", "\n\n", "\n".join(" ".join(x.split()) for x in box.get_text().splitlines())).strip()
    fields = {}
    for li in doc.select("#viewad-details li"):
        value = li.find("span")
        if value:
            value = value.extract()
            fields[_text(li)] = _text(value)
    # only the site's own fields; facts.py reads the free text
    found = {"description": text}
    found["body"] = fields.get("Art", "")
    found["make"] = "" if "Weitere" in fields.get("Marke", "") else fields.get("Marke", "")
    found["mileage"] = base.digits(fields.get("Kilometerstand"))
    found["year"] = base.year_of(fields.get("Erstzulassung"))
    contact = _text(doc.find(id="viewad-contact"))
    found["seller_type"] = "dealer" if "Gewerblicher Nutzer" in contact else "private" if "Privater Nutzer" in contact else ""
    return {k: v for k, v in found.items() if v not in (None, "") and v != listing.get(k)}


def details(listing):
    """Reads one advert page. Returns {} when robots.txt does not allow the address."""
    path = urllib.parse.urlsplit(listing["url"]).path
    if not path.startswith("/s-anzeige/") or _DISALLOWED_AD.search(path):
        return {}
    return parse_details(base.fetch(BASE + path, NAME), listing)
