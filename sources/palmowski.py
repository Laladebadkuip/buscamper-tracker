"""Reisemobil-Zentrum Palmowski (Bielefeld and Magdeburg), one of the largest German dealers of new campers.

The site has no robots.txt and no terms against reading. The stock page filters on the category 'VanMotorhome' with an
ordinary GET parameter and shows twenty vehicles per page; the base vehicle and equipment are on the advert page.
"""
import re
import urllib.parse

from . import base
from .base import LayoutError, SearchResult
from .caravana import _without_contact

KEY = "palmowski"
NAME = "Palmowski"
BASE = "https://www.palmo.de"
LINK = BASE + "/fahrzeugmarkt/?class=Motorhome&category=VanMotorhome&orderby=price&order=asc"
COUNTRIES = ["DE"]
NOTES = ("Grote Duitse dealer in Bielefeld en Magdeburg, vooral nieuwe buscampers van XGO, Bürstner, Carado en Roller Team tegen "
         "lage prijzen. Het bouwjaar van nieuwe campers staat er vaak niet bij.")
QUICK_PAGES = DEEP_PAGES = 15           # about four pages, cheapest first, so always read all
DELAY = 3
CITIES = {"bielefeld": "Bielefeld", "magdeburg": "Magdeburg"}
GEAR = {"schaltgetriebe": "Handgeschakeld", "automatik": "Automaat", "halbautomatik": "Automaat"}


def _text(node):
    return " ".join(node.get_text(" ", strip=True).split()) if node else ""


def _id(url):
    """The address ends in a title that changes with every sales action, followed by a fixed number."""
    slug = urllib.parse.urlsplit(url).path.strip("/").split("/")[-1]
    m = re.search(r"(?:^|-)(\d{11,}|rm-\d+-\d+)$", slug)
    return m[1] if m else slug


def _card(title):
    """`title` is the title block; the card is the nearest parent that also holds the price."""
    node = title
    while node and not node.select_one(".dxim_vehicle_price"):
        node = node.parent
    link = title.select_one("a[href]")
    if not node or not link:
        raise LayoutError(f"{NAME}: advertentie niet leesbaar")
    facts = {c: _text(f) for f in node.select(".fact") for c in f.get("class", []) if c != "fact"}
    make = _text(title.select_one(".make"))
    model = " ".join(filter(None, (_text(title.select_one(".model")), _text(title.select_one(".model_description")))))
    row = node.parent if node.select_one("img") is None else node
    img = row.select_one("img[src^=https]") if row else None
    used = "gebraucht" in _text(node.select_one(".condition")).lower()
    words = [_text(x) for x in node.select(".wpcs_highlight")]
    # New vehicles have no registration date; some name their model year instead.
    stated = re.search(r"Modell(?:jahr)?\s*(20\d\d)", " ".join([model, *words]), re.I)
    return base.make_listing(
        KEY, _id(link["href"]), urllib.parse.urljoin(BASE, link["href"]), f"{make} {model}".strip(" -"),
        base.digits(_text(node.select_one(".price_brutto"))), make=make, body=facts.get("category", ""),
        description="\n".join(["" if used else "Neuwagen"] + words).strip(),
        year=base.year_of(facts.get("first_registration")) or (base.year_of(stated[1]) if stated else None), mileage=base.digits(facts.get("mileage")),
        gear=GEAR.get(facts.get("gearbox", "").lower(), ""), power_hp=base.digits(facts.get("power_ps")) or None,
        length_cm=base.length_cm(facts.get("dimension_length")), beds=base.digits(facts.get("number_of_bunks")) or None,
        country="DE", city=CITIES.get(facts.get("location", "").lower(), ""), seller=NAME, seller_type="dealer",
        image=img["src"] if img else None)


