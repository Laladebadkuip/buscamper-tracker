"""M-Motorhomes in Tielt, a Belgian dealer for Weinsberg, VanTourer, Bravia Mobil, Ahorn Camp and Mooveo.

robots.txt allows the stock pages. The site's own campervan filter is an ordinary GET address and shows every match on one
page. Year, mileage, van make and size are on the advert page.
"""
import re
import urllib.parse

from . import base
from .base import LayoutError, SearchResult

KEY = "mmotorhomes"
NAME = "M-Motorhomes"
BASE = "https://m-motorhomes.be"
LINK = BASE + "/voertuigen-zoeken/?jsf=bricks-query-loop:voertuigen&tax=type-voertuig:28"
COUNTRIES = ["BE"]
NOTES = ("Belgische dealer in Tielt met nieuwe en tweedehands buscampers van onder meer Weinsberg, VanTourer en Bravia Mobil. "
         "Bouwjaar, kilometerstand en lengte staan in de advertentie zelf.")
QUICK_PAGES = DEEP_PAGES = 1
CONTACT = re.compile(r"[\w.+-]+@[\w-]+\.\w+|\+32|\b0\d{1,2}[ /]\d{2,3}[ .]\d{2}|\bwww\.|[\U0001F4DE\U0001F4E7\U0001F310\U0001F4AC\U0001F4CD]|"
                     r"wij verdelen|we verdelen|onder voorbehoud|jaar ervaring|onmiddellijk beschikbaar\.", re.I)


def _text(node):
    return " ".join(node.get_text(" ", strip=True).split()) if node else ""


def _gear(text):
    return "Automaat" if re.match("auto", text, re.I) else "Handgeschakeld" if re.match("hand|manu", text, re.I) else ""


def _card(node):
    """A listing, or None for a sold vehicle."""
    link = node.select_one('.card-voertuigenlijst__title a[href*="/voertuigen/"]')
    title = _text(link)
    if not title:
        raise LayoutError(f"{NAME}: advertentie niet leesbaar")
    prices = re.findall(r"€\s*(\d[\d.]*)", _text(node.select_one(".card-voertuigenlijst__price-wrapper")))
    if re.search(r"\bverkocht\b", _text(node), re.I):
        return None
    make, gear = node.select_one('a[href*="/merk/"]'), node.select_one('a[href*="/transmissie/"]')
    image = node.select_one("img.card-voertuigenlijst__img")
    photo = (image.get("data-src") or image.get("src") or "") if image else ""
    return base.make_listing(
        KEY, urllib.parse.urlsplit(link["href"]).path.strip("/").split("/")[-1], link["href"], title,
        base.digits(prices[-1]) if prices else None,          # the old price comes first
        make=_text(make), body="Campervan", gear=_gear(_text(gear)), country="BE", city="Tielt", seller=NAME,
        seller_type="dealer", image=photo if photo.startswith("https:") else None)


def parse_page(page):
    """Returns (listings, number of cards, number of matches the page states or None)."""
    nodes = base.soup(page).select("li.card-voertuigenlijst__wrapper")
    total = re.search(r'"found_posts":"?(\d+)', page)
    if not nodes and not (total and total[1] == "0"):
        raise LayoutError(f"{NAME}: voorraad niet gevonden")
    return [x for x in map(_card, nodes) if x], len(nodes), int(total[1]) if total else None


def search(limits, max_pages):
    if limits.get("countries") and "BE" not in limits["countries"]:
        return SearchResult([], 0, True)
    items, cards, total = parse_page(base.fetch(LINK, NAME, timeout=60))
    kept = [x for x in items if (x["price"] or 0) <= (limits.get("price_to") or 10**9)]
    complete = total is not None and cards >= total
    return SearchResult(kept, total if complete else None, complete)


def _lines(node):
    """The text per line; bold labels and links stay on the line they are part of."""
    for tag in node.select("strong, b, em, i, span, a, u"):
        tag.unwrap()
    node.smooth()
    return [" ".join(x.split()) for x in node.get_text("\0").split("\0")]


def parse_details(page, listing):
    doc = base.soup(page)
    blocks = doc.select(".plp__description, .plp__tab-content-value")
    if not blocks:
        raise LayoutError(f"{NAME}: advertentie niet leesbaar")
    specs = {}
    for li in doc.select(".plp__tab-content-value li"):
        label, colon, value = _text(li).partition(":")
        if colon and value.strip():
            specs[label.strip().lower()] = value.strip()      # the table comes after the free text
    lines = [x for x in dict.fromkeys(line for b in blocks for line in _lines(b)) if x and not CONTACT.search(x)]
    text = "\n".join(lines)

    def number(pattern):
        m = re.search(pattern, text, re.I)
        return m[1] if m else None

    beds = re.search(r"(\d)(?: ?\+ ?(\d))? (?:volwaardige |vaste )?slaapplaatsen", text, re.I)
    new = specs.get("kilometerstand", "").lower() == "nieuw"
    found = {
        "description": ("Conditie: Nieuw\n" if new else "") + text, "year": base.year_of(specs.get("bouwjaar")),
        "mileage": base.digits(specs.get("kilometerstand")), "fuel": specs.get("brandstof", ""),
        "gear": _gear(specs.get("transmissie", "")), "power_hp": base.digits(specs.get("vermogen")),
        "length_cm": base.length_cm(number(r"(?:\blengte|\bL) ?: ?(\d[.,]\d{1,2} ?m\b)")),
        "seats": base.digits(number(r"(\d) (?:gehomologeerde )?zitplaatsen")),
        "beds": int(beds[1]) + int(beds[2] or 0) if beds else None,
    }
    return {k: v for k, v in found.items() if v not in (None, "") and v != listing.get(k)}


def details(listing):
    """Reads one advert page."""
    return parse_details(base.fetch(listing["url"], NAME), listing)
