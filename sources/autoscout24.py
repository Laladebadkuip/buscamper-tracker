"""Reads campervans from AutoScout24. Every page embeds its data as JSON in <script id="__NEXT_DATA__">.

Panel van campers live in the caravan section (body type 204). Factory campers such as the VW California are often
filed under cars instead, so their model pages are read as well. The open car search (/lst?) is off limits in robots.txt,
the model pages (/lst/<make>/<model>) are not.
"""
import re
import urllib.parse

from . import base
from .base import LayoutError, SearchResult, make_listing

KEY = "autoscout24"
NAME = "AutoScout24"
BASE = "https://www.autoscout24.com"
COUNTRIES = ["NL", "BE", "DE"]
QUICK_PAGES = 2  # per sub-search; newest first
DEEP_PAGES = 200
LINK = BASE + "/lst-caravan?atype=N&body=204&cy=NL%2CD%2CB&fregfrom=2020&priceto=100000&sort=age&desc=1"
NOTES = ("Buscampers uit de camperafdeling, plus VW California, Mercedes Marco Polo en Ford Nugget uit de autoafdeling. "
         "Per zoekopdracht toont de site hooguit 4.000 advertenties.")

PAGE_SIZE = 20
_CY = {"NL": "NL", "BE": "B", "DE": "D"}
# path, article type, extra parameters
SECTIONS = (
    ("/lst-caravan", "N", {"body": "204"}),
    ("/lst/volkswagen/california", "C", {}),
    ("/lst/mercedes-benz/marco-polo", "C", {}),
    ("/lst/ford/nugget", "C", {}),
)
# Equipment labels the site itself uses. "Bath" can be any kind of wet room, so it is only kept as text.
_EQUIPMENT = {"WC": "toilet", "Separate shower": "shower", "Auxiliary heating": "heating", "Solar array": "solar"}

# Manufacturer code (HSN) on the German registration document. It names who built the van, not who built the camper.
_HSN = {"0603": "Volkswagen", "1313": "Mercedes", "3001": "Citroën", "3003": "Peugeot", "3004": "Renault", "3333": "Renault",
        "4001": "Fiat", "4136": "Fiat", "0928": "Ford", "7528": "Ford", "8566": "Ford", "0035": "Opel", "0039": "Opel",
        "1844": "Opel", "5013": "Toyota"}
_VAN_MAKES = {"Fiat": "fiat", "Citroën": "citro[eë]n", "Peugeot": "peugeot", "Ford": "ford", "Mercedes": "mercedes",
              "Volkswagen": "volkswagen|vw", "Renault": "renault", "Opel": "opel", "Toyota": "toyota", "MAN": "man",
              "Nissan": "nissan", "Iveco": "iveco"}


def van_make(text):
    """'VW Crafter' -> 'Volkswagen'. Empty when no van maker or more than one is named. Other sources use this too."""
    found = [make for make, words in _VAN_MAKES.items() if re.search(rf"\b(?:{words})\b", str(text or ""), re.I)]
    return found[0] if len(found) == 1 else ""


def engine_cc(value):
    """'2,179 cc' -> 2179. Sellers also type liters or nonsense; those give None."""
    cc = base.digits(value)
    return cc if cc and 900 <= cc <= 7000 else None


def build_url(section, limits, page=1):
    path, atype, extra = section
    query = {"atype": atype, **extra, "sort": "age", "desc": "1",
             "cy": ",".join(_CY[c] for c in limits.get("countries") or COUNTRIES if c in _CY)}
    if limits.get("year_from"):
        query["fregfrom"] = limits["year_from"]
    if limits.get("price_to"):
        query["priceto"] = limits["price_to"]
    if page > 1:
        query["page"] = page
    return BASE + path + "?" + urllib.parse.urlencode(query)


def _image(images):
    first = next((i for i in images or [] if isinstance(i, str) and i.startswith("https://")), None)
    return re.sub(r"/\d+x\d+\.(webp|jpe?g)$", r"/720x540.\1", first) if first else None


def _power(text):
    m = re.search(r"(\d+)\s*hp", str(text or ""))
    return int(m[1]) if m else None


def _seller_type(value):
    value = str(value or "").lower()
    return "dealer" if value.startswith("dealer") else "private" if value.startswith("private") else ""


