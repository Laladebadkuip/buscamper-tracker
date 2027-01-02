"""Reads used campervans from the "Kastenwagen Wohnmobile & Campervans" category of TruckScout24.

The site shows at most 8 pages of 25 adverts per search, so the search is split by build year, newest first.
Sorting and category numbers in the address are off limits in robots.txt and not used. Search pages already hold the
technical data and the description. A page with few matches is filled up with unrelated suggestions, and a filter the
site does not understand is silently ignored, so every advert is checked against the limits again.
"""
import datetime
import math
import re
import urllib.parse

from . import base
from .autoscout24 import engine_cc, van_make
from .base import LayoutError, SearchResult, make_listing

KEY = "truckscout24"
NAME = "TruckScout24"
BASE = "https://www.truckscout24.de"
COUNTRIES = ["NL", "BE", "DE"]
QUICK_PAGES = 8  # no newest-first order is allowed, so every scan reads everything (about 26 pages)
DEEP_PAGES = 8
PATH = "/wohnwagen-wohnmobile/gebraucht/kastenwagen"
LINK = BASE + PATH + "?manufactured-from=1577833200&price-to=100000&use-price-gross=1"
NOTES = ("Vooral Duitse handelaren, nauwelijks aanbod uit Nederland. Sorteren op nieuwste mag hier niet, "
         "daarom wordt per bouwjaar gezocht.")
CATEGORY = "Kastenwagen Wohnmobil / Campervan"
PAGE_SIZE, PAGE_LIMIT = 25, 8

_GEAR = {"mechanisch": "Schaltgetriebe", "automatisch": "Automatik"}
_EQUIPMENT = {"Toilette": "toilet", "Dusche": "shower", "Standheizung": "heating", "Solaranlage": "solar"}
_NOT_USEFUL = ("Inserat-ID", "Referenznummer", "Aktualisierung", "Verkäuferstandort")
_FLAGS = {"nl": "NL", "be": "BE", "de": "DE"}


def year_bands(year_from, today=None):
    """[(2026, None), (2025, 2025), (2024, 2024), (2023, 2023), (2020, 2022)] in 2027 from 2020."""
    now = (today or datetime.date.today()).year
    if not year_from:
        return [(None, None)]
    top = max(now - 1, year_from)
    bands = [(top, None)]
    for year in range(top - 1, max(top - 4, year_from - 1), -1):
        bands.append((year, year))
    oldest = bands[-1][0]
    if oldest > year_from:
        bands.append((year_from, oldest - 1))
    return bands


def _year_start(year):
    """The site filters on build year with the unix time of 1 January in Germany."""
    return int(datetime.datetime(year, 1, 1, tzinfo=datetime.timezone.utc).timestamp()) - 3600 if year else None


def build_url(limits, years=(None, None), prices=(None, None), page=1):
    query = [("manufactured-from", _year_start(years[0])), ("manufactured-to", _year_start(years[1])),
             ("price-from", prices[0]), ("price-to", prices[1]), ("use-price-gross", 1)]
    query = [(k, v) for k, v in query if v]
    query += [("countries[]", c) for c in limits.get("countries") or COUNTRIES if c in COUNTRIES]
    if page > 1:
        query.append(("page", page))
    return BASE + PATH + "?" + urllib.parse.urlencode(query)


def _squash(node):
    return " ".join(node.get_text(" ").split()) if node else ""


def _equipment(text):
    items = {x.strip() for x in (text or "").split(",")}
    return {key: 1 for label, key in _EQUIPMENT.items() if label in items}


def _facts(labels):
    """Raw listing fields from the site's own label/value pairs."""
    power = re.search(r"\((\d+)(?:,\d+)?\s*PS", labels.get("Leistung", ""))
    gear = labels.get("Getriebetyp", "")
    # some sellers type centimetres in the millimetre field
    length = base.digits(labels.get("Gesamtlänge"))
    return {
        "mileage": base.digits(labels.get("Kilometerstand")),
        "year": base.year_of(labels.get("Baujahr")) or base.year_of(labels.get("Erstzulassung")),
        "fuel": labels.get("Kraftstofftyp", ""), "gear": _GEAR.get(gear.lower(), gear),
        "power_hp": int(power[1]) if power else None, "length_cm": base.length_cm(length),
        "beds": base.digits(labels.get("Anzahl der Betten")), "seats": base.digits(labels.get("Anzahl der Sitzplätze")),
        "chassis": van_make(labels.get("Fahrgestellhersteller")), "engine_cc": engine_cc(labels.get("Hubraum")),
        **_equipment(labels.get("Ausstattung")),
    }


