"""CTM Motorhomes, a Belgian camper dealer (showrooms in Lier and Maldegem) selling Karmann, Sun Living and Florium vans.

robots.txt allows everything. All vehicles, new and used, are on one page, with the van make in the engine text and the
size in the class names of the card. The equipment is on the advert page.
"""
import datetime
import re
import urllib.parse

from . import base
from .base import LayoutError, SearchResult

KEY = "ctm"
NAME = "CTM Motorhomes"
BASE = "https://ctmmotorhomes.be"
LINK = BASE + "/aanbod/"
COUNTRIES = ["BE"]
NOTES = ("Belgische dealer in Lier en Maldegem met nieuwe en tweedehands buscampers, vooral Karmann en Sun Living. "
         "Het basisvoertuig staat er bijna altijd bij.")
QUICK_PAGES = DEEP_PAGES = 1


def _text(node):
    return " ".join(node.get_text(" ", strip=True).split()) if node else ""


def _power(text):
    m = re.search(r"\b(\d{2,3}) ?-?pk\b", text, re.I)
    return int(m[1]) if m else None


def _added(value):
    try:
        return datetime.datetime.strptime(value or "", "%Y%m%d%H%M").replace(tzinfo=datetime.timezone.utc).timestamp()
    except ValueError:
        return None


def _card(node):
    """A listing, or None for a sold vehicle or another type of camper."""
    link = node.select_one('.title a[href*="/listings/"]')
    title = _text(link)
    if not title:
        raise LayoutError(f"{NAME}: advertentie niet leesbaar")
    classes = node.get("class", [])

    def tagged(pattern):
        return next((m for m in (re.fullmatch(pattern, c) for c in classes) if m), None)

    if tagged(r"verkocht-\d+") or re.search(r"uitverkocht|\bverkocht\b", _text(node), re.I):
        return None
    if tagged(r"(?:half-integraal|integraal|alkoof|alkoof-camper|caravan)-\d+"):
        return None

    def value(name):
        return _text(node.select_one(f".{name} .value"))

    year, size, mileage = tagged(r"(20\d\d)-\d+"), tagged(r"(\d)-(\d\d)m?-x-.*"), base.digits(node.get("data-mileage"))
    image = node.select_one(".image img[src]")
    condition = value("condition")
    return base.make_listing(
        KEY, urllib.parse.urlsplit(link["href"]).path.strip("/").split("/")[-1], link["href"], title,
        base.digits(node.get("data-price")) or None, version=value("engine"),
        description=f"Conditie: {condition}" if condition else "", body="Campervan" if tagged(r"campervan-\d+") else "",
        year=int(year[1]) if year else None, mileage=mileage or None, fuel=value("fuel"),
        gear="Automaat" if tagged(r"automaat-\d+") else "Handgeschakeld" if tagged(r"(?:manueel|handgeschakeld)-\d+") else "",
        power_hp=_power(value("engine")), length_cm=base.length_cm(f"{size[1]},{size[2]} m") if size else None,
        seats=base.digits(value("zitplaatsen")), beds=base.digits(value("slaapplaats")), country="BE",
        city="Maldegem" if tagged(r"maldegem-\d+") else "Lier" if tagged(r"lier-\d+") else "",
        seller=NAME, seller_type="dealer", listed_at=_added(node.get("data-date")), image=image["src"] if image else None)


def parse_page(page):
    """Returns (listings, number of cards, total the page states)."""
    doc = base.soup(page)
    total = base.digits(_text(doc.select_one(".stm-listing-directory-total-matches")))
    cards = doc.select(".listing-list-loop")
    if total is None or (total and not cards):
        raise LayoutError(f"{NAME}: voorraad niet gevonden")
    return [x for x in map(_card, cards) if x], len(cards), total


def search(limits, max_pages):
    if limits.get("countries") and "BE" not in limits["countries"]:
        return SearchResult([], 0, True)
    items, cards, total = parse_page(base.fetch(LINK, NAME, timeout=60))
    kept = [x for x in items if (x["price"] or 0) <= (limits.get("price_to") or 10**9)
            and (x["year"] or 9999) >= (limits.get("year_from") or 0)]
    return SearchResult(kept, total, cards >= total)


def parse_details(page, listing):
    doc = base.soup(page)
    specs = {}
    for row in doc.select(".data-list-item"):
        label = _text(row.select_one(".item-label"))
        if label:
            specs[label.lower()] = _text(row).removeprefix(label).strip()
    if not specs:
        raise LayoutError(f"{NAME}: advertentie niet leesbaar")
    for junk in doc.select("script, style, form"):
        junk.decompose()
    text = doc.get_text("\n", strip=True)
    m = re.search(r"^Beschrijving$(.*?)^(?:\(Onder voorbehoud|Waar kan je deze)", text, re.S | re.M)
    lines = list(dict.fromkeys(" ".join(x.split()) for x in (m[1] if m else "").splitlines() if x.strip()))
    if specs.get("conditie"):
        lines.insert(0, f"Conditie: {specs['conditie']}")
    size = re.match(r"(\d[.,]\d+)m? ?x", specs.get("afmeting", ""))
    found = {
        "description": "\n".join(lines), "version": specs.get("motor", ""), "power_hp": _power(specs.get("motor", "")),
        "length_cm": base.length_cm(f"{size[1]} m") if size else None, "year": base.year_of(specs.get("bouwjaar")),
        "mileage": base.digits(specs.get("kilometerstand")) or None,
        "gear": {"automaat": "Automaat", "manueel": "Handgeschakeld"}.get(specs.get("versnellingsbak", "").lower(), ""),
        "seats": base.digits(specs.get("zitplaatsen")), "beds": base.digits(specs.get("slaapplaatsen")),
    }
    return {k: v for k, v in found.items() if v not in (None, "") and v != listing.get(k)}


def details(listing):
    """Reads one advert page."""
    return parse_details(base.fetch(listing["url"], NAME), listing)
