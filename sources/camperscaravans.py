"""CampersCaravans.nl, a Dutch marketplace for campers and caravans (dealers and private sellers).

The search form's own filters (type Buscamper, build year, price, newest first) work as ordinary GET parameters.
robots.txt allows the result pages and the adverts.
"""
import re
import urllib.parse

from . import base
from .base import LayoutError, SearchResult

KEY = "camperscaravans"
NAME = "CampersCaravans.nl"
BASE = "https://www.camperscaravans.nl"
LINK = BASE + "/rubriek/campers?zUitvoering=Buscamper"
COUNTRIES = ["NL"]
NOTES = ("Nederlandse marktplaats voor campers, met een eigen filter voor buscampers. Lengte staat al in de lijst. "
         "Enkele verkopers zitten net over de grens.")
PAGE_SIZE = 25


def _url(limits, page):
    q = {"zUitvoering": "Buscamper", "orderby": "advcreated-desc"}
    if limits.get("year_from"):
        q["bouwjaar_van"] = limits["year_from"]
    if limits.get("price_to"):
        q["prijs_tot"] = limits["price_to"]
    q["page"] = page
    return f"{BASE}/rubriek/campers?{urllib.parse.urlencode(q)}"


def _text(node):
    return " ".join(node.get_text(" ", strip=True).split()) if node else ""


def _link(href):
    return BASE + urllib.parse.quote(urllib.parse.unquote(urllib.parse.urlsplit(href).path), safe="/,()+!'")


def _card(node):
    link = node.select_one("a.adc-title[href]")
    m = re.search(r"/([0-9a-f]{8}-[0-9a-f-]{27})(?:\?|$)", link["href"]) if link else None
    if not m:
        return None
    year = mileage = length = None
    for spec in map(_text, node.select(".adc-specs .spec-item")):
        if re.fullmatch(r"(?:19|20)\d{2}", spec):
            year = int(spec)
        elif re.fullmatch(r"[\d.]+ km", spec):
            mileage = base.digits(spec)
        elif re.fullmatch(r"[\d.,]+ m", spec):
            length = base.length_cm(spec)
    img = node.select_one(".adc-photo img")
    src = (img.get("data-src") or img.get("src") or "") if img else ""
    dealer = _text(node.select_one(".adc-dealer-name"))
    private = "Particuliere aanbieder" in _text(node.select_one(".adc-meta"))
    return base.make_listing(
        KEY, m[1], _link(link["href"]), _text(link), base.digits(_text(node.select_one(".adc-price"))) or None,
        year=year, mileage=mileage, length_cm=length, city=_text(node.select_one(".adc-loc")), seller="" if private else dealer,
        seller_type="private" if private else "dealer" if dealer else "", body="Buscamper",
        image=urllib.parse.urljoin(BASE, src) if src and not src.startswith("data:") else None)


def parse_page(page):
    """Returns (listings, total). Paid "blikvangers" are skipped: they ignore every filter, and the ones that do
    match are also in the ordinary results."""
    doc = base.soup(page)
    nodes = [n for n in doc.select(".search-result") if n.get("data-blikvanger", "0") == "0"]
    m = re.search(r"(\d[\d.]*)\s*advertentie\s*s?\s*gevonden", _text(doc))
    if not m:
        raise LayoutError(f"{NAME}: aantal advertenties niet gevonden")
    total = base.digits(m[1])
    items = [x for x in map(_card, nodes) if x]
    if total and not items:
        raise LayoutError(f"{NAME}: advertenties niet leesbaar")
    return items, total


def search(limits, max_pages):
    # The list names a town but no country, so country stays empty until details() finds a Dutch postcode.
    if limits.get("countries") and "NL" not in limits["countries"]:
        return SearchResult([], 0, True)
    found, seen, total, complete = {}, set(), None, False
    for page in range(1, max_pages + 1):
        if page > 1:
            base.pause()
        items, total = parse_page(base.fetch(_url(limits, page), NAME))
        new = {item["id"] for item in items} - seen
        seen |= new
        for item in items:
            if (item["price"] or 0) <= (limits.get("price_to") or 10**9) and (item["year"] or 9999) >= (limits.get("year_from") or 0):
                found.setdefault(item["id"], item)
        complete = len(seen) >= total
        if complete or not new or page * PAGE_SIZE >= total:
            break
    return SearchResult(list(found.values()), total, complete)


def parse_details(page, listing):
    doc = base.soup(page)
    box = doc.select_one("#omschrijving .descText")
    if not box:
        raise LayoutError(f"{NAME}: advertentie niet leesbaar")
    fields = {}
    for row in doc.select("#omschrijving table tr"):
        cells = row.find_all("td")
        if len(cells) == 2:
            # a tick is an icon without text; green means yes
            value = _text(cells[1]) or ("ja" if cells[1].find("path", fill="#21a157") else "")
            fields[_text(cells[0]).rstrip(": ").lower()] = value
    text = "\n".join(filter(None, (" ".join(x.split()) for x in box.get_text("\n").splitlines())))
    text = re.sub(r"\n[^\n]* te koop op CampersCaravans\.nl\..*", "", text, flags=re.S)     # the site's own closing lines

    def equipment(label):
        """Only the site's own fields; facts.py reads the free text."""
        value = next((v for k, v in fields.items() if re.fullmatch(label, k) and v), "")
        return None if not value else 0 if re.match(r"(?:nee|geen|niet)\b", value, re.I) else 1

    pop, high = equipment(r"(?:slaap)?hefdak"), equipment(r"hoogdak")
    make, body = fields.get("merk", ""), fields.get("soort camper", "")
    found = {
        "description": text, "make": make if len(make.split()) <= 2 else "", "model": fields.get("type", ""),
        "body": "" if body == "Camper" else body, "fuel": fields.get("brandstof", ""),
        "gear": fields.get("transmissie", ""),
        "power_hp": base.digits(fields.get("vermogen in pk")), "length_cm": base.length_cm(fields.get("lengte (m)")),
        "mileage": base.digits(fields.get("kilometerstand")), "year": base.year_of(fields.get("bouwjaar")),
        "beds": base.digits(fields.get("aantal slaapplaatsen")),
        "seats": base.digits(next((v for k, v in fields.items() if re.search(r"zitplaats|gordel", k)), None)),
        "roof": "hoogdak_hefdak" if pop and high else "hefdak" if pop else "hoogdak" if high else "",
        "toilet": equipment(r"toilet"),
        "shower": equipment(r"douche"),
        "heating": equipment(r"(?:stand)?verwarming"),
        "solar": equipment(r"zonnepane(?:el|len)"),
    }
    if re.match(r"\d{4}\s?[A-Za-z]{2}$", fields.get("postcode standplaats", "")):
        found["country"] = "NL"
    return {k: v for k, v in found.items() if v not in (None, "") and v != listing.get(k)}


def details(listing):
    """Reads one advert page."""
    return parse_details(base.fetch(listing["url"], NAME), listing)