def parse_card(card):
    link, info = card.select_one("a[data-grid=title][href]"), card.select_one("[data-grid=more] .description-preview")
    if not link or not info:
        return None
    for extra in info.select("a, button"):
        extra.decompose()
    labels = {}
    for value in info.find_all("b"):
        label = str(value.previous_sibling or "").strip(" ,:\n\r\t")
        labels.setdefault(label, _squash(value))
    names = [_squash(s) for s in link.select("span.me-1, span.me-1 ~ span")]
    make, model = (names + ["", ""])[:2]
    place, flag = card.select_one("[data-grid=location] .country-name"), card.select_one("[data-grid=location] [class*=flag24-]")
    code = re.search(r"flag24-([a-z]{2})\b", " ".join(flag["class"])) if flag else None
    # a reduced price comes first, the old price follows
    price = card.select_one("[data-grid=price] .h4")
    image = card.select_one("[data-grid=image] img[src^=https]")
    facts = _facts(labels)
    extra = {key: facts.pop(key) for key in ("chassis", "engine_cc")}    # not known to make_listing
    return make_listing(
        KEY, card["data-listing-id"], urllib.parse.urljoin(BASE, link["href"]), " ".join(names) or _squash(link),
        base.digits(_squash(price)) or None, description=info.get_text().strip(), image=image["src"] if image else None,
        country=_FLAGS.get(code[1], code[1]) if code else "", city=_squash(place), make=make, model=model, body=CATEGORY,
        **facts) | extra


def parse_page(page):
    doc = base.soup(page)
    heading = re.search(r"\(([\d.]+)\)\s*$", _squash(doc.h1))
    if not heading:
        raise LayoutError(f"{NAME}: aantal advertenties niet gevonden")
    total = base.digits(heading[1])
    if not total:
        return [], 0, 0    # the page then shows unrelated suggestions
    cards = doc.select("section[data-listing-id]")
    items = [x for x in map(parse_card, cards) if x]
    if not items:
        raise LayoutError(f"{NAME}: advertenties niet leesbaar")
    pages = [int(m[1]) for a in doc.select("a.page-link[href]") if (m := re.search(r"[?&]page=(\d+)", a["href"]))]
    return items, total, min(max(pages, default=1), math.ceil(total / PAGE_SIZE))


def _fits(item, limits):
    year, price = limits.get("year_from"), limits.get("price_to")
    return (item["country"] in (limits.get("countries") or COUNTRIES)
            and not (year and item["year"] and item["year"] < year)
            and not (price and item["price"] and item["price"] > price))


def search(limits, max_pages):
    """Reads up to max_pages pages (at most 8) of each build year band."""
    if not any(c in COUNTRIES for c in limits.get("countries") or COUNTRIES):
        return SearchResult([], 0, True)
    found, total, complete, first = {}, 0, True, True
    todo = [(years, (None, limits.get("price_to"))) for years in year_bands(limits.get("year_from"))]
    while todo:
        years, prices = todo.pop(0)
        band_total, done = 0, False
        for page in range(1, min(max_pages, PAGE_LIMIT) + 1):
            if not first:
                base.pause()
            first = False
            items, band_total, last = parse_page(base.fetch(build_url(limits, years, prices, page), NAME))
            for item in items:
                if _fits(item, limits):
                    found.setdefault(item["id"], item)
            low, high = prices[0] or 0, prices[1] or 0
            if page == 1 and band_total > PAGE_SIZE * PAGE_LIMIT and max_pages >= PAGE_LIMIT and high - low > 2000:
                # more than the site will show: split on price
                middle = (low + high) // 2
                todo[:0] = [(years, (prices[0], middle)), (years, (middle + 1, high))]
                band_total, done = 0, True
                break
            if not items or page >= last:
                done = last < PAGE_LIMIT or band_total <= PAGE_SIZE * PAGE_LIMIT
                break
        total += band_total
        complete = complete and done
    return SearchResult(list(found.values()), total, complete)


def parse_details(page):
    doc = base.soup(page)
    labels, extras = {}, []
    for row in doc.select(".technical-details-row"):
        cells = row.find_all("div", recursive=False)
        if len(cells) == 2:
            labels.setdefault(_squash(cells[0]).rstrip(":"), _squash(cells[1]))
        elif label := _squash(row):
            extras.append(label)
    for name in doc.select("dt"):
        if value := name.find_next_sibling("dd"):
            labels.setdefault(_squash(name).rstrip(":"), _squash(value))
    text = doc.select_one(".beschreibung")
    if not labels and not text:
        raise LayoutError(f"{NAME}: advertentiegegevens niet gevonden")
    updated = re.search(r"\d{2}\.\d{2}\.\d{4}", labels.get("Aktualisierung", ""))
    labels.setdefault("Ausstattung", ", ".join(extras))
    summary = ", ".join(f"{k}: {v}" for k, v in labels.items() if v and k not in _NOT_USEFUL)
    return {**_facts(labels), "description": f"{summary}\n{text.get_text().strip() if text else ''}".strip(),
            "listed_at": base.parse_date(updated[0]) if updated else None}


def details(listing):
    url = listing.get("url") or ""
    if not url.startswith(BASE + "/tsp/"):
        return {}
    new = parse_details(base.fetch(url, NAME))
    # search pages cut long descriptions short
    return {k: v for k, v in new.items() if v not in (None, "") and (
        listing.get(k) in (None, "") or k == "description" and len(v) > len(listing[k]))}
