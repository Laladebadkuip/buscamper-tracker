"""Campers from Gaspedaal.nl, a Dutch aggregator of dealer sites and portals.

robots.txt forbids query strings (so ?page=2 and the price and year filters) and the /api/proxy/redirect links to the
original adverts. A path shows at most 100 ads, so the search starts at /camper and then reads the allowed brand,
model, gearbox and fuel paths that hold the most ads not seen yet. Year and price are applied here.
"""
import re

from .base import BlockedError, FetchError, LayoutError, SearchResult, digits, fetch, make_listing, parse_date, pause, year_of
from .viabovag import flight, json_after

KEY = "gaspedaal"
NAME = "Gaspedaal"
BASE = "https://www.gaspedaal.nl"
LINK = BASE + "/camper"
COUNTRIES = ["NL"]
QUICK_PAGES = 3
DEEP_PAGES = 20  # pages are 1-2 MB and can never cover the whole site
NOTES = "Verzamelsite. Per pagina zijn 100 advertenties leesbaar; links gaan naar Gaspedaal, omdat de site de originele link niet vrijgeeft."
PAGE_SIZE = 100
# Read first when there are more paths than pages. Bus brands before brands that mostly build larger campers.
FIRST = ("fiat", "hymer")
SECOND = ("possl", "weinsberg", "knaus", "adria", "citroen", "peugeot", "burstner", "westfalia")
# "/fiat/camper" is a model called Camper, so Fiat is entered through its main model; that page lists the other models.
ENTRY_MODEL = {"fiat": ("ducato", "Ducato")}
MAX_FAILURES = 3

_FUEL = {"elektriciteit": "Elektrisch", "lpg": "LPG"}
_GEAR = {"automatisch": "Automaat", "handmatig": "Handgeschakeld"}


def _dict(value):
    return value if isinstance(value, dict) else {}


def _text(value):
    return value.strip() if isinstance(value, str) and not value.startswith("$") else ""


def _options(text, name):
    """A filter on the page as [(slug, name, count)], without headers and empty choices."""
    out = {}
    for o in json_after(text, f'"{name}":', list) or []:
        if not isinstance(o, dict) or not o.get("slug"):
            continue
        m = re.search(r"\(([\d.]+)\)\s*$", str(o.get("label") or ""))
        count = o["count"] if isinstance(o.get("count"), int) else digits(m[1]) if m else 0
        if count:
            out[str(o["slug"])] = (str(o["slug"]), str(o.get("name") or ""), count)
    return list(out.values())


def _slugs(text):
    """{brand name: (brand slug, {model name: model slug})} from the site's own brand list."""
    return {str(b.get("name")).lower(): (b["slug"], {str(m.get("name")).lower(): m["slug"] for m in b.get("models") or []
                                                     if isinstance(m, dict) and m.get("slug")})
            for b in json_after(text, '"merkModel":', list) or [] if isinstance(b, dict) and b.get("slug")}


def _model_path(brand, model):
    return f"/{brand}/camper" if model == "camper" else f"/{brand}/{model}/camper"


def _image(photos):
    """The cdn address wraps the dealer's own picture; the cdn copy is the one meant for showing."""
    for key in ("fotoGroot", "fotoKlein"):
        url = _text(_dict(photos).get(key))
        if url.startswith("https://"):
            return url
    return None


def parse_ad(ad, slugs):
    car = _dict(ad.get("autogegevens"))
    general, history = _dict(car.get("algemeen")), _dict(car.get("geschiedenis"))
    dealer = _dict(_dict(ad.get("aanbieder")).get("aanbiedergegevens"))
    ad_id = digits(ad.get("advertentieId"))
    if not ad_id:
        return None
    make, model = _text(general.get("merknaam")), _text(general.get("modelnaam"))
    fuel, gear = _text(general.get("brandstofsoort")).lower(), _text(general.get("transmissietype")).lower()
    kw = digits(_dict(car.get("motor")).get("vermogenKw"))
    # The result is public, and without a dealer site the name could be that of a private person.
    dealer_site = any(_dict(p).get("portaalType") == "dealer" for p in ad.get("portalen") or [])
    brand, models = slugs.get(make.lower(), ("", {}))
    # Same form as the address in the site's own structured data (page#ad), on a path that stays the same every run.
    path = _model_path(brand, models[model.lower()]) if model.lower() in models else f"/{brand}" if brand else "/camper"
    cc = digits(_dict(car.get("motor")).get("motorinhoud"))
    listing = make_listing(
        KEY, ad_id, f"{BASE}{path}#{ad_id}", f"{make} {model}", digits(_dict(ad.get("prijs")).get("totaalInclusiefBtw")) or None,
        version=_text(general.get("uitvoering")), mileage=digits(history.get("kilometerstand")),
        year=year_of(history.get("bouwjaar")), fuel=_FUEL.get(fuel, fuel.capitalize()),
        gear=_GEAR.get(gear, gear.capitalize()), power_hp=round(kw * 1.35962) if kw else None,
        image=_image(ad.get("gpFotos")), country="NL", city=_text(dealer.get("plaatsnaam")),
        seller=_text(dealer.get("naamsvermelding")) if dealer_site else "",
        seller_type="dealer" if dealer_site else "", listed_at=parse_date(_text(ad.get("datumGeplaatst"))),
        make=make, model=model, body=_text(general.get("carrosserievorm")).capitalize())
    if cc and 900 <= cc <= 7000:
        listing["engine_cc"] = cc       # tells vans apart: 2287 is a Fiat engine, 2179 one of Citroën and Peugeot
    return listing


