"""Poptop Campers in Noordwijkerhout, a dealer in used campers with a pop-up roof (California, Marco Polo, Nugget).

The whole stock is on one page, sold campers included. robots.txt allows everything. Equipment is on the advert page.
"""
import re
import urllib.parse

from . import base
from .base import LayoutError, SearchResult

KEY = "poptop"
NAME = "Poptop Campers"
BASE = "https://www.poptop.nl"
LINK = BASE + "/aanbod/"
COUNTRIES = ["NL"]
NOTES = ("Nederlandse dealer in Noordwijkerhout met alleen hefdakcampers, vooral Volkswagen California en Mercedes Marco Polo. "
         "De lengte wordt niet vermeld.")
QUICK_PAGES = DEEP_PAGES = 1
DETAIL_PAUSE = 3


def _text(node):
    return " ".join(node.get_text(" ", strip=True).split()) if node else ""


def _gear(text):
    return "Automaat" if re.search("automaat", text, re.I) else "Handgeschakeld" if re.search("handgeschakeld", text, re.I) else ""


def _card(node):
    """A listing, or None for a camper that is already sold."""
    link, title = node.select_one('a[href*="/aanbod/"]'), _text(node.select_one("h2"))
    if not link or not title:
        raise LayoutError(f"{NAME}: advertentie niet leesbaar")
    if re.search(r"\bverkocht\b", _text(node.select_one(".occasion-status")), re.I):
        return None
    meta, stamp = [_text(x) for x in node.select(".pt-row span")], node.get("data-datum", "")
    price = _text(node.select_one(".price"))                    # "52950" or "Op aanvraag"
    img = node.select_one("img[src]")
    engine = next((x for x in meta if re.match(r"\d+\s*PK\b", x, re.I)), "")
    return base.make_listing(
        KEY, node["data-id"], urllib.parse.urljoin(BASE, link["href"]), title,
        base.digits(price) if re.fullmatch(r"[€\s]*\d[\d.]*[\s,-]*", price) else None,
        version=_text(node.select_one(".pt-subtitle")), description="\n".join(meta), body="Buscamper",
        mileage=base.digits(next((x for x in meta if re.fullmatch(r"[\d.]+ KM", x, re.I)), None)),
        year=base.year_of(next((x for x in meta if re.fullmatch(r"(?:19|20)\d{2}", x)), None)),
        gear=_gear(" ".join(meta)), power_hp=base.digits(engine), country="NL", city="Noordwijkerhout", seller=NAME,
        seller_type="dealer", listed_at=int(stamp) if re.fullmatch(r"1\d{9}", stamp) else None,
        image=urllib.parse.urljoin(BASE, img["src"]) if img else None)


def parse_page(page):
    """Returns (listings, number of cards)."""
    nodes = base.soup(page).select(".box[data-id]")
    if not nodes:
        raise LayoutError(f"{NAME}: voorraad niet gevonden")
    return [x for x in map(_card, nodes) if x], len(nodes)


def search(limits, max_pages):
    if limits.get("countries") and "NL" not in limits["countries"]:
        return SearchResult([], 0, True)
    items, cards = parse_page(base.fetch(LINK, NAME))
    kept = [x for x in items if (x["price"] or 0) <= (limits.get("price_to") or 10**9)
            and (x["year"] or 9999) >= (limits.get("year_from") or 0)]
    return SearchResult(kept, cards, True)


def parse_details(page, listing):
    doc = base.soup(page)
    specs = {}
    for li in doc.select("#pt-overzicht .pt-specs li"):
        cells = li.find_all("span", recursive=False)
        if len(cells) == 2:
            specs[_text(cells[0]).lower()] = _text(cells[1])
    if not specs:
        raise LayoutError(f"{NAME}: advertentie niet leesbaar")
    lines = [f"{k.capitalize()}: {specs[k]}" for k in ("motor", "aandrijving") if specs.get(k)]
    lines += [_text(x) for x in doc.select("#pt-omschrijving p")]
    equipment = [_text(x) for x in doc.select("#pt-auto li, #pt-camper li")]

    def count(word):
        return base.digits(next((x for x in equipment if re.fullmatch(rf"\d {word}", x, re.I)), None))

    hp = re.search(r"(\d+)\s*pk", specs.get("motor", ""), re.I)
    found = {
        "description": "\n".join(filter(None, lines + equipment)), "power_hp": int(hp[1]) if hp else None,
        "mileage": base.digits(specs.get("kilometerstand")), "year": base.year_of(specs.get("bouwjaar")),
        "gear": _gear(specs.get("transmissie", "")), "beds": count("slaapplaatsen"), "seats": count("zitplaatsen"),
    }
    return {k: v for k, v in found.items() if v not in (None, "") and v != listing.get(k)}


def details(listing):
    """Reads one advert page."""
    return parse_details(base.fetch(listing["url"], NAME), listing)
