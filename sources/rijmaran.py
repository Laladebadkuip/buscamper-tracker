"""Rijmaran in Brugge, a Belgian dealer for Weinsberg, Pilote and LMC.

robots.txt allows everything except its shop cart, editor and API. Only the page with vehicles that are in the showroom is
read, not the models that still have to be ordered. Caravans and other campers on that page are skipped.
"""
import re
import urllib.parse

from . import base
from .base import LayoutError, SearchResult

KEY = "rijmaran"
NAME = "Rijmaran"
BASE = "https://www.rijmaran.be"
LINK = BASE + "/direct-leverbaar"
COUNTRIES = ["BE"]
NOTES = ("Belgische dealer in Brugge met nieuwe en tweedehands buscampers van onder meer Weinsberg, Pilote en LMC. Alleen wat "
         "direct leverbaar is. Bij nieuwe campers staat geen bouwjaar; de lengte staat in de advertentie zelf.")
QUICK_PAGES = DEEP_PAGES = 1


def _text(node):
    return " ".join(node.get_text(" ", strip=True).split()) if node else ""


def _image(node):
    """The photo's own address is a parameter of the site's resizing address."""
    img = node.select_one(".foto img[src]")
    if not img:
        return None
    url = urllib.parse.parse_qs(urllib.parse.urlsplit(img["src"]).query).get("url", [img["src"]])[0]
    return url if url.startswith("https://") else None


def _card(node):
    """A listing, or None for a caravan, another type of camper or a sold vehicle."""
    path = urllib.parse.urlsplit(node["href"]).path
    if not path.startswith("/motorhomes/"):
        return None
    name, version = _text(node.select_one("h2")), _text(node.select_one(".uitvoering"))
    if not name:
        raise LayoutError(f"{NAME}: advertentie niet leesbaar")
    kind, labels = _text(node.select_one(".meta")), _text(node.select_one(".labels"))
    if (kind and kind.lower() != "campervan") or re.search(r"verkocht", labels, re.I):
        return None
    prices = re.findall(r"€\s*(\d[\d.]*)", _text(node.select_one(".prijs")))
    return base.make_listing(
        KEY, path.strip("/").split("/")[-1], BASE + path, f"{name} {version}", base.digits(prices[-1]) if prices else None,
        description=_text(node.select_one(".body p.muted")), body=kind, country="BE", city="Brugge", seller=NAME,
        seller_type="dealer", image=_image(node))


def parse_page(page):
    """Returns (listings, number of cards, total the page states)."""
    doc = base.soup(page)
    nodes = doc.select("a.v-card[href]")
    m = re.search(r"\b(\d+) voertuig(?:en)?\b", _text(doc.select_one("main")))
    if not m or (int(m[1]) and not nodes):
        raise LayoutError(f"{NAME}: voorraad niet gevonden")
    return [x for x in map(_card, nodes) if x], len(nodes), int(m[1])


def search(limits, max_pages):
    if limits.get("countries") and "BE" not in limits["countries"]:
        return SearchResult([], 0, True)
    items, cards, total = parse_page(base.fetch(LINK, NAME))
    kept = [x for x in items if (x["price"] or 0) <= (limits.get("price_to") or 10**9)]
    return SearchResult(kept, total, cards >= total)


def parse_details(page, listing):
    doc = base.soup(page)
    table = doc.select_one("dl.specs")
    if not table:
        raise LayoutError(f"{NAME}: advertentie niet leesbaar")
    specs = {_text(dt).lower(): _text(dt.find_next("dd")) for dt in table.select("dt")}
    prose = doc.select_one("main .prose")
    lines = [_text(x) for x in prose.select("p, li, h3") if not x.find(["p", "li"])] if prose else []
    lines += [_text(x) for x in doc.select(".uitrusting p, .uitrusting li")]
    engine = specs.get("chassis en motor", "")
    for head in doc.select(".uitrusting h3"):
        if _text(head).lower() == "motor en chassis" and not engine:
            first = head.parent.select_one("li, p")
            engine = _text(first)
    size = re.match(r"\d[.,]\d+ ?m\b", _text(doc.select_one(".indeling-afm")))
    hp = re.search(r"\b(\d{2,3}) ?pk\b", engine, re.I)
    used = specs.get("aanbod", "")
    found = {
        "description": "\n".join(dict.fromkeys([f"Conditie: {used}"] * bool(used) + [x for x in lines if x])),
        "version": engine, "make": specs.get("merk", ""), "power_hp": int(hp[1]) if hp else None,
        "length_cm": base.length_cm(specs.get("lengte") or (size[0] if size else None)),
        "year": base.year_of(specs.get("eerste inschrijving")) or base.year_of(specs.get("bouwjaar")),
        "mileage": base.digits(specs.get("kilometerstand")), "body": specs.get("model", ""),
        "beds": base.digits(specs.get("slaapplaatsen")), "seats": base.digits(specs.get("zitplaatsen")),
        "roof": "hefdak" if "hefdak" in specs.get("slaaptype", "").lower() else "",
    }
    return {k: v for k, v in found.items() if v not in (None, "") and v != listing.get(k)}


def details(listing):
    """Reads one advert page."""
    return parse_details(base.fetch(listing["url"], NAME), listing)
