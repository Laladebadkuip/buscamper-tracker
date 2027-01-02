"""GAST Caravaning in Malsch near Karlsruhe, a German dealer for Pössl, Clever, Hymer, Sunlight and others.

robots.txt allows the stock page and the adverts. The whole campervan stock is on one page, with the base vehicle and
the exact length; mileage, seats, beds and equipment are on the advert page.
"""
import re
import urllib.parse

from . import base
from .base import LayoutError, SearchResult
from .caravana import _without_contact

KEY = "gast"
NAME = "GAST Caravaning"
BASE = "https://www.gast-caravaning.de"
LINK = BASE + "/verkauf/campervan-kastenwagen/"
COUNTRIES = ["DE"]
NOTES = ("Duitse dealer in Malsch bij Karlsruhe met vooral Pössl, Clever, Hymer en Crosscamp. Het basisvoertuig en de lengte "
         "staan in de lijst, de kilometerstand in de advertentie zelf.")
QUICK_PAGES = DEEP_PAGES = 1
GEAR = {"schaltgetriebe": "Handgeschakeld", "automatikgetriebe": "Automaat", "automatik": "Automaat"}


def _text(node):
    return " ".join(node.get_text(" ", strip=True).split()) if node else ""


def _card(node):
    link, title = node.select_one("a.camper-teaser[href]"), _text(node.select_one(".camper-title"))
    if not link or not title:
        raise LayoutError(f"{NAME}: advertentie niet leesbaar")
    slug = urllib.parse.urlsplit(link["href"]).path.strip("/").split("/")[-1]
    chassis = _text(node.select_one(".camper-subtitle"))
    size = re.match(r"L(\d{3,4}) ", _text(node.select_one(".camper-length-width-height")))
    img = node.select_one(".camper-image img[data-lazy-src]")
    new = "neu" in _text(node.select_one(".camper-condition")).lower()
    return base.make_listing(
        KEY, slug, urllib.parse.urljoin(BASE, link["href"]), title, base.digits(_text(node.select_one(".total-price"))),
        version=f"op {chassis}" if chassis else "",
        description="\n".join(filter(None, (f"Basisfahrzeug: {chassis}" if chassis else "", "Neufahrzeug" if new else ""))),
        body=_text(node.select_one(".camper-typeof")), year=base.year_of(_text(node.select_one(".camper-registration"))),
        gear=GEAR.get(_text(node.select_one(".camper-gear")).lower(), ""),
        power_hp=base.digits(_text(node.select_one(".camper-horsepower"))), length_cm=base.length_cm(f"{size[1]} cm") if size else None,
        country="DE", city="Malsch", seller=NAME, seller_type="dealer", image=img["data-lazy-src"] if img else None)


def parse_page(page):
    doc = base.soup(page)
    nodes, total = doc.select(".results-item"), re.search(r"Suche ergab (\d+) Treffer", _text(doc))
    if not nodes:
        raise LayoutError(f"{NAME}: voorraad niet gevonden")
    return [_card(n) for n in nodes], int(total[1]) if total else None


def search(limits, max_pages):
    if limits.get("countries") and "DE" not in limits["countries"]:
        return SearchResult([], 0, True)
    items, total = parse_page(base.fetch(LINK, NAME))
    kept = [x for x in items if (x["price"] or 0) <= (limits.get("price_to") or 10**9)
            and (x["year"] or 9999) >= (limits.get("year_from") or 0)]
    return SearchResult(kept, total, total is not None and len(items) >= total)


def parse_details(page, listing):
    doc = base.soup(page)
    specs = {}
    for box in doc.select(".infobox, .icon-infobox"):
        value, label = box.select_one("h3"), box.select_one("span")
        if value and label:
            specs.setdefault(_text(label).lower(), _text(value))
    if "typ" not in specs:
        raise LayoutError(f"{NAME}: advertentie niet leesbaar")
    features = [_text(x) for x in doc.select(".infobox.feature .info-title")]
    extras = [_text(x) for x in doc.select(".weitere-details li")]

    def has(pattern):
        return 1 if any(re.search(pattern, x, re.I) for x in features) else None

    lines = [listing.get("description") or "", *extras, "Ausstattung: " + ", ".join(features) if features else "",
             f"Betten: {specs['betten']}" if specs.get("betten") else ""]
    hp = re.search(r"(\d+) PS", specs.get("motorleistung", ""))
    found = {
        "description": _without_contact("\n".join(filter(None, lines))).strip(), "length_cm": base.length_cm(specs.get("länge")),
        "mileage": base.digits(specs.get("kilometerstand")), "power_hp": int(hp[1]) if hp else None,
        "year": base.year_of(specs.get("erstzulassung")) or base.year_of(specs.get("modelljahr")),
        "fuel": specs.get("kraftstoff", "").capitalize(), "gear": GEAR.get(specs.get("getriebe", "").lower(), ""),
        "beds": base.digits(specs.get("schlafplätze")), "seats": base.digits(specs.get("sitzplätze mit gurt")),
        "roof": "hefdak" if has(r"aufstelldach|schlafdach") else "", "toilet": has(r"\bWC\b|toilette"),
        "shower": has(r"^(?!.*au[sß]+en).*dusche"), "heating": has(r"standheizung"), "solar": has(r"^solar(?!.*vorbereit)"),
    }
    return {k: v for k, v in found.items() if v not in (None, "") and v != listing.get(k)}


def details(listing):
    """Reads one advert page."""
    return parse_details(base.fetch(listing["url"], NAME), listing)
