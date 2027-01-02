"""DE JONG Kampeer & Recreatie in Hillegom, a dealer for Hymer, Carado, Crosscamp and Bürstner.

Only the page with used buscampers is read. robots.txt allows it, but not the filter addresses, which are not used.
Most titles end with the make of the van ("Carado CV 540 Fiat"). Equipment is on the advert page.
"""
import re
import urllib.parse

from . import base
from .base import LayoutError, SearchResult

KEY = "dejong"
NAME = "De Jong Kampeer & Recreatie"
BASE = "https://www.dejongrecreatie.nl"
LINK = BASE + "/showroom/actueel-verkoopaanbod/buscamper-occasions/"
COUNTRIES = ["NL"]
NOTES = "Nederlandse dealer in Hillegom. Alleen de gebruikte buscampers worden gelezen."
QUICK_PAGES = 20        # the order is by make, so every scan reads all (now 1) pages
PAUSE = DETAIL_PAUSE = 3
GEAR = {"handgeschakeld": "Handgeschakeld", "automaat": "Automaat"}


def _text(node):
    return " ".join(node.get_text(" ", strip=True).split()) if node else ""


def _card(node):
    """A listing, or None for a camper that is already sold."""
    id, title = re.search(r"-(rhc\d+)/?$", node.get("href", "")), _text(node.select_one(".title"))
    if not id or not title:
        raise LayoutError(f"{NAME}: advertentie niet leesbaar")
    price, old = node.select_one(".occasion-card__price"), _text(node.select_one(".old-price"))
    if re.search(r"\bverkocht\b", f"{_text(price)} {_text(node.select_one('.occasion-card__label'))}", re.I):
        return None
    amount = re.search(r"€\s*(\d[\d.]*)", _text(price).replace(old, "", 1) if old else _text(price))
    img = node.select_one("img[data-src]")

    def spec(icon):
        return _text(node.select_one(f".icon-{icon}"))

    return base.make_listing(
        KEY, id[1], urllib.parse.urljoin(BASE, node["href"]), title, base.digits(amount[1]) if amount else None, body="Buscamper",
        year=base.year_of(spec("calendar")), mileage=base.digits(spec("road")), beds=base.digits(spec("bed")),
        seats=base.digits(spec("chair")), country="NL", city="Hillegom", seller=NAME, seller_type="dealer",
        image=urllib.parse.urljoin(BASE, img["data-src"]) if img else None)


def parse_page(page):
    """Returns (listings, number of cards, last page number the page links to)."""
    doc = base.soup(page)
    box = doc.select_one(".occasions__cards")
    if not box:
        raise LayoutError(f"{NAME}: voorraad niet gevonden")
    nodes = box.select("a.occasion-card")
    numbers = [int(a["data-page"]) for a in doc.select(".occasion-pagination a[data-page]") if a["data-page"].isdigit()]
    return [x for x in map(_card, nodes) if x], len(nodes), max(numbers, default=1)


def search(limits, max_pages):
    if limits.get("countries") and "NL" not in limits["countries"]:
        return SearchResult([], 0, True)
    found, cards, complete = {}, 0, False
    for page in range(1, max_pages + 1):
        if page > 1:
            base.pause(PAUSE)
        items, count, last = parse_page(base.fetch(LINK + (f"{page}/" if page > 1 else ""), NAME))
        cards += count
        for item in items:
            if (item["price"] or 0) <= (limits.get("price_to") or 10**9) and (item["year"] or 9999) >= (limits.get("year_from") or 0):
                found.setdefault(item["id"], item)
        if page >= last:
            complete = True
            break
    return SearchResult(list(found.values()), cards if complete else None, complete)


def parse_details(page, listing):
    doc = base.soup(page)
    specs = {}
    for row in doc.select("table.specifications tr"):
        cells = row.find_all("td")
        if len(cells) == 2:
            specs[_text(cells[0]).lower()] = _text(cells[1])
    if not specs:
        raise LayoutError(f"{NAME}: advertentie niet leesbaar")
    lines = [_text(x) for x in doc.select(".accessory-list > div")]
    block = doc.select_one(".camper-info__text")
    for line in (block.get_text("\n", strip=True).split("\n") if block else []):
        if re.match(r"\W*(?:waarom kiezen voor|deze camper is door ons gecontroleerd)", line, re.I):
            break                               # the same sales text under every advert
        lines.append(line)
    found = {
        "description": "\n".join(filter(None, lines)), "make": specs.get("merk"), "model": specs.get("type"),
        "length_cm": base.length_cm(specs.get("lengte") or specs.get("totale lengte")),
        "power_hp": base.digits(specs.get("vermogen (pk)")), "mileage": base.digits(specs.get("km stand")),
        "year": base.year_of(specs.get("bouwjaar")), "gear": GEAR.get(specs.get("transmissie", "").lower(), ""),
        "fuel": specs.get("brandstof"), "beds": base.digits(specs.get("slaapplaatsen")),
        "seats": base.digits(specs.get("zitplaatsen")),
    }
    return {k: v for k, v in found.items() if v not in (None, "") and v != listing.get(k)}


def details(listing):
    """Reads one advert page."""
    return parse_details(base.fetch(listing["url"], NAME), listing)
