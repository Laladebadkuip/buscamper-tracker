"""Dicar Motorhomes, a large Belgian camper dealer (showrooms in Geel and Wetteren).

The used stock page filters on body type with an ordinary GET parameter. robots.txt allows the stock pages and the
adverts. Length is only on the advert page, so details() is needed for it.
"""
import re
import urllib.parse

from . import base
from .base import LayoutError, SearchResult

KEY = "dicar"
NAME = "Dicar Motorhomes"
BASE = "https://www.dicar.be"
LINK = BASE + "/motorhomekopen/tweedehands/?_sfm_build_type=Minivan-,-Van"
COUNTRIES = ["BE"]
NOTES = ("Grote Belgische dealer in Geel en Wetteren, met eigen tweedehands voorraad. De lengte staat in de advertentie "
         "zelf. De brandstof wordt niet vermeld.")
GEAR = {"manueel": "Handgeschakeld", "automaat": "Automaat"}


def _text(node):
    return " ".join(node.get_text(" ", strip=True).split()) if node else ""


def _find(pattern, text):
    m = re.search(pattern, text, re.I)
    return m[1] if m else None


def _card(node):
    """A listing, or None for a vehicle that is already sold."""
    link, saved = node.select_one('a[href*="/mobilhome/"]'), node.select_one("[post-id]")
    title = _text(node.select_one("h3"))
    if not link or not saved or not title:
        raise LayoutError(f"{NAME}: advertentie niet leesbaar")
    foot = _text(node.select_one("[class*='content--price']"))
    if re.search(r"\bverkocht\b", foot, re.I):
        return None
    specs = [_text(li) for li in node.select(".c-motorhome-list li")]
    text = " | ".join(specs)
    place = node.select_one('img[alt="Locatie"]')
    img = node.select_one(".c-motorhomes-image img.wp-post-image")
    beds = _find(r"slaapplaatsen \(([^)]+)\)", text) or ""
    return base.make_listing(
        KEY, saved["post-id"], urllib.parse.urljoin(BASE, link["href"]), title,
        base.digits(_find(r"Dicar prijs\s*€\s*([\d.]+)", foot)), body="Campervan",
        year=base.year_of(_find(r"Eerste inschrijving:\s*([\d-]+)", text)),
        mileage=base.digits(_find(r"Aantal km:\s*([\d.]+)", text)),
        gear=next((GEAR[s.lower()] for s in specs if s.lower() in GEAR), ""),
        seats=base.digits(_find(r"(\d+) zitplaats", text)), beds=base.digits(_find(r"(\d+) slaapplaats", text)),
        roof="hefdak" if beds.lower() == "pop-up dak" else "", country="BE", city=_text(place.parent) if place else "",
        seller=NAME, seller_type="dealer", image=img.get("src") if img else None)


def parse_page(page):
    """Returns (listings, number of cards, last page number the page links to)."""
    doc = base.soup(page)
    box = doc.select_one("#products")
    if not box:
        raise LayoutError(f"{NAME}: voorraad niet gevonden")
    nodes = box.select(".c-motorhomes-item")
    numbers = [int(_text(x)) for x in doc.select(".page-numbers") if _text(x).isdigit()]
    return [x for x in map(_card, nodes) if x], len(nodes), max(numbers, default=1)


def search(limits, max_pages):
    if limits.get("countries") and "BE" not in limits["countries"]:
        return SearchResult([], 0, True)
    found, cards, complete = {}, 0, False
    for page in range(1, max_pages + 1):
        if page > 1:
            base.pause()
        items, count, last = parse_page(base.fetch(LINK + (f"&sf_paged={page}" if page > 1 else ""), NAME))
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
    for row in doc.select(".c-motorhomes-icons__item"):
        value, label = row.select_one(".c-motorhomes-icons__item__value"), row.select_one("span")
        if value and label and label is not value:
            specs[_text(label).lower()] = _text(value)
    if not specs:
        raise LayoutError(f"{NAME}: advertentie niet leesbaar")
    parts = {_text(f.select_one("h5")): [_text(li) for li in f.select("li")] for f in doc.select("#features .c-feature")}

    def has(section, pattern):
        return 1 if any(re.search(pattern, x, re.I) for x in parts.get(section, [])) else None

    crumbs = [_text(x) for x in doc.select("#breadcrumbs a, #breadcrumbs .breadcrumb_last")]
    known = len(crumbs) == 4 and crumbs[1] == "Tweedehands"           # Home > Tweedehands > make > model
    lines = [f"{k}: {specs[k.lower()]}" for k in ("Onderstel", "Motortype", "LxBxH", "Opbouwtype", "Bedtype achter",
                                                  "Maximaal toegelaten massa") if specs.get(k.lower())]
    lines += [f"{k}: {', '.join(v)}" for k, v in parts.items() if k and v]
    found = {
        # the base vehicle is a separate field here; in the version text it is recognised like in any other advert
        "version": f"op {specs['onderstel']}" if specs.get("onderstel") else "",
        "description": "\n".join(lines), "make": crumbs[2] if known else "", "model": crumbs[3] if known else "",
        "length_cm": base.length_cm(specs.get("lxbxh", "").split(" x ")[0]),
        "power_hp": base.digits(specs.get("vermogen motor")), "mileage": base.digits(specs.get("kilometerstand")),
        "year": base.year_of(specs.get("eerste inschrijving")), "gear": GEAR.get(specs.get("versnellingsbak", "").lower(), ""),
        "beds": base.digits(specs.get("slaapplaatsen")), "seats": base.digits(specs.get("zitplaatsen")),
        "city": specs.get("locatie", ""),
        "roof": "hefdak" if specs.get("bedtype achter", "").lower() == "pop-up dak" or has("Slapen", r"hefdak|pop-?up") else "",
        "toilet": has("Badkamer", r"\bwc cassette|\btoilet\b|\bcassettetoilet"),
        "shower": has("Badkamer", r"^(?!.*buiten).*douche"),
        "heating": has("Verwarming en water", r"^(?!.*(?:stoel|voorruit|spiegel)).*(?:verwarming|\bverw\.|\bkachel|truma combi)"),
        "solar": has("Electra", r"zonnepane"),
    }
    return {k: v for k, v in found.items() if v not in (None, "") and v != listing.get(k)}


def details(listing):
    """Reads one advert page."""
    return parse_details(base.fetch(listing["url"], NAME), listing)
