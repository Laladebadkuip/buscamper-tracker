"""Motorhome Depot, a Dutch network of brokers that sell campers for private owners.

robots.txt allows the search page with its ordinary filters, but not the advert pages (/camper/) and asks for 10 seconds
between visits. So only the search page is read and there is no details(). Further result pages need a script; instead a
result of more than one page is asked again in smaller price ranges. Terms: no copying for commercial use.
"""
import re
import urllib.parse

from . import base
from .base import LayoutError, SearchResult

KEY = "motorhomedepot"
NAME = "Motorhome Depot"
BASE = "https://www.motorhomedepot.nl"
LINK = BASE + "/camper-zoeken/?q=&version=Buscamper&sort_by=latest&action=my_action_results"
COUNTRIES = ["NL"]
NOTES = ("Nederlandse campermakelaar, vooral campers van particulieren. De advertentie zelf mag niet automatisch worden gelezen, "
         "dus lengte, versnellingsbak en uitrusting ontbreken.")
QUICK_PAGES = 1         # the 12 newest
DEEP_PAGES = 20
PAUSE = 10              # Crawl-delay in robots.txt
MIN_RANGE = 500


def _url(limits, low, high):
    q = {"q": "", "price_from": low, "price_to": high, "year_from": limits.get("year_from") or "", "year_to": "",
         "version": "Buscamper", "sort_by": "latest", "action": "my_action_results"}
    return f"{BASE}/camper-zoeken/?{urllib.parse.urlencode(q)}"


def _text(node):
    return " ".join(node.get_text(" ", strip=True).split()) if node else ""


def _card(node):
    """A listing, or None for a camper that is already sold."""
    link, make, model = node.select_one('a[href*="/camper/"]'), _text(node.select_one("h3.title")), _text(node.select_one(".subtitle"))
    id = re.search(r"-(\d+)/?$", link["href"]) if link else None
    if not id or not make:
        raise LayoutError(f"{NAME}: advertentie niet leesbaar")
    price = _text(node.select_one(".price"))
    if re.search(r"\bverkocht\b", price, re.I):
        return None
    amount = re.search(r"€\s*(\d[\d,.]*)", price)                  # "€ 64,999.00"
    specs = {}
    for li in node.select(".details li"):
        label = li.find("span")
        if label:
            specs[_text(label).rstrip(":").lower()] = _text(li)[len(_text(label)):].strip()
    img = node.select_one("img[src]")
    src = img["src"].strip() if img else ""
    return base.make_listing(
        KEY, id[1], urllib.parse.urljoin(BASE, link["href"]), f"{make} {model}", base.digits(amount[1]) if amount else None,
        make=make, model=model, body="Buscamper", year=base.year_of(specs.get("jaar")),
        mileage=base.digits(specs.get("kilometerstand")), beds=base.digits(specs.get("slaapplaatsen")) or None, country="NL",
        city=re.sub(r"^Motorhome Depot\s*(?:Facilit\w+ Center)?\s*", "", specs.get("regio", "")), seller=NAME, seller_type="dealer",
        image=src if src.startswith("https://") and "/storage/vehicles/" in src else None)       # no "coming soon" picture


def parse_page(page):
    """Returns (listings, number of cards, number of result pages)."""
    doc = base.soup(page)
    nodes, count = doc.select(".results-content .panel.product"), doc.select(".page-count .thick")
    if not nodes and not doc.select_one(".search-results-wrapper"):
        raise LayoutError(f"{NAME}: zoekresultaten niet gevonden")
    pages = base.digits(_text(count[1])) if len(count) > 1 else 1
    return [x for x in map(_card, nodes) if x], len(nodes), pages or 1


def search(limits, max_pages):
    if limits.get("countries") and "NL" not in limits["countries"]:
        return SearchResult([], 0, True)
    found, complete, visits = {}, True, 0
    todo = [(0, limits.get("price_to") or 250000)]
    while todo:
        if visits >= max_pages:
            complete = False
            break
        if visits:
            base.pause(PAUSE)
        low, high = todo.pop(0)
        items, _, pages = parse_page(base.fetch(_url(limits, low, high), NAME))
        visits += 1
        for item in items:
            if (item["price"] or 0) <= (limits.get("price_to") or 10**9) and (item["year"] or 9999) >= (limits.get("year_from") or 0):
                found.setdefault(item["id"], item)
        if pages > 1 and high - low > MIN_RANGE:
            middle = (low + high) // 2
            todo += [(low, middle), (middle, high)]
        elif pages > 1:
            complete = False                    # too many at one price to see them all
    return SearchResult(list(found.values()), None, complete)