def parse_listing(raw):
    vehicle, tracking = raw.get("vehicle") or {}, raw.get("tracking") or {}
    location, seller, price = raw.get("location") or {}, raw.get("seller") or {}, raw.get("price") or {}
    icons = {d.get("iconName"): d.get("data") for d in raw.get("vehicleDetails") or []
             if isinstance(d, dict) and not d.get("isPlaceholder")}
    caravan = vehicle.get("articleType") == "Caravan" or vehicle.get("type") == "Caravan"
    version = vehicle.get("modelVersionInput") or ""
    title = " ".join(x for x in (vehicle.get("make"), vehicle.get("model")) if x)
    if not vehicle.get("model"):
        title = f"{title} {version}"
    amount = price.get("priceRaw")
    kind = _seller_type(seller.get("type"))
    mileage = base.digits(tracking.get("mileage"))
    item = make_listing(
        KEY, raw["id"], urllib.parse.urljoin(BASE, raw.get("url") or ""), title,
        (base.digits(amount) if amount is not None else base.digits(price.get("priceFormatted"))) or None,
        version=version, mileage=base.digits(vehicle.get("mileageInKm")) if mileage is None else mileage,
        year=base.year_of(tracking.get("firstRegistration") or icons.get("calendar")),
        fuel=vehicle.get("fuel"), gear=vehicle.get("transmission"), power_hp=_power(icons.get("speedometer")),
        image=_image(raw.get("images")), country=location.get("countryCode"), city=location.get("city"),
        seller=seller.get("companyName") or ("Particulier" if kind == "private" else ""), seller_type=kind,
        make=vehicle.get("make"), model=vehicle.get("model"),
        # The caravan section is filtered on this category. Cars have no category in the results.
        body="Camper: Panel van" if caravan else "", beds=base.digits(icons.get("bed")))
    item["engine_cc"] = engine_cc(vehicle.get("engineDisplacementInCCM"))
    return item


def parse_page(page):
    props = (base.next_data(page, NAME).get("props") or {}).get("pageProps") or {}
    raw, total = props.get("listings"), props.get("numberOfResults")
    if not isinstance(raw, list) or not isinstance(total, int):
        raise LayoutError(f"{NAME}: advertenties niet gevonden op de pagina")
    items = [parse_listing(r) for r in raw if isinstance(r, dict) and r.get("id")]
    if total and raw and not items:
        raise LayoutError(f"{NAME}: advertenties niet leesbaar")
    return items, total, base.digits(props.get("numberOfPages")) or 0


def search(limits, max_pages):
    """Reads up to max_pages pages of each section, newest first."""
    found, total, complete, first = {}, 0, True, True
    if not any(c in _CY for c in limits.get("countries") or COUNTRIES):
        return SearchResult([], 0, True)
    for section in SECTIONS:
        section_total, done = 0, False
        for page in range(1, max_pages + 1):
            if not first:
                base.pause()
            first = False
            items, section_total, pages = parse_page(base.fetch(build_url(section, limits, page), NAME))
            for item in items:
                found.setdefault(item["id"], item)
            if not items or page >= pages:
                done = section_total <= pages * PAGE_SIZE    # false when the site's page limit hid the rest
                break
        total += section_total
        complete = complete and done
    return SearchResult(list(found.values()), total, complete)


def _text(fragment):
    return base.soup(re.sub(r"<br\s*/?>|</(?:p|li|div|ul)>", "\n", fragment or "", flags=re.I)).get_text().strip()


def parse_details(page):
    props = (base.next_data(page, NAME).get("props") or {}).get("pageProps") or {}
    advert = props.get("listingDetails")
    if not isinstance(advert, dict) or not isinstance(advert.get("vehicle"), dict):
        raise LayoutError(f"{NAME}: advertentiegegevens niet gevonden")
    vehicle = advert["vehicle"]
    equipment = [e["id"] for group in (vehicle.get("equipment") or {}).values() if isinstance(group, list)
                 for e in group if isinstance(e, dict) and e.get("id")]
    description = _text(advert.get("description"))
    if equipment:
        description = f"{description}\n\nUitrusting: {', '.join(equipment)}".strip()
    length = ((vehicle.get("rawData") or {}).get("totalLength") or {}).get("raw")
    facts = {
        "description": description, "length_cm": base.length_cm(length), "beds": vehicle.get("numberOfBeds"),
        "seats": vehicle.get("numberOfSeats"), "power_hp": vehicle.get("rawPowerInHp"),
        "mileage": vehicle.get("mileageInKmRaw"), "fuel": (vehicle.get("fuelCategory") or {}).get("formatted"),
        "gear": vehicle.get("transmissionType"),
        "year": base.year_of(vehicle.get("firstRegistrationDateRaw")) or base.year_of(vehicle.get("productionYear")),
        "listed_at": base.parse_date(advert.get("createdTimestampWithOffset")),
        "engine_cc": engine_cc(vehicle.get("rawDisplacementInCCM")),
        "chassis": van_make(vehicle.get("chassisManufacturerName")) or _HSN.get(str(vehicle.get("hsnTsn") or "")[:4], ""),
    }
    facts.update({key: 1 for label, key in _EQUIPMENT.items() if label in equipment})
    return facts


def details(listing):
    parts = urllib.parse.urlsplit(listing.get("url") or "")
    if parts.netloc != "www.autoscout24.com" or not parts.path.startswith("/offers/") \
            or parts.path.startswith("/offers/-"):    # robots.txt
        return {}
    new = parse_details(base.fetch(listing["url"], NAME))
    return {k: v for k, v in new.items() if v not in (None, "") and listing.get(k) in (None, "")}