def parse_page(page):
    """Returns (listings, highest page number the page links to)."""
    doc = base.soup(page)
    titles = doc.select(".dxim_archive_title")
    if not titles:
        raise LayoutError(f"{NAME}: voorraad niet gevonden")
    last = max((int(x["data-wpcsp"]) for x in doc.select(".wpcs-pagination [data-wpcsp]") if x["data-wpcsp"].isdigit()), default=1)
    return [_card(t) for t in titles], last


def search(limits, max_pages):
    if limits.get("countries") and "DE" not in limits["countries"]:
        return SearchResult([], 0, True)
    found, seen, complete = {}, set(), False
    for page in range(1, max_pages + 1):
        if page > 1:
            base.pause(DELAY)
        items, last = parse_page(base.fetch(LINK + (f"&wpcsp={page}" if page > 1 else ""), NAME))
        seen |= {x["id"] for x in items}
        for item in items:
            if (item["price"] or 0) <= (limits.get("price_to") or 10**9) and (item["year"] or 9999) >= (limits.get("year_from") or 0):
                found.setdefault(item["id"], item)
        if page >= last:
            complete = True
            break
    return SearchResult(list(found.values()), len(seen) if complete else None, complete)


def parse_details(page, listing):
    doc = base.soup(page)
    content = doc.select_one(".dxim_vehicle_post_content")
    features = [_text(x) for x in doc.select(".dxim_vehicle_feature_list li")]
    if not content and not features:
        raise LayoutError(f"{NAME}: advertentie niet leesbaar")
    specs = {}
    for label in doc.select(".wpb_wrapper > strong"):
        value = label.next_sibling
        if isinstance(value, str) and _text(label).endswith(":"):
            specs.setdefault(_text(label).rstrip(": ").lower(), " ".join(value.split()))
    text = "\n".join(filter(None, (" ".join(x.split()) for x in content.get_text("\n").split("\n")))) if content else ""
    # After the vehicle itself follow the terms of sale, the salesman and a page about the dealer.
    text = re.split(r"Die MwSt\.? ist|DER VERKAUF|ÄNDERUNGEN|ANSPRECHPARTNER|UNSEREN KOMPLETTEN|Unser SERVICE|Standort:", text)[0]

    # New vans: 'Motor / Chassis:' and the van on the next line; used ones: 'Fiat Ducato 2.287ccm / 110kW'.
    van = re.search(r"Chassis:\s*([^\n]{4,60})", text) or re.search(r"(?m)^([^\n/]{4,40}?) \d[.,]\d{3} ?ccm", text)
    chassis = van[1].strip() if van else ""

    def has(pattern):
        return 1 if any(re.search(pattern, x, re.I) for x in features) else None

    hp = re.search(r"(\d+) PS", specs.get("leistung", ""))
    stated = None if listing.get("year") else re.search(r"Modell(?:jahr)?\s*(20\d\d)", text, re.I)
    lines = [listing.get("description") or "", f"Basisfahrzeug: {chassis}" if chassis else "", text.strip(), "Ausstattung: " + ", ".join(features) if features else ""]
    found = {
        "version": f"op {chassis}" if chassis else "", "description": _without_contact("\n".join(filter(None, lines))).strip(), "fuel": specs.get("kraftstoff", ""),
        "power_hp": int(hp[1]) if hp else None, "year": base.year_of(specs.get("erstzulassung")) or (base.year_of(stated[1]) if stated else None),
        "length_cm": base.length_cm(specs.get("fahrzeuglänge")), "roof": "hefdak" if has(r"aufstelldach|schlafdach") else "",
        "toilet": has(r"^WC$|toilette"), "shower": has(r"^(?!.*au[sß]+en).*dusche"), "heating": has(r"standheizung"),
        "solar": has(r"^solar(?!.*vorbereit)"),
    }
    return {k: v for k, v in found.items() if v not in (None, "") and v != listing.get(k)}


def details(listing):
    """Reads one advert page."""
    return parse_details(base.fetch(listing["url"], NAME), listing)