def parse_page(page, slugs=None):
    """-> (listings, total for this path, flight text)"""
    text = flight(page)
    ads = json_after(text, '"occasions":', list)
    total = re.search(r'"totalResults":(\d+)', text)
    if total and int(total[1]) == 0:
        return [], 0, text
    if ads is None or not total:
        raise LayoutError(f"{NAME}: advertenties niet gevonden op de pagina")
    slugs = _slugs(text) if slugs is None else slugs
    listings = [x for x in (parse_ad(a, slugs) for a in ads if isinstance(a, dict)) if x]
    if not listings:
        raise LayoutError(f"{NAME}: advertenties zijn niet leesbaar")
    return listings, int(total[1]), text


def _key(make="", model="", gear="", fuel=""):
    return {k: v.lower() for k, v in (("make", make), ("model", model), ("gear", gear), ("fuel", fuel)) if v}


def _brand_paths(text, slugs):
    for slug, name, count in _options(text, "merken"):
        models = slugs.get(name.lower(), ("", {}))[1]
        if slug in ENTRY_MODEL:
            path = _model_path(slug, ENTRY_MODEL[slug][0])
        elif "camper" in models.values():
            path = f"/{slug}"  # camper makers only: every ad of the brand is a camper
        else:
            path = f"/{slug}/camper"
        yield {"path": path, "slug": slug, "level": "brand", "count": count, "match": _key(name)}


def _narrower(node, text):
    """The next split for a path that holds more ads than one page shows."""
    match, slug = node["match"], node["slug"]
    if node["level"] == "brand":
        return [{"path": _model_path(slug, m), "slug": slug, "level": "model", "count": n, "match": {**match, "model": name.lower()}}
                for m, name, n in _options(text, "modellen")]
    field, key, level = {"model": ("transmissietype", "gear", "gear"),
                         "gear": ("brandstofsoort", "fuel", "fuel")}.get(node["level"], ("", "", ""))
    if not field:
        return []
    names = {"gear": _GEAR, "fuel": _FUEL}[key]
    return [{"path": f"{node['path']}/{s}", "slug": slug, "level": level, "count": n,
             "match": {**match, key: names.get(s, s).lower()}} for s, _, n in _options(text, field)]


def search(limits, max_pages):
    if "NL" not in (limits.get("countries") or COUNTRIES):
        return SearchResult([], 0, True)
    if max_pages < 1:
        return SearchResult()
    listings, total, text = parse_page(fetch(LINK, NAME))
    slugs = _slugs(text)
    found = {x["id"]: x for x in listings}
    todo = list(_brand_paths(text, slugs)) if total > len(listings) else []
    done, failures = {"/camper"}, 0

    def missing(node):
        seen = sum(all(x[k].lower() == v for k, v in node["match"].items()) for x in found.values())
        return max(0, node["count"] - seen)

    def gain(node):
        n = min(missing(node), PAGE_SIZE)
        if node["level"] != "brand":
            return n
        return n + 1000 if node["slug"] in FIRST else n * 3 if node["slug"] in SECOND else n

    for _ in range(max_pages - 1):
        todo = [n for n in todo if n["path"] not in done and missing(n)]
        if not todo:
            break
        node = max(todo, key=gain)
        done.add(node["path"])
        pause()
        try:
            listings, size, text = parse_page(fetch(BASE + node["path"], NAME), slugs)
        except (BlockedError, LayoutError):
            raise
        except FetchError:  # one missing path does not spoil the rest, but the result is then incomplete
            failures += 1
            if failures >= MAX_FAILURES:
                raise
            continue
        for item in listings:
            found.setdefault(item["id"], item)
        if size > len(listings) or (node["level"] == "brand" and node["slug"] in ENTRY_MODEL):
            todo += _narrower(node, text)

    campers = sum(x["body"] == "Camper" for x in found.values())
    year, top = limits.get("year_from"), limits.get("price_to")
    kept = [x for x in found.values() if (not year or x["year"] is None or x["year"] >= year)
            and (not top or x["price"] is None or x["price"] <= top)]
    complete = campers >= total
    # The site only counts campers of every year and price, which says nothing about these limits.
    return SearchResult(kept, len(kept) if complete else None, complete)
