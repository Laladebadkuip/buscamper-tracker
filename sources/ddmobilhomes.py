"""DD Mobilhomes in Beveren-Leie, a Belgian dealer for Sunlight, Crosscamp and LMC.

robots.txt allows the stock pages and the adverts. New and used vehicles each have one page. The cards do not always state
the camper type, so other types come through here and are removed by facts.py. Used vehicles state year and mileage on the
card; for new ones the year is on the advert page. The van make is rarely stated.
"""
import re

from . import base
from .base import LayoutError, SearchResult

KEY = "ddmobilhomes"
NAME = "DD Mobilhomes"
BASE = "https://ddmobilhomes.be"
LINK = BASE + "/product-categorie/stockvoertuigen/"
PAGES = [LINK, BASE + "/product-categorie/tweedehands/"]
COUNTRIES = ["BE"]
NOTES = ("Belgische dealer in Beveren-Leie met nieuwe en tweedehands buscampers van Sunlight, Crosscamp en LMC. "
         "Het basisvoertuig wordt zelden vermeld; het bouwjaar van nieuwe campers staat in de advertentie zelf.")
QUICK_PAGES = DEEP_PAGES = 2
MAKES = {"sunlight": "Sunlight", "crosscamp": "Crosscamp", "lmc": "LMC", "laika": "Laika"}
# Semi-integrated lines; Crosscamp also sells one as "EXPDN Van".
SEMI = re.compile(r"\bcrosscamp expdn\b|\blmc tracer\b", re.I)


def _text(node):
    return " ".join(node.get_text(" ", strip=True).split()) if node else ""


def _find(pattern, text):
    m = re.search(pattern, text, re.I)
    return m[1] if m else None


def _card(node):
    """A listing, or None for a sold vehicle or a model line that is certainly not a van."""
    link, number = node.select_one('a[href*="/product/"]'), node.get("data-product-id")
    image = link.select_one("img") if link else None
    title = next((t for t in map(_text, node.select("h1, h2, h3, h4, h5")) if t and "€" not in t), "") or (
        image.get("alt", "") if image else "")
    if not link or not number or not title:
        raise LayoutError(f"{NAME}: advertentie niet leesbaar")
    text, classes = _text(node), " ".join(node.get("class", []))
    if re.search(r"\b(?:uit)?verkocht\b", text, re.I) or "outofstock" in classes:
        return None
    if SEMI.search(title):
        return None
    price = _find(r"Promoprijs\s*€\s*(\d[\d.]*)", text) or _find(r"(?:Totaalprijs|Prijs)\s*€\s*(\d[\d.]*)", text)
    used = "product_cat-tweedehands" in classes
    return base.make_listing(
        KEY, number, link["href"], title, base.digits(price) or None,
        description=f"Conditie: {'Tweedehands' if used else 'Nieuw'}",
        make=next((v for k, v in MAKES.items() if f"product_cat-{k}" in classes), ""),
        body=_find(r"Type camper\s+((?:camper)?van)\b", text) or "", year=base.year_of(_find(r"Bouwjaar\s+(\d{4})", text)),
        mileage=base.digits(_find(r"Kilometerstand\s+(\d[\d.]*)", text)) or None,
        gear="Automaat" if re.search(r"\bautomaat\b", text, re.I) else "", country="BE", city="Beveren-Leie",
        seller=NAME, seller_type="dealer", image=image.get("src") if image else None)


def parse_page(page):
    """Returns (listings, number of cards, total of the page's query or None)."""
    nodes = base.soup(page).select("li.jet-woo-builder-product")
    total = re.search(r'"found_posts":"?(\d+)', page)
    if not nodes and not (total and total[1] == "0"):
        raise LayoutError(f"{NAME}: voorraad niet gevonden")
    return [x for x in map(_card, nodes) if x], len(nodes), int(total[1]) if total else None


def search(limits, max_pages):
    if limits.get("countries") and "BE" not in limits["countries"]:
        return SearchResult([], 0, True)
    found, seen, complete = {}, 0, max_pages >= len(PAGES)
    for i, url in enumerate(PAGES[:max_pages]):
        if i:
            base.pause(3)
        items, cards, total = parse_page(base.fetch(url, NAME, timeout=60))
        seen += cards
        complete = complete and total is not None and cards >= total
        for item in items:
            if (item["price"] or 0) <= (limits.get("price_to") or 10**9) and (item["year"] or 9999) >= (limits.get("year_from") or 0):
                found.setdefault(item["id"], item)
    return SearchResult(list(found.values()), seen if complete else None, complete)


def parse_details(page, listing):
    doc = base.soup(page)
    body = doc.select_one(".elementor-location-single")
    if not body:
        raise LayoutError(f"{NAME}: advertentie niet leesbaar")
    lines = [_text(li) for li in body.select("li:not(.elementor-icon-list-item)")]
    options = [_text(td) for td in (tr.find("td") for tr in body.select(".jet-listing-dynamic-repeater tr")) if td]
    specs = {}
    for line in lines:
        label, colon, value = line.partition(":")
        if colon and value.strip():
            specs.setdefault(label.strip().lower(), value.strip())
    if not specs:
        raise LayoutError(f"{NAME}: advertentie niet leesbaar")
    icons = " | ".join(_text(x) for x in body.select(".elementor-icon-list-item"))
    gear = specs.get("transmissie", "").lower()
    lines = [x for x in dict.fromkeys(lines + [o for o in options if o]) if not re.match(r"(?:prijs|beschrijving)$", x, re.I)]
    found = {
        "description": "\n".join((listing.get("description") or "").splitlines()[:1] + lines),
        "length_cm": base.length_cm(specs.get("lengte")), "fuel": specs.get("brandstof", ""),
        "power_hp": base.digits(specs.get("pk") or _find(r"(\d{2,3}) ?pk", specs.get("motorisatie", ""))),
        "year": base.year_of(specs.get("1ste inschrijving")) or base.year_of(specs.get("bouwjaar")),
        "mileage": base.digits(specs.get("kilometerstand")) or None,
        "gear": "Automaat" if gear.startswith("auto") else "Handgeschakeld" if re.match("hand|manu", gear) else "",
        "beds": base.digits(specs.get("slaapplaatsen")), "seats": base.digits(
            specs.get("zitplaatsen") or _find(r"zitplaatsen\s*\|?\s*(\d)", icons)),
    }
    return {k: v for k, v in found.items() if v not in (None, "") and v != listing.get(k)}


def details(listing):
    """Reads one advert page."""
    return parse_details(base.fetch(listing["url"], NAME), listing)
