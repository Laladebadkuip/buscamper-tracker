"""Hainaut Caravaning, a Walloon camper dealer (showrooms in Gosselies and Awans). The site is in French.

robots.txt allows everything. The list of used vans shows only model, price and town; year, mileage and the exact
length are on the advert page, so details() is needed. The site remembers its filter in a visitor session and its
"next page" link has no filter of its own, so only the first page (18 vehicles) is read.
"""
import re

from . import base
from .base import LayoutError, SearchResult

KEY = "hainaut"
NAME = "Hainaut Caravaning"
BASE = "https://www.hainaut-caravaning.be"
LINK = BASE + "/trouver-mon-motorhome/van/occasion"
COUNTRIES = ["BE"]
NOTES = ("Waalse dealer in Gosselies en Awans, met eigen tweedehands buscampers (Franstalig). Bouwjaar, kilometerstand en "
         "lengte staan in de advertentie zelf. De brandstof wordt niet vermeld.")
QUICK_PAGES = DEEP_PAGES = 1
BRANDS = {"mc-louis": "McLouis", "font-vendome": "Font Vendôme", "burstner": "Bürstner", "mercedes-benz": "Mercedes-Benz"}


def _text(node):
    return " ".join(node.get_text(" ", strip=True).split()) if node else ""


def _brand(node, image, slug):
    """The make is only shown as a logo; the photo's file name holds it too: <id>-hainaut-caravaning-<make>-<model>-<n>.jpg"""
    logo = node.select_one(".marque img[src]")
    m = re.search(r"/([a-z-]+)_\d+_\d+\.\w+$", logo["src"]) if logo else None
    m = m or re.search(rf"-hainaut-caravaning-([a-z][a-z-]*?)-{re.escape(slug)}-\d+\.\w+$", image or "")
    return BRANDS.get(m[1]) or m[1].replace("-", " ").title() if m else ""


def _card(node):
    link = node.select_one('a[href*="/detail-motorhome/"]')
    m = re.search(r"/detail-motorhome/([^/]+)/(\d+)", link["href"]) if link else None
    model = _text(node.select_one(".model"))
    if not m or not model:
        raise LayoutError(f"{NAME}: advertentie niet leesbaar")
    cover = node.select_one("a.img-cover")
    photo = re.search(r"url\(['\"]?([^'\")]+)", cover.get("style", "")) if cover else None
    image = photo[1] if photo else None
    make = _brand(node, image, m[1])
    return base.make_listing(
        KEY, m[2], link["href"].strip(), f"{make} {model}", base.digits(_text(node.select_one(".prix-vente"))),
        version=_text(node.select_one(".title")), make=make, model=model, body="Campervan", image=image,
        seats=base.digits(_text(node.select_one(".places"))), beds=base.digits(_text(node.select_one(".couch"))),
        country="BE", city=_text(node.select_one(".a-partir b")), seller=NAME, seller_type="dealer")


def parse_page(page):
    """Returns (listings, total). The suggestions below the results are new vehicles without a cover photo link."""
    doc = base.soup(page)
    m = re.search(r"(\d+)\s*véhicules?\s*trouvés?", _text(doc.select_one("#results-container")))
    if not m:
        raise LayoutError(f"{NAME}: aantal voertuigen niet gevonden")
    total = int(m[1])
    nodes = [n for n in doc.select("#results-container .result-container") if n.select_one("a.img-cover")]
    if total and not nodes:
        raise LayoutError(f"{NAME}: advertenties niet leesbaar")
    return [_card(n) for n in nodes[:total]], total


def search(limits, max_pages):
    if limits.get("countries") and "BE" not in limits["countries"]:
        return SearchResult([], 0, True)
    items, total = parse_page(base.fetch(LINK, NAME))
    kept = [x for x in items if (x["price"] or 0) <= (limits.get("price_to") or 10**9)]
    return SearchResult(kept, total, len(items) >= total)


def parse_details(page, listing):
    doc = base.soup(page)
    box = doc.select_one("#detail-veh-container")
    info = _text(box.select_one(".infos")) if box else ""
    if "Type :" not in info and "Longueur :" not in info:
        raise LayoutError(f"{NAME}: advertentie niet leesbaar")

    def spec(pattern):
        m = re.search(pattern, info, re.I)
        return m[1] if m else None

    bullets = [_text(x) for x in box.select(".sw-bullet-circle")]
    points = [_text(x) for x in box.select("ul.color li")]
    prose = ""
    for node in box.select(".order-4"):
        prose = re.sub(r"^Description\s*", "", _text(node))
    lines = [f"Implantation : {x}" if (x := spec(r"Implantation : (.+?)(?= \d \d\b| Prix\b|$)")) else "", *points, prose,
             ", ".join(bullets)]
    everything = [*bullets, *points, *re.split(r"(?<=[.!?;])\s", prose)]

    def has(pattern, unless=r"$^"):
        return 1 if any(re.search(pattern, x, re.I) and not re.search(unless, x, re.I) for x in everything) else None

    gear = [x for x in bullets if re.match(r"bo[iî]te\b", x, re.I)]
    gear = " ".join(gear) or prose
    auto, manual = (re.search(rf"bo[iî]te (?:de vitesses )?{w}", gear, re.I) for w in ("auto", "manuelle"))
    found = {
        "description": "\n".join(filter(None, lines)),
        "length_cm": base.length_cm(spec(r"Longueur : (\d[\d.,]*\s*c?m)")), "power_hp": base.digits(spec(r"(\d+)\s*CH\b")),
        "mileage": base.digits(spec(r"Occasion\s*-\s*([\d.\s]+?)\s*km")), "year": base.year_of(spec(r"\b\d{2}/(\d{4})\b")),
        "gear": "Automaat" if auto and not manual else "Handgeschakeld" if manual and not auto else "",
        "roof": "hefdak" if has(r"\btoit (?:relevable|levant)") else "",
        "toilet": has(r"\bWC\b|\btoilettes?\b"), "shower": has(r"\bdouche\b", r"douche(?:tte)? ext[ée]rieure"),
        "heating": has(r"\bchauffage\b|\btruma combi"), "solar": has(r"\bpanneaux? solaires?"),
    }
    return {k: v for k, v in found.items() if v not in (None, "") and v != listing.get(k)}


def details(listing):
    """Reads one advert page."""
    return parse_details(base.fetch(listing["url"], NAME), listing)
