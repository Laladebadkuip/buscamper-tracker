"""CARAVANA.de, a German marketplace where only dealers advertise motorhomes and caravans.

The result page carries its vehicles as JSON (__NEXT_DATA__). Filters, order and page are ordinary GET parameters of the
search form. robots.txt allows both the result pages and the adverts and asks for 2 seconds between requests.
"""
import re
import urllib.parse

from . import base
from .autoscout24 import van_make
from .base import LayoutError, SearchResult

KEY = "caravana"
NAME = "CARAVANA.de"
BASE = "https://www.caravana.de"
LINK = BASE + "/wohnmobil/kastenwagen/gebraucht"
COUNTRIES = ["DE"]
NOTES = ("Duitse marktplaats met alleen dealers. De exacte lengte staat al in de lijst. Gereserveerde campers worden "
         "overgeslagen.")
PAGE_SIZE = 36          # the largest page the site gives
QUICK_PAGES = 2
DEEP_PAGES = 80
DELAY = 2               # crawl-delay in robots.txt
IMAGES = "https://api.caravana.de"
GEAR = {"AUTOMATIC": "automaat", "MANUAL": "handgeschakeld"}


def _url(limits, page):
    q = [("typeof", "Kastenwagen"), ("typeof", "Urban Camper"), ("condition", "USED")]
    if limits.get("year_from"):
        q.append(("registrationYearFrom", limits["year_from"]))
    if limits.get("price_to"):
        q.append(("priceTo", limits["price_to"]))
    q += [("sort", "createdAt"), ("order", "desc"), ("limit", PAGE_SIZE), ("page", page)]
    return f"{BASE}/wohnmobil?{urllib.parse.urlencode(q)}"


def _slug(text):
    """The site's own way to write a maker or series in an address: 'L!VE WAVE' -> 'l-ve-wave'."""
    text = (text or "").lower()
    for a, b in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss")):
        text = text.replace(a, b)
    return re.sub(r"[^a-z0-9]+", "-", text).strip("-")


def _count(value):
    """Numbers arrive as text or as int; 0 means that the dealer left the field open."""
    return base.digits(value) or None


def _common(v):
    """The fields that the result list and the advert page write the same way."""
    engine, model, sizes = v.get("engine") or {}, v.get("model") or {}, v.get("dimensions") or {}
    chassis = " ".join((engine.get("chassis") or "").split())
    motor = " ".join((engine.get("details") or "").split())     # advert page only: 'Citroën Jumper 2,2 Blue HDI - 120 PS'
    short = " ".join(re.sub(r"<[^>]+>", " ", (v.get("texts") or {}).get("shortDescription") or "").split())
    return {
        "make": (model.get("manufacturer") or {}).get("name") or "",
        "model": " ".join(filter(None, (model.get("series"), model.get("model")))),
        "version": _without_contact(short),
        "description": "\n".join(filter(None, (f"Basisfahrzeug: {chassis}" if chassis else "",
                                               f"Motor: {_without_contact(motor)}" if motor else ""))),
        "chassis": van_make(chassis) or van_make(motor),
        "body": v.get("typeof") or "", "length_cm": base.length_cm(sizes.get("length") or None),
        "mileage": base.digits(v.get("mileage")), "year": base.year_of((v.get("date") or {}).get("registration")),
        "gear": GEAR.get(engine.get("gear"), ""), "power_hp": _count(engine.get("ps")), "fuel": engine.get("fuel") or "",
        "beds": _count((v.get("beds") or {}).get("num")), "seats": _count(v.get("seats")),
    }


def _item(v, links):
    make, series = (v["model"].get("manufacturer") or {}), v["model"].get("series")
    path = f"/wohnmobil/{make.get('slug') or _slug(make.get('name'))}/{_slug(series)}/{v['slug']}"
    price = v.get("totalPrice") or (v.get("prices") or {}).get("offer")
    image = next(iter(v.get("images") or []), None)
    place = v.get("location") or {}
    fields = _common(v)
    extra = {"chassis": fields.pop("chassis")}      # not known to make_listing
    return base.make_listing(
        KEY, v["id"], links.get(v["slug"]) or BASE + path, f"{fields['make']} {fields['model']}", _count(price),
        image=IMAGES + urllib.parse.quote(image) if image else None, city=(place.get("city") or "").strip(),
        # Only German dealers advertise here. The list has no country field, but it does have a German postcode.
        country="DE" if re.fullmatch(r"\d{5}", str(place.get("zipcode") or "").strip()) else "",
        seller=(v.get("client") or {}).get("name"), seller_type="dealer", **fields) | extra


