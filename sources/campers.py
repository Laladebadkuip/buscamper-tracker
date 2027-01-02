"""Campers.nl, a large Dutch marketplace for campers, mostly dealers.

The search page asks its own address /ajax-search.php for the adverts, 25 at a time, with the full text. robots.txt allows
it. The terms of its owner Arimpex (article 16) forbid automated reading without permission; the owner of this tracker
decided to read the site anyway and accepts that it may refuse. A refusal is never worked around.
"""
import html
import re
import urllib.parse

from . import base
from .base import LayoutError, SearchResult

KEY = "campers"
NAME = "Campers.nl"
BASE = "https://campers.nl"
LINK = BASE + "/kopen/uitvoering/buscamper"
COUNTRIES = ["NL"]
NOTES = ("Grote Nederlandse marktplaats, vooral dealers. De voorwaarden staan automatisch lezen niet toe zonder toestemming, "
         "dus de site kan bezoeken gaan weigeren.")
PAGE_SIZE = 25
PAUSE = 3


def _value(fields, *names):
    """The first filled field. A value is plain text or {"value": ..., "name": ...}."""
    for name in names:
        value = fields.get(name)
        value = value.get("value") if isinstance(value, dict) else value
        if value not in (None, "", [], {}):
            return html.unescape(html.unescape(str(value))).strip()
    return ""


def _yes(fields, *names):
    """1 when a field names the equipment, 0 when every filled one says no, None when nothing is stated."""
    values = [v for v in (_value(fields, n) for n in names) if v]
    return None if not values else int(any(not re.match(r"(?:nee|geen|niet|0)\b", v, re.I) for v in values))


def _text(value):
    value = re.sub(r"<(?:br|/p|/li|/div)[^>]*>", "\n", value, flags=re.I)
    lines = (" ".join(x.split()) for x in re.sub(r"<[^>]+>", " ", value).splitlines())
    return "\n".join(x for x in lines if x)


def _advert(ad):
    f, path = ad.get("opties") or {}, ad.get("path") or ad.get("addpath") or ""
    if not ad.get("advid") or not f:
        return None
    parts = urllib.parse.unquote(html.unescape(path)).split("/")
    slug = parts[-2] if len(parts) > 2 else ""
    make, model = _value(f, "ResBrand"), _value(f, "ResBrandType", "ResAdvTitel")
    title = f"{make} {model}" if model and not model.lower().startswith(make.lower()) else model
    title = title or (make if " " in make else "") or slug.replace("-", " ").strip().title() or make
    images = sorted(ad.get("images") or [], key=lambda x: base.digits(x.get("sortorder")) or 0)
    account = ad.get("account") or {}
    company, contact = account.get("company") or {}, account.get("contact") or {}
    city = (((contact.get("address") or {}).get("main")) or {}).get("city") or _value(f, "ResPlaats")
    seller = company.get("name") or ""
    engine = re.search(r"(\d+)\s*(?:pk|hp)", _value(f, "ResVermogen"), re.I)
    price = re.match(r"\d+", _value(f, "ResPrice"))
    pop = _yes(f, "ResHefdak")
    return base.make_listing(
        KEY, ad["advid"], f"{BASE}/campers-te-koop/buscamper/{urllib.parse.quote(slug or 'camper', safe='')}/{ad['advid']}",
        title, int(price[0]) or None if price else None, description=_text(_value(f, "ResDescriptionWebsite", "ResDescriptionMagazine")),
        make=make if len(make.split()) <= 2 else "", model=model, body=_value(f, "ResUitvoering"),
        year=base.year_of(_value(f, "ResYearBuild")), mileage=base.digits(_value(f, "ResKilometerstand")),
        length_cm=base.length_cm(_value(f, "ResLength")), fuel=_value(f, "Fuel"), gear=_value(f, "ResTransmisie"),
        power_hp=int(engine[1]) if engine else None, beds=base.digits(_value(f, "ResAantalslaapplaatsen")) or None,
        seats=base.digits(_value(f, "aantal_zitplaatsen")) or None, roof="hefdak" if pop else "",
        toilet=_yes(f, "ResCassettetoilet"), shower=_yes(f, "ResDoucheWasbak"),
        heating=_yes(f, "ResKachelCv", "standkachel", "Kachel"), solar=_yes(f, "ResZonnepaneel"),
        city=city.title() if city.isupper() else city, seller=seller, seller_type="dealer" if seller else "",
        country="NL" if re.match(r"\d{4}\s?[A-Za-z]{2}$", _value(f, "ResPostalcodeLocation")) else "",
        image=re.sub(r"\.jpg$", "_300.jpg", images[0].get("url") or "") or None if images else None)


def parse_page(data):
    """Returns (listings, total). Paid "blikvangers" are skipped: they ignore the filters, and matching ones are also in
    the ordinary results."""
    try:
        total, ads = int(data["hits"]["total"]), data["advs"]
        ads = list(ads.values()) if isinstance(ads, dict) else ads
        items = [x for x in (_advert(ad) for ad in ads if not ad.get("blikvanger")) if x]
    except (KeyError, TypeError, ValueError, AttributeError) as e:
        raise LayoutError(f"{NAME}: advertenties niet leesbaar") from e
    return items, total


def _question(limits, page):
    q = {"ajax": 1, "fromstart": page, "orderby": "advcreated-desc", "zCategories[]": "camperscaravans_nlCatKampeerautos",
         "zUitvoering": "Buscamper"}
    if limits.get("year_from"):
        q["bouwjaar_van"] = limits["year_from"]
    if limits.get("price_to"):
        q["prijs_tot"] = limits["price_to"]
    return q


def search(limits, max_pages):
    found, seen, total, complete = {}, set(), None, False
    for page in range(1, max_pages + 1):
        if page > 1:
            base.pause(PAUSE)
        items, total = parse_page(base.fetch_json(BASE + "/ajax-search.php", NAME, data=_question(limits, page)))
        if total and not items and page == 1:
            raise LayoutError(f"{NAME}: advertenties niet leesbaar")
        new = {item["id"] for item in items} - seen
        seen |= new
        for item in items:
            if (item["price"] or 0) <= (limits.get("price_to") or 10**9) and (item["year"] or 9999) >= (limits.get("year_from") or 0):
                found.setdefault(item["id"], item)
        complete = len(seen) >= total
        if complete or not new or page * PAGE_SIZE >= total:
            break
    return SearchResult(list(found.values()), total, complete)


def parse_details(page):
    """Only the country, from the dealer's postcode; everything else is already in the search result."""
    doc = base.soup(page)
    if not doc.select_one(".descText"):
        raise LayoutError(f"{NAME}: advertentie niet leesbaar")
    for node in doc.select(".seller-adres2"):
        place = " ".join(node.get_text(" ", strip=True).split())
        for country, pattern in (("NL", r"\d{4} ?[A-Z]{2}\b"), ("DE", r"(?:D-? ?)?\d{5}\b"), ("BE", r"(?:B-? ?)?\d{4}\b")):
            if re.match(pattern, place):
                return {"country": country}
    return {}


def details(listing):
    return parse_details(base.fetch(listing["url"], NAME))
