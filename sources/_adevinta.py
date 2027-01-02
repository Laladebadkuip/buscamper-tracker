"""Shared reader for the two Adevinta Benelux marketplaces: Marktplaats.nl and 2dehands.be.

robots.txt on both sites disallows the JSON endpoint /lrp/api/search, so it is not used. The ordinary result
pages are allowed and hold the same data in their __NEXT_DATA__ block:

    https://<host>/l/caravans-en-kamperen/<campers|mobilhomes>/f/buscamper-of-camperbus/11538/p/<page>/

  l1 category 289 = Caravans en Kamperen, l2 category 2925 = Campers / Mobilhomes
  attribute 11538 = type "Buscamper of Camperbus"
  30 adverts per page (fixed), newest first, every page can be reached

These pages ignore every query parameter (checked live: sort, limit, year and price), so the year, price and country
limits are applied here. Adverts that leave a value out are kept.

The result pages show the engine brand of an advert when it is Fiat, Ford or Mercedes, but mostly leave it out when the
seller chose "Overige merken". The daily full scan asks the site's own filter for those adverts (camper brands only, a few
pages) and stores engine_make "other": such a camper is very likely not built on a Fiat, Ford or Mercedes.
"""
import re
import unicodedata

from . import base
from .base import LayoutError, SearchResult, digits, make_listing

BUS_ID = 11538
BUS_LABEL = "Buscamper of Camperbus"
BUS_PATH = f"f/buscamper-of-camperbus/{BUS_ID}/"
PAGE_SIZE = 30
OTHER_ENGINE_ID = 14138
# Camper brands that build on several vans: path name -> id in the site's brand filter.
CONVERTERS = {
    "possl": 11535, "adria": 11496, "burstner": 11500, "dethleffs": 11503, "hobby": 11492, "knaus": 11493,
    "weinsberg": 14298, "sunlight": 12212, "capron": 11529, "karmann": 11533, "vantourer": 443391, "etrusco": 14282,
    "lmc": 11534, "malibu": 14285, "chausson": 11531, "challenger": 14280, "hymer": 11506, "pilote": 14064, "rapido": 2050}
ENGINE_PAGES = 8        # at most; about 5 are needed on Marktplaats and 2 on 2dehands
FULL_SCAN = 20          # with fewer pages to spend only the newest adverts are read, and not this filter

# European country names in Dutch and French, without accents.
COUNTRY_CODES = {name: code for code, names in {
    "NL": "nederland|pays-bas", "BE": "belgie|belgique", "DE": "duitsland|allemagne", "FR": "frankrijk|france",
    "LU": "luxemburg|luxembourg", "AT": "oostenrijk|autriche", "CH": "zwitserland|suisse",
    "LI": "liechtenstein", "ES": "spanje|espagne", "PT": "portugal", "IT": "italie", "MT": "malta|malte",
    "GR": "griekenland|grece", "CY": "cyprus|chypre", "TR": "turkije|turquie", "IE": "ierland|irlande",
    "GB": "verenigd koninkrijk|groot-brittannie|engeland|schotland|wales|noord-ierland|royaume-uni|grande-bretagne"
          "|angleterre",
    "DK": "denemarken|danemark", "SE": "zweden|suede", "NO": "noorwegen|norvege", "FI": "finland|finlande",
    "IS": "ijsland|islande", "EE": "estland|estonie", "LV": "letland|lettonie", "LT": "litouwen|lituanie",
    "PL": "polen|pologne", "CZ": "tsjechie|tsjechische republiek|tchequie|republique tcheque",
    "SK": "slowakije|slovaquie", "HU": "hongarije|hongrie", "SI": "slovenie", "HR": "kroatie|croatie",
    "RO": "roemenie|roumanie", "BG": "bulgarije|bulgarie", "RS": "servie|serbie",
    "BA": "bosnie en herzegovina|bosnie-herzegovina|bosnie-herzegovine", "ME": "montenegro",
    "MK": "noord-macedonie|macedonie|macedoine du nord", "AL": "albanie", "XK": "kosovo",
    "MD": "moldavie", "UA": "oekraine|ukraine", "BY": "wit-rusland|belarus|bielorussie", "RU": "rusland|russie",
    "AD": "andorra|andorre", "MC": "monaco", "SM": "san marino|saint-marin",
}.items() for name in names.split("|")}
OTHER_COUNTRY = "XX"    # a named country outside the table: known to be elsewhere, so never "unknown"
# Price types without a real asking price: bids only, "see description", on request, free, exchange...
PRICED = ("FIXED", "MIN_BID")
NO_BRAND = ("overige merken", "autres marques")
# Label on the advert page -> attribute key in the result pages.
DETAIL_LABELS = {
    "adverteerder": "advertiser", "aantal slaapplaatsen": "numberOfSleepingPlaces", "type": "type",
    "kilometerstand": "mileage", "bouwjaar": "constructionYear", "merk": "brand", "merk motor": "engineBrand",
    "totale voertuiglengte": "totalVehicleLength", "brandstof": "fuel", "transmissie": "transmission",
    "soort toilet": "toilet", "soort verwarming": "heating", "interieur": "options", "exterieur": "exterior",
    "veiligheid": "safety",
}


