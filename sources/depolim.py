"""Depolim Motorhomes in Lommel, a Belgian dealer for Hobby, Crosscamp and Sun Living with used vans of many makes.

robots.txt allows everything. The site's own campervan filter and its page number are ordinary GET parameters. Year,
mileage, van make and size are on the advert page.
"""
import re

from . import base
from .base import LayoutError, SearchResult

KEY = "depolim"
NAME = "Depolim Motorhomes"
BASE = "https://www.depolim.be"
LINK = BASE + "/camperverkoop-categorie/campers/?_type=buscamper"
COUNTRIES = ["BE"]
NOTES = ("Belgische dealer in Lommel met nieuwe en tweedehands buscampers. Bouwjaar, kilometerstand, lengte en basisvoertuig "
         "staan in de advertentie zelf.")


def _text(node):
    return " ".join(node.get_text(" ", strip=True).split()) if node else ""


def _card(node):
    """A listing, or None for a sold vehicle."""
    link = node.select_one('a[href*="/camperverkoop/"]')
    number = re.search(r"\bpost-(\d+)\b", " ".join(node.get("class", [])))
    title, price = _text(node.select_one("h4")), _text(node.select_one(".meer-lezen"))
    if not link or not number or not title:
        raise LayoutError(f"{NAME}: advertentie niet leesbaar")
    if re.search(r"verkocht", price, re.I):
        return None
    prices = re.findall(r"€\s*(\d[\d.]*)", price)             # "Van € 80.990,00 nu € 72.990,00": the last one counts
    image = node.select_one("img[data-lazy-src], img[src^='https:']")
    condition = _text(node.select_one(".categorie"))
    return base.make_listing(
        KEY, number[1], link["href"], title, base.digits(prices[-1]) if prices else None, body="Buscamper",
        description=f"Conditie: {condition}" if condition else "",
        seats=base.digits(_text(node.select_one(".kenmerken"))), country="BE", city="Lommel", seller=NAME,
        seller_type="dealer", image=(image.get("data-lazy-src") or image["src"]) if image else None)


def parse_page(page):
    """Returns (listings, number of cards, number of matches, number of pages)."""
    total, pages = re.search(r'"total_rows":(\d+)', page), re.search(r'"total_pages":(\d+)', page)
    nodes = base.soup(page).select(".facetwp-template article.camperverkoop-item")
    if not total or not pages or (int(total[1]) and not nodes):
        raise LayoutError(f"{NAME}: voorraad niet gevonden")
    return [x for x in map(_card, nodes) if x], len(nodes), int(total[1]), int(pages[1])


def search(limits, max_pages):
    if limits.get("countries") and "BE" not in limits["countries"]:
        return SearchResult([], 0, True)
    found, cards, total, complete = {}, 0, None, False
    for page in range(1, max_pages + 1):
        if page > 1:
            base.pause(3)
        items, count, total, pages = parse_page(base.fetch(LINK + (f"&_paged={page}" if page > 1 else ""), NAME))
        cards += count
        for item in items:
            if (item["price"] or 0) <= (limits.get("price_to") or 10**9):
                found.setdefault(item["id"], item)
        if page >= pages:
            complete = cards >= total
            break
    return SearchResult(list(found.values()), total, complete)


def parse_details(page, listing):
    doc = base.soup(page)
    specs = {}
    for row in doc.select(".eigenschappen .eigenschap"):
        label = _text(row.select_one("p"))
        if label:
            specs[label.lower()] = _text(row).removeprefix(label).strip()
    if not specs:
        raise LayoutError(f"{NAME}: advertentie niet leesbaar")
    lines = [_text(x) for x in doc.select(".content-editor p, .content-editor li, .content-editor h2, .content-editor h3")
             if not x.find(["p", "li"])]
    lines = [x for x in dict.fromkeys(lines) if x and not re.search(r"@|\+32|\b0\d{3} ?\d{3}", x)]
    text, engine = "\n".join(lines), specs.get("motorisatie", "")
    registered = re.search(r"Eerste inschrijving: ?([\d/.-]+)", text, re.I)
    chassis = re.search(r"Basisvoertuig: ?([^\n]+)", text, re.I)
    hp = re.search(r"\b(\d{2,3}) ?pk\b", engine, re.I)
    size = re.match(r"l (\d+(?:[.,]\d+)?)", specs.get("afmetingen", ""), re.I)
    make = specs.get("merk", "")
    found = {
        "description": "\n".join([f"Conditie: {specs['conditie']}"] * bool(specs.get("conditie")) + lines),
        "version": engine or (f"op {chassis[1]}" if chassis else ""), "make": "" if make.lower() == "overige" else make,
        "length_cm": base.length_cm(f"{size[1]} m") if size else None, "power_hp": int(hp[1]) if hp else None,
        "year": (base.year_of(registered[1]) if registered else None) or base.year_of(specs.get("bouwjaar")),
        "mileage": base.digits(next((v for k, v in specs.items() if "km" in k or "kilometer" in k), None)),
        "gear": "Automaat" if re.search("automaat", engine, re.I) else "",
        "beds": base.digits(specs.get("aantal slaapplaatsen")), "seats": base.digits(specs.get("zitplaatsen")),
    }
    return {k: v for k, v in found.items() if v not in (None, "") and v != listing.get(k)}


def details(listing):
    """Reads one advert page."""
    return parse_details(base.fetch(listing["url"], NAME), listing)