def parse_page(page):
    """Returns (listings, total)."""
    props = (base.next_data(page, NAME).get("props") or {}).get("pageProps") or {}
    vehicles, total = props.get("vehicles"), props.get("totalItems")
    if not isinstance(vehicles, list) or not isinstance(total, int):
        raise LayoutError(f"{NAME}: advertenties niet gevonden")
    links = {u.rsplit("/", 1)[1]: u for u in re.findall(re.escape(BASE) + r"/wohnmobil/[\w-]+/[\w-]+/[\w-]+", page)}
    try:
        return [_item(v, links) for v in vehicles], total
    except (KeyError, TypeError, AttributeError) as e:
        raise LayoutError(f"{NAME}: advertenties niet leesbaar") from e


def search(limits, max_pages):
    if limits.get("countries") and "DE" not in limits["countries"]:
        return SearchResult([], 0, True)
    found, total, complete = {}, None, False
    for page in range(1, max_pages + 1):
        if page > 1:
            base.pause(DELAY)
        items, total = parse_page(base.fetch(_url(limits, page), NAME))
        if not items and (page - 1) * PAGE_SIZE < total:
            raise LayoutError(f"{NAME}: lege pagina tussen de resultaten")
        for item in items:
            if (item["price"] or 0) <= (limits.get("price_to") or 10**9) and (item["year"] or 9999) >= (limits.get("year_from") or 0):
                found.setdefault(item["id"], item)
        if page * PAGE_SIZE >= total:
            complete = True
            break
    return SearchResult(list(found.values()), total, complete)


def _without_contact(text):
    """Phone numbers and e-mail addresses do not belong in a public data file."""
    text = re.sub(r"\S+@\S+\.\w+", "", text)
    text = re.sub(r"(?:\+|\b00)\d{2}[\d \t()/.-]{6,}\d", "", text)
    return re.sub(r"(?<![\d.,])\(?0\d{2,4}\)?[ \t/-]{0,3}\d(?:[ \t/-]?\d){4,}\b", "", text)


def parse_details(page, listing):
    v = ((base.next_data(page, NAME).get("props") or {}).get("pageProps") or {}).get("vehicle")
    if not isinstance(v, dict) or not v.get("id"):
        raise LayoutError(f"{NAME}: advertentie niet leesbaar")
    if f"{KEY}:{v['id']}" != listing.get("id", f"{KEY}:{v['id']}"):
        raise LayoutError(f"{NAME}: andere advertentie gekregen")
    found = _common(v)
    features = list(dict.fromkeys((v.get("featuresAndExtrasCodes") or []) + (v.get("features") or [])))
    text = base.soup((v.get("texts") or {}).get("description") or "").get_text("\n")
    lines = [found["description"], "Ausstattung: " + ", ".join(features) if features else "", *text.splitlines()]
    found["description"] = _without_contact("\n".join(filter(None, (" ".join(x.split()) for x in lines))))
    have = set(features)
    bed_types = set(v.get("bedTypes") or [])
    found.update(
        country=(v.get("location") or {}).get("country") or "", listed_at=base.parse_date(v.get("onlineSince")),
        # A feature that is missing from the list may just not have been ticked, so absence stays unknown.
        toilet=1 if "WC" in have else None, shower=1 if have & {"Separate Dusche"} else None,
        solar=1 if "Solaranlage" in have else None,
        heating=1 if have & {"Gasheizung", "Dieselheizung", "Elektroheizung", "Standheizung", "Warmwasserheizung"} else None,
        roof="hefdak" if bed_types & {"ROOF_BED"} else "")
    return {k: x for k, x in found.items() if x not in (None, "") and x != listing.get(k)}


def details(listing):
    """Reads one advert page."""
    return parse_details(base.fetch(listing["url"], NAME), listing)