def page_url(base_url, category, page=1):
    return f"{base_url}/l/caravans-en-kamperen/{category}/{BUS_PATH}" + (f"p/{page}/" if page > 1 else "")


def engine_url(base_url, category, page=1):
    """Buscampers of the camper brands above whose seller chose "Overige merken" as engine brand."""
    names = "+".join(["buscamper-of-camperbus", "overige-merken", *CONVERTERS])
    ids = "+".join(map(str, [BUS_ID, OTHER_ENGINE_ID, *CONVERTERS.values()]))
    return f"{base_url}/l/caravans-en-kamperen/{category}/f/{names}/{ids}/" + (f"p/{page}/" if page > 1 else "")


def engine_make(attrs):
    brand = (attrs.get("engineBrand") or [""])[0]
    return "other" if brand.lower() in NO_BRAND else brand


def results(page, name):
    """The search response inside a result page. Raises LayoutError when it is missing or not the buscamper search."""
    data = base.next_data(page, name)
    try:
        found = data["props"]["pageProps"]["searchRequestAndResponse"]
        listings, ids = found["listings"], found["searchRequest"]["attributesById"]
    except (KeyError, TypeError) as e:
        raise LayoutError(f"{name}: zoekresultaten niet gevonden") from e
    if not isinstance(listings, list):
        raise LayoutError(f"{name}: zoekresultaten niet gevonden")
    if BUS_ID not in (ids or []):
        raise LayoutError(f"{name}: het filter voor buscampers werkt niet meer")
    return found


def attributes(raw):
    """{key: [values]} from attributes and extendedAttributes."""
    out = {}
    for a in (raw.get("attributes") or []) + (raw.get("extendedAttributes") or []):
        if isinstance(a, dict) and a.get("key"):
            values = a.get("values") or ([a["value"]] if a.get("value") is not None else [])
            if values:
                out.setdefault(a["key"], [str(v) for v in values])
    return out


def price_of(info):
    info = info or {}
    cents = info.get("priceCents")
    if info.get("priceType") not in PRICED or not isinstance(cents, (int, float)) or cents <= 0:
        return None
    return int(cents) // 100


