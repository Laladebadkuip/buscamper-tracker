"""The Van Company in Sint-Niklaas, a Belgian dealer that sells only campervans (Pössl, Karmann, Globe-Traveller).

robots.txt allows everything. The whole used stock is on one page; length and equipment are on the advert page.
"""
import re
import urllib.parse

from . import base
from .base import LayoutError, SearchResult

KEY = "thevancompany"
NAME = "The Van Company"
BASE = "https://thevancompany.be"
LINK = BASE + "/tweedehands-campervan-kopen/"
COUNTRIES = ["BE"]
NOTES = ("Belgische dealer in Sint-Niklaas die alleen buscampers verkoopt, vooral Pössl en Karmann. Kleine voorraad; "
         "de lengte staat in de advertentie zelf.")
QUICK_PAGES = DEEP_PAGES = 1
GEAR = {"manueel": "Handgeschakeld", "automaat": "Automaat"}


def _text(node):
    return " ".join(node.get_text(" ", strip=True).split()) if node else ""


def _price(node):
    """The struck-through old price sits in its own element; the asking price follows it."""
    if not node:
        return None
    old = _text(node.select_one(".promo-price"))
    m = re.search(r"€\s*([\d.]+)", _text(node).replace(old, "", 1) if old else _text(node))
    return base.digits(m[1]) if m else None


def _card(node):
    link = node.select_one('a[href*="/voertuigen/"]')
    path = urllib.parse.urlsplit(link["href"]).path if link else ""
    name, version = _text(node.select_one("h2")), _text(node.select_one(".description"))
    if not path or not name:
        raise LayoutError(f"{NAME}: advertentie niet leesbaar")
    meta = [_text(x) for x in node.select(".aw-vehicle-meta span")]
    img = node.select_one(".aw-vehicle-image img[src]")
    same = version.lower().startswith(name.lower())
    return base.make_listing(
        KEY, path.strip("/").split("/")[-1], BASE + path, version if same else name, _price(node.select_one(".price")),
        version="" if same else version, body="Campervan",
        mileage=base.digits(next((x for x in meta if re.fullmatch(r"[\d.]+ km", x)), None)),
        year=base.year_of(next((x for x in meta if re.fullmatch(r"\d{2}/\d{4}", x)), None)),
        fuel=next((x for x in meta if re.match(r"diesel|benzine|elektr|hybr", x, re.I)), ""),
        gear=next((GEAR[x.lower()] for x in meta if x.lower() in GEAR), ""), country="BE", city="Sint-Niklaas",
        seller=NAME, seller_type="dealer", image=urllib.parse.urljoin(BASE, img["src"]) if img else None)


def parse_page(page):
    doc = base.soup(page)
    if not doc.select_one(".aw-vehicle-list-wrapper"):
        raise LayoutError(f"{NAME}: voorraad niet gevonden")
    return [_card(n) for n in doc.select(".aw-vehicle-list .aw-vehicle")]


def search(limits, max_pages):
    if limits.get("countries") and "BE" not in limits["countries"]:
        return SearchResult([], 0, True)
    items = parse_page(base.fetch(LINK, NAME))
    kept = [x for x in items if (x["price"] or 0) <= (limits.get("price_to") or 10**9)
            and (x["year"] or 9999) >= (limits.get("year_from") or 0)]
    return SearchResult(kept, len(items), True)


def _has(text, pattern):
    """1 when mentioned, 0 when every mention is negated ("geen toilet"), None when not mentioned."""
    hits = [re.search(r"\b(?:geen|zonder)\s+(?:\w+\s+)?$", text[:m.start()], re.I) for m in re.finditer(pattern, text, re.I)]
    return None if not hits else 0 if all(hits) else 1


def parse_details(page, listing):
    doc = base.soup(page)
    table = doc.select_one(".aw-specifications-table")
    if not table:
        raise LayoutError(f"{NAME}: advertentie niet leesbaar")
    specs = {}
    for row in table.select("tr"):
        cells = row.find_all("td")
        if len(cells) == 2:
            specs[_text(cells[0]).rstrip(": ").lower()] = _text(cells[1])
    text = ""
    for block in doc.select(".aw-additional-content"):        # the advert text is the block without a title of its own
        if block.find("p") and not block.select_one(".aw-content-block-title"):
            text = "\n".join(filter(None, map(_text, block.select("p, li"))))
            break
    words = f"{listing.get('title') or ''} {listing.get('version') or ''}\n{text}"

    def number(pattern):
        m = re.search(pattern, text, re.I)
        return m[1] if m else None

    tags = [_text(a) for a in doc.select('.aw-right h1 a[rel="tag"]')]
    hp = re.search(r"\((\d+) pk\)", specs.get("vermogen", ""))
    found = {
        "description": text, "make": tags[0] if len(tags) == 2 else "", "model": tags[1] if len(tags) == 2 else "",
        "length_cm": base.length_cm(number(r"(?:totale )?lengte\s*:?\s*(\d[\d.,]*\s*(?:cm|mm|m)\b)")),
        "power_hp": int(hp[1]) if hp else None, "mileage": base.digits(specs.get("kilometerstand")),
        "year": base.year_of(specs.get("eerste registratie")),
        "seats": base.digits(specs.get("zitplaatsen")) or base.digits(number(r"(\d)\s+zitplaats")),
        "beds": base.digits(number(r"(\d)\s+slaapplaats")),
        "roof": "hefdak" if _has(words, r"\b(?:slaap)?hefdak|\bpop-?up ?dak|\bslaapdak") else "",
        "toilet": _has(words, r"\b\w*toilet\b|\bwc\b|\bporta potti\b"), "shower": _has(words, r"\b(?:binnen)?douche\b"),
        "heating": _has(words, r"\b(?:stand|lucht|diesel|gas|vloer)?-?(?:verwarming|kachel)\b|\btruma (?:combi|d4|d6)"),
        "solar": _has(words, r"\bzonnepane(?:el|len)"),
    }
    return {k: v for k, v in found.items() if v not in (None, "") and v != listing.get(k)}


def details(listing):
    """Reads one advert page."""
    return parse_details(base.fetch(listing["url"], NAME), listing)
