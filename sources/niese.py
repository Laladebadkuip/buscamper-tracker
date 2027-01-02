"""Niese Caravan in Frauenstein near Dresden, a German dealer that sells only used campers and caravans.

robots.txt allows everything. All vehicles are on one page; the category keeps only the panel vans. The chassis, the
length and the equipment are on the advert page.
"""
import re
import urllib.parse

from . import base
from .base import LayoutError, SearchResult
from .caravana import _without_contact

KEY = "niese"
NAME = "Niese Caravan"
BASE = "https://niese-caravan.de"
LINK = BASE + "/fahrzeuge/"
COUNTRIES = ["DE"]
NOTES = ("Duitse dealer in Frauenstein bij Dresden met alleen gebruikte campers. Kleine maar gevarieerde voorraad; het "
         "basisvoertuig en de lengte staan in de advertentie zelf.")
QUICK_PAGES = DEEP_PAGES = 1
GEAR = {"schaltgetriebe": "Handgeschakeld", "automatik": "Automaat"}


def _text(node):
    return " ".join(node.get_text(" ", strip=True).split()) if node else ""


def _card(node):
    """A listing, or None for another kind of vehicle or one that is sold or reserved."""
    def part(name):
        return _text(node.select_one(f".vehicle-{name}"))

    number, category = node.get("data-post-id"), part("category")
    if not number or not node.get("href") or not category:
        raise LayoutError(f"{NAME}: advertentie niet leesbaar")
    if category != "Kastenwagen" or re.search(r"verkauft|reserviert", _text(node.select_one(".thumbnail-badges")), re.I):
        return None
    img = node.select_one("img[src^=https]")
    return base.make_listing(
        KEY, number, urllib.parse.urljoin(BASE, node["href"]), f"{part('make')} {part('model')}", base.digits(part("price")),
        make=part("make"), model=part("model"), body=category, year=base.year_of(part("first-registration")),
        mileage=base.digits(part("mileage")), gear=GEAR.get(part("gearbox").lower(), ""), beds=base.digits(part("number-of-bunks")),
        country="DE", city="Frauenstein", seller=NAME, seller_type="dealer", image=img["src"] if img else None)


def parse_page(page):
    """Returns (campervans, number of vehicles of every kind)."""
    nodes = base.soup(page).select("a.vehicle-archive-teaser")
    if not nodes:
        raise LayoutError(f"{NAME}: voorraad niet gevonden")
    return [x for x in map(_card, nodes) if x], len(nodes)


def search(limits, max_pages):
    if limits.get("countries") and "DE" not in limits["countries"]:
        return SearchResult([], 0, True)
    items, _ = parse_page(base.fetch(LINK, NAME))
    kept = [x for x in items if (x["price"] or 0) <= (limits.get("price_to") or 10**9)
            and (x["year"] or 9999) >= (limits.get("year_from") or 0)]
    return SearchResult(kept, len(items), True)


def parse_details(page, listing):
    doc = base.soup(page)
    specs = {}
    for row in doc.select("dl[data-prop]"):
        if row.dd:
            specs.setdefault(row["data-prop"].removeprefix("vehicle-"), _text(row.dd))
    if "category" not in specs:
        raise LayoutError(f"{NAME}: advertentie niet leesbaar")
    features = list(dict.fromkeys(_text(x) for x in doc.select("li.vehicle-feature")))

    def has(pattern):
        return 1 if any(re.search(pattern, x, re.I) for x in features) else None

    chassis = specs.get("chassis", "")
    lines = [f"Basisfahrzeug: {chassis}" if chassis else "", "Ausstattung: " + ", ".join(features) if features else "",
             f"Heizung: {specs['heating-type']}" if specs.get("heating-type") else ""]
    hp = re.search(r"(\d+) PS", specs.get("power", ""))
    found = {
        "version": f"op {chassis}" if chassis else "", "description": _without_contact("\n".join(filter(None, lines))).strip(),
        "length_cm": base.length_cm(specs.get("dimension-length") or specs.get("length")), "fuel": specs.get("fuel", ""),
        "power_hp": int(hp[1]) if hp else None, "year": base.year_of(specs.get("first-registration")),
        "mileage": base.digits(specs.get("mileage")), "gear": GEAR.get(specs.get("gearbox", "").lower(), ""),
        "beds": base.digits(specs.get("number-of-bunks")), "seats": base.digits(specs.get("seatbelt-seats")),
        "roof": "hefdak" if has(r"aufstelldach|schlafdach") else "", "toilet": has(r"^WC$|toilette"),
        "shower": has(r"^(?!.*au[sß]+en).*dusche"), "solar": has(r"^solar(?!.*vorbereit)"),
        "heating": 1 if specs.get("heating-type") or has(r"^(?!.*sitz).*heizung") else None,
    }
    return {k: v for k, v in found.items() if v not in (None, "") and v != listing.get(k)}


def details(listing):
    """Reads one advert page."""
    return parse_details(base.fetch(listing["url"], NAME), listing)