def attribute_fields(attrs):
    """Raw contract fields that the site's attributes state. Absent equipment is unknown, never 0."""
    first = lambda key: (attrs.get(key) or [""])[0]
    has = lambda key, word: any(word in v.lower() for v in attrs.get(key, []))
    km = digits(first("mileage"))
    beds = re.search(r"tot en met (\d+)|jusqu'à (\d+)", first("numberOfSleepingPlaces").lower())
    brand = first("brand")
    advertiser = first("advertiser").lower()
    return {
        "year": base.year_of(first("constructionYear")),
        "mileage": km if km is not None and km >= 10 else None,     # 0 and 1 are placeholders
        "fuel": first("fuel"),
        "gear": first("transmission"),
        "make": "" if brand.lower() in NO_BRAND else brand,
        "beds": int(beds[1] or beds[2]) if beds else None,          # "meer dan 6" stays unknown
        "toilet": 1 if attrs.get("toilet") else None,
        "shower": 1 if has("options", "douche") else None,
        "heating": 1 if attrs.get("heating") or has("options", "vloerverwarming") else None,
        "roof": "hefdak" if has("exterior", "hefdak") else "",
        "seller_type": {"bedrijf": "dealer", "particulier": "private"}.get(advertiser, ""),
    }


def equipment_text(attrs):
    """Equipment as extra description lines. The length class ('5 tot 6 meter') is left out: it is no exact length."""
    lines = []
    engine = (attrs.get("engineBrand") or [""])[0]
    if engine and engine.lower() not in NO_BRAND:
        lines.append(f"Merk motor: {engine}")
    for key, label in (("toilet", "Toilet"), ("heating", "Verwarming"), ("layout", "Indeling"),
                       ("options", "Interieur"), ("exterior", "Exterieur"), ("safety", "Veiligheid")):
        if attrs.get(key):
            lines.append(f"{label}: {', '.join(attrs[key])}")
    return "\n".join(lines)


def _snippet(raw):
    """Both excerpts of the advert text; the second usually starts further on in the text."""
    a = (raw.get("description") or "").strip()
    b = (raw.get("categorySpecificDescription") or "").strip()
    if not b or a.startswith(b):
        return a
    return b if b[:40].lower() == a[:40].lower() else f"{a} ... {b}".strip(". ")


def _image(raw):
    for pic in raw.get("pictures") or []:
        url = isinstance(pic, dict) and (pic.get("largeUrl") or pic.get("mediumUrl"))
        if url:
            return "https:" + url if url.startswith("//") else url
    return None


def _country(location, default):
    name = unicodedata.normalize("NFKD", (location.get("countryName") or "").strip().lower())
    name = "".join(c for c in name if not unicodedata.combining(c))
    if name:
        return COUNTRY_CODES.get(name, OTHER_COUNTRY)
    return "" if location.get("abroad") else default


def parse_listing(raw, *, key, base_url, country):
    attrs = attributes(raw)
    f = attribute_fields(attrs)
    if not f["seller_type"] and "DEALER_ACCESS" in (raw.get("traits") or []):
        f["seller_type"] = "dealer"
    location = raw.get("location") or {}
    # Promoted adverts always show today's date, which says nothing about when they were placed.
    promoted = (raw.get("priorityProduct") or "NONE") != "NONE"
    listing = make_listing(
        key, raw["itemId"], base_url + raw["vipUrl"], raw.get("title"), price_of(raw.get("priceInfo")),
        description="\n".join(t for t in (_snippet(raw), equipment_text(attrs)) if t),
        image=_image(raw), country=_country(location, country), city=location.get("cityName"),
        # The data is published, so names of private (or possibly private) sellers are not stored.
        seller=(raw.get("sellerInformation") or {}).get("sellerName") if f["seller_type"] == "dealer" else "",
        listed_at=None if promoted else base.parse_date(raw.get("date")),
        body=(attrs.get("type") or [BUS_LABEL])[0],                 # the search itself is filtered on this type
        **f)
    if engine_make(attrs):
        listing["engine_make"] = engine_make(attrs)
    return listing


def within(listing, limits):
    """False only when the advert states a value outside the limits."""
    year, price, country = listing["year"], listing["price"], listing["country"]
    return not (
        (limits.get("year_from") and year is not None and year < limits["year_from"])
        or (limits.get("price_to") and price is not None and price > limits["price_to"])
        or (limits.get("countries") and country and country not in limits["countries"]))


