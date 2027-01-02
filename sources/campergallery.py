"""Campergallery in Apeldoorn, a large Dutch dealer in young used campers.

The buscamper category is a plain list of pages. robots.txt allows those pages and the adverts, but not filters or
sorting in the address, so those are not used. The make of the van ("Merk motor") and the length are on the advert page.
"""
import re
import urllib.parse

from . import base
from .base import LayoutError, SearchResult

KEY = "campergallery"
NAME = "Campergallery"
BASE = "https://campergallery.nl"
LINK = BASE + "/type-camper/buscamper/"
COUNTRIES = ["NL"]
NOTES = ("Nederlandse dealer in Apeldoorn met jong gebruikte campers. De lengte en de basisbus staan in de advertentie zelf.")
QUICK_PAGES = 20        # the order is not by date, so every scan reads all (about 3) pages
PAUSE = DETAIL_PAUSE = 3
GEAR = {"handgeschakeld": "Handgeschakeld", "automaat": "Automaat"}
# From here on the advert is the same sales text for every camper.
_FOOTER = re.compile(r"^\W*(?:extra informatie|bij de aankoop van een camper|voor vragen of het maken|openingstijden|disclaimer)\b", re.I)
# The workshop's own offers ("montage van: dakairco, zonnepaneel") say nothing about this camper.
_OFFER = re.compile(r"\bmontage van\b|campergallery|\bwebsite:", re.I)


def _text(node):
    return " ".join(node.get_text(" ", strip=True).split()) if node else ""


def _price(node):
    """On offer the old price stands in <del> and the asking price in <ins>."""
    if not node:
        return None
    m = re.search(r"€\s*(\d[\d.]*)", _text(node.select_one("ins") or node))
    return base.digits(m[1]) if m else None


def _card(node):
    link, title = node.select_one("a.woocommerce-LoopProduct-link[href]"), _text(node.select_one(".custom-product-title"))
    id = next((m[1] for c in node.get("class", []) if (m := re.fullmatch(r"post-(\d+)", c))), None)
    if not link or not title or not id:
        raise LayoutError(f"{NAME}: advertentie niet leesbaar")
    price = node.select_one(".price")
    if "outofstock" in node["class"] or re.search(r"\bverkocht\b", f"{title} {_text(price)}", re.I):
        return None
    specs = _text(node.select_one(".product-attributes"))       # "2021 - 42.207 km - Automaat - 4 slaapplaatsen"

    def spec(pattern):
        m = re.search(rf"(?:^|-\s*)({pattern})(?=\s*-|$)", specs, re.I)
        return m[1] if m else None

    return base.make_listing(
        KEY, id, urllib.parse.urljoin(BASE, link["href"]), title, _price(price), body="Buscamper",
        year=base.year_of(spec(r"(?:19|20)\d{2}")), mileage=base.digits(spec(r"[\d.]+ km")),
        gear=GEAR.get((spec("automaat|handgeschakeld") or "").lower(), ""), beds=base.digits(spec(r"\d+ slaapplaats(?:en)?")) or None,
        country="NL", city="Apeldoorn", seller=NAME, seller_type="dealer")


def parse_page(page):
    """Returns (listings, number of cards, last page number the page links to)."""
    doc = base.soup(page)
    nodes = [n for n in doc.select(".type-product") if n.select_one(".custom-product-title")]
    if not nodes:
        raise LayoutError(f"{NAME}: voorraad niet gevonden")
    numbers = [int(_text(x)) for x in doc.select(".page-numbers") if _text(x).isdigit()]
    return [x for x in map(_card, nodes) if x], len(nodes), max(numbers, default=1)


def search(limits, max_pages):
    if limits.get("countries") and "NL" not in limits["countries"]:
        return SearchResult([], 0, True)
    found, cards, complete = {}, 0, False
    for page in range(1, max_pages + 1):
        if page > 1:
            base.pause(PAUSE)
        items, count, last = parse_page(base.fetch(LINK + (f"page/{page}/" if page > 1 else ""), NAME))
        cards += count
        for item in items:
            if (item["price"] or 0) <= (limits.get("price_to") or 10**9) and (item["year"] or 9999) >= (limits.get("year_from") or 0):
                found.setdefault(item["id"], item)
        if page >= last:
            complete = True
            break
    return SearchResult(list(found.values()), cards if complete else None, complete)


def _description(node):
    lines = []
    for line in (node.get_text("\n", strip=True).split("\n") if node else []):
        if _FOOTER.search(line):
            break
        if not _OFFER.search(line):
            lines.append(line)
    return "\n".join(lines)


def parse_details(page, listing):
    doc = base.soup(page)
    specs = {_text(r.find("th")).lower(): _text(r.find("td")) for r in doc.select(".woocommerce-product-attributes tr")}
    if not specs:
        raise LayoutError(f"{NAME}: advertentie niet leesbaar")
    text = _description(doc.select_one("#tab-description"))
    van, image = specs.get("merk motor", ""), doc.select_one('meta[property="og:image"]')
    # the table repeats the number of beds as seats; the advert text has the number on the registration
    seats = re.search(r"zitplaatsen\s+op\s+het\s+kenteken\s*:\s*(\d)\b", text, re.I)
    hp = re.search(r"aantal\s+pk.?s\s*:\s*(\d{2,3})\b", text, re.I)
    src = image.get("content", "") if image else ""
    found = {
        "version": f"op {van}" if van else "", "description": text, "make": specs.get("merk"), "model": specs.get("model"),
        "length_cm": base.length_cm(specs.get("lengte")), "power_hp": int(hp[1]) if hp else None,
        "mileage": base.digits(specs.get("kilometerstand")), "year": base.year_of(specs.get("bouwjaar")),
        "gear": GEAR.get(specs.get("transmissie", "").lower(), ""), "fuel": specs.get("brandstof"),
        "beds": base.digits(specs.get("slaapplaatsen")) or None, "seats": int(seats[1]) if seats else None,
        "image": src if src.startswith(BASE) else None,
    }
    return {k: v for k, v in found.items() if v not in (None, "") and v != listing.get(k)}


def details(listing):
    """Reads one advert page."""
    return parse_details(base.fetch(listing["url"], NAME), listing)