def read_engines(out, *, key, name, base_url, category):
    """Sets engine_make "other" on the listings in out. They are complete without it, so an error only ends this step."""
    by_id = {x["id"]: x for x in out}
    try:
        for page in range(1, ENGINE_PAGES + 1):
            base.pause(3)
            found = results(base.fetch(engine_url(base_url, category, page), name), name)
            ids = found["searchRequest"]["attributesById"]
            if OTHER_ENGINE_ID not in ids:
                return                      # the site ignored the filter
            for r in found["listings"]:
                listing = by_id.get(f"{key}:{r.get('itemId')}") if isinstance(r, dict) else None
                if listing and not listing.get("engine_make"):
                    listing["engine_make"] = "other"
            if not found["listings"] or page * PAGE_SIZE >= (digits(found.get("totalResultCount")) or 0):
                return
    except base.BlockedError:
        raise
    except base.FetchError:
        return


def search(limits, max_pages, *, key, name, base_url, category, country):
    """`total` is the site's own count of buscampers, before our year and price limits.
    `complete` needs as many distinct adverts read (also before our limits) as the latest total."""
    out, seen, total, complete = [], set(), None, False
    for page in range(1, max_pages + 1):
        if page > 1:
            base.pause(3)
        found = results(base.fetch(page_url(base_url, category, page), name), name)
        raw = found["listings"]
        if digits(found.get("totalResultCount")) is not None:
            total = digits(found["totalResultCount"])
        usable = [r for r in raw if isinstance(r, dict) and r.get("itemId")
                  and str(r.get("vipUrl") or "").startswith("/v/")]
        if raw and not usable:
            raise LayoutError(f"{name}: advertenties niet leesbaar")
        if page == 1 and not raw and total:
            raise LayoutError(f"{name}: advertenties niet gevonden")
        for r in usable:
            if r["itemId"] in seen:
                continue
            seen.add(r["itemId"])
            listing = parse_listing(r, key=key, base_url=base_url, country=country)
            if within(listing, limits):
                out.append(listing)
        if not raw or (page * PAGE_SIZE >= total if total is not None else len(raw) < PAGE_SIZE):
            # Short pages and adverts shifting between pages leave gaps, so count what was really read.
            complete = total is not None and len(seen) >= total
            break
    if max_pages > FULL_SCAN:
        read_engines(out, key=key, name=name, base_url=base_url, category=category)
    return SearchResult(out, total, complete)


def parse_details(page, listing, name):
    """Full text and the specification table of an advert page; only fields the listing did not have yet."""
    s = base.soup(page)
    text = s.select_one(".Description-module-description")
    attrs = {}
    for item in s.select(".Attributes-module-item"):
        label, value = item.select_one(".Attributes-module-label"), item.select_one(".Attributes-module-value")
        key = DETAIL_LABELS.get(label.get_text(" ", strip=True).lower()) if label else None
        if key and value:
            parts = [p.strip() for t in value.stripped_strings
                     for p in (t.split(",") if key in ("options", "exterior", "safety") else [t])]
            attrs[key] = [p for p in parts if p]
    if text is None and not attrs:
        raise LayoutError(f"{name}: advertentietekst niet gevonden")
    if text is not None:
        for br in text.find_all("br"):
            br.replace_with("\n")
    lines = [" ".join(line.split()) for line in text.get_text().splitlines()] if text is not None else []
    new_engine = engine_make(attrs)
    full = re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip() or listing.get("description", "")
    extra = equipment_text(attrs)
    if extra and extra not in full:
        full = f"{full}\n{extra}".strip()
    new = {k: v for k, v in attribute_fields(attrs).items() if v not in (None, "") and listing.get(k) in (None, "")}
    if full and full != listing.get("description"):
        new["description"] = full
    if new_engine and not listing.get("engine_make"):
        new["engine_make"] = new_engine
    return new


def details(listing, *, name, base_url):
    url = listing["url"]
    if not url.startswith(base_url + "/v/") or "?" in url:          # robots.txt forbids /v/ pages with parameters
        return {}
    return parse_details(base.fetch(url, name), listing, name)
