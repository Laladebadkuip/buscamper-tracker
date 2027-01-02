"""Buscampers from the public viaBOVAG.nl result pages (Dutch BOVAG dealers).

Filters and paging are path segments, which robots.txt allows. Sorting, postcode and keyword paths are disallowed
and never used, so the site's own "best results" order applies. The ads travel as JSON in the Next.js flight data.
The ads do not name the van a camper is built on, but the site has a filter for it ("Merk voertuig"). The daily full
scan also reads the list per van and stores the answer as `chassis`.
"""
import html
import json
import re

from .base import BlockedError, FetchError, LayoutError, SearchResult, digits, fetch, length_cm, make_listing, parse_date, pause, year_of

KEY = "viabovag"
NAME = "viaBOVAG.nl"
BASE = "https://www.viabovag.nl"
LINK = BASE + "/kamperen/busmodel/voertuigsoort-camper"
COUNTRIES = ["NL"]
QUICK_PAGES = 20  # no newest-first order is allowed, so every scan reads all (about 14) pages
CHASSIS_PAGES = 25  # extra pages of the daily full scan (about 16 are needed)
NOTES = "Campers van BOVAG-dealers, categorie busmodel. Sorteren op nieuwste mag niet van de site, dus de volgorde is die van viaBOVAG."
PAGE_SIZE = 24
# The only price steps the site knows; the exact limit is applied here afterwards.
PRICES = [1000, 2000, 3000, 4000, 5000, 6000, 7000, 8000, 9000, 10000, 12500, 15000, 17500, 20000, 25000, 30000, 40000,
          50000, 60000, 70000, 80000, 90000, 100000, 120000, 140000, 160000, 180000, 200000]

_PUSH = re.compile(r'self\.__next_f\.push\(\[1,("(?:[^"\\]|\\.)*")\]\)')
_AD = re.compile(re.escape(BASE) + r"/camper/aanbod/[^/?#]*?([a-z0-9]{7})/?$")
# The site's names for the van. Dealers can also type their own ("Fiat 2.2 m-jet"); those start with the make.
_CHASSIS = {"fiat": "Fiat", "citroen": "Citroën", "citroën": "Citroën", "peugeot": "Peugeot", "ford": "Ford", "opel": "Opel",
            "mercedes-benz": "Mercedes-Benz", "mercedes": "Mercedes-Benz", "volkswagen": "Volkswagen", "vw": "Volkswagen",
            "renault": "Renault", "man": "MAN", "toyota": "Toyota", "nissan": "Nissan", "iveco": "Iveco"}
_GEAR = {"automatisch": "Automaat", "automaat": "Automaat"}


def flight(page):
    """The Next.js flight data of a page as one string ("" when there is none). Shared with gaspedaal.py."""
    out = []
    for m in _PUSH.finditer(page):
        try:
            out.append(json.loads(m[1]))
        except ValueError:
            continue
    return "".join(out)


def json_after(text, marker, kind=(dict, list)):
    """The first JSON value of the wanted kind that directly follows marker, or None."""
    start = text.find(marker)
    while start >= 0:
        try:
            value, _ = json.JSONDecoder().raw_decode(text, start + len(marker))
            if isinstance(value, kind):
                return value
        except ValueError:
            pass
        start = text.find(marker, start + 1)
    return None


def _dict(value):
    return value if isinstance(value, dict) else {}


def _text(value):
    return value.strip() if isinstance(value, str) and not value.startswith("$") else ""


def _resolve(text, value):
    """Long texts are stored apart as 'id:T<length in bytes, hex>,<text>' and referred to as '$id'."""
    if not isinstance(value, str) or not re.fullmatch(r"\$[0-9a-f]+", value):
        return value if isinstance(value, str) else ""
    ref = value[1:]
    m = re.search(rf"(?:^|\n){ref}:T([0-9a-f]+),", text) or re.search(rf"{ref}:T([0-9a-f]+),", text)
    return text[m.end():].encode("utf-8")[:int(m[1], 16)].decode("utf-8", "ignore") if m else ""


def _plain(markup):
    text = re.sub(r"<br\s*/?>|</(?:p|li|div)>", "\n", markup or "", flags=re.I)
    text = html.unescape(re.sub(r"<[^>]+>", " ", text))
    lines = (" ".join(line.split()) for line in text.splitlines())
    return "\n".join(line for line in lines if line)


def chassis_make(value):
    """'Citroen' -> 'Citroën', 'Fiat 2.2 m-jet' -> 'Fiat', anything unknown -> ''."""
    return _CHASSIS.get((_text(value).lower().split() or [""])[0], "")


def build_url(limits, page=1, chassis=""):
    path = "/kamperen"
    if limits.get("price_to"):
        step = next((p for p in PRICES if p >= limits["price_to"]), None)
        path += f"/prijs-tot-en-met-{step}" if step else ""
    if limits.get("year_from"):
        path += f"/bouwjaar-vanaf-{int(limits['year_from'])}"
    path += "/busmodel/voertuigsoort-camper" + (f"/merk-voertuig-{chassis}" if chassis else "")
    return BASE + path + (f"/pagina-{page}" if page > 1 else "")


def parse_ad(ad):
    url = _text(ad.get("url"))
    m = _AD.match(url)
    if not m:
        return None
    v, company = _dict(ad.get("vehicle")), _dict(ad.get("company"))
    gear, image = _text(v.get("transmissionType")), _text(ad.get("imageUrl"))
    mileage = digits(v.get("mileage"))
    return make_listing(
        KEY, m[1], url, _text(ad.get("title")), digits(ad.get("price")) or None,
        version=_text(v.get("commercialVersion")), mileage=mileage, year=year_of(v.get("year")),
        fuel=_text(v.get("fuelType")), gear=_GEAR.get(gear.lower(), gear),
        image=image if image.startswith("https://") else None, country="NL", city=_text(company.get("city")),
        seller=_text(company.get("name")), seller_type="dealer", make=_text(v.get("brand")),
        model=_text(v.get("model")), body=_text(v.get("bodyType")), seats=digits(v.get("seats")))


def parse_page(page):
    """-> (listings, total number of matches)"""
    text = flight(page)
    ads = json_after(text, '"searchResults":{"results":', list)
    count = re.search(r'"searchFacets":\{"count":(\d+)', text)
    if ads is None or not count:
        raise LayoutError(f"{NAME}: advertenties niet gevonden op de pagina")
    listings = [x for x in (parse_ad(a) for a in ads if isinstance(a, dict)) if x]
    if ads and not listings:
        raise LayoutError(f"{NAME}: advertenties zijn niet leesbaar")
    return listings, int(count[1])


def chassis_options(page):
    """The van makes in the site's filter as [(path name, make, number of ads)], smallest first."""
    facets = json_after(flight(page), '"facets":', list) or []
    facet = next((f for f in facets if _dict(f).get("name") == "CamperChassisBrand"), {})
    options = [_dict(o) for o in facet.get("options") or []]
    return sorted(((o["name"], _CHASSIS[o["name"]], o["count"]) for o in options
                   if o.get("name") in _CHASSIS and isinstance(o.get("count"), int) and o["count"] > 0), key=lambda o: o[2])


def read_chassis(limits, first_page, found):
    """Sets `chassis` on the listings in found. Without it the listings are still complete, so an error only ends this step."""
    left = CHASSIS_PAGES
    try:
        for name, make, count in chassis_options(first_page):
            for page in range(1, -(-count // PAGE_SIZE) + 1):
                if not left:
                    return
                left -= 1
                pause()
                answer = fetch(build_url(limits, page, name), NAME)
                chosen = json_after(flight(answer), '"selectedFacets":', list) or []
                if not any(_dict(f).get("id") == "CamperChassisBrand" and chassis_make(f.get("label")) == make for f in chosen):
                    return      # the site ignored the filter: every ad would get this make
                for item in parse_page(answer)[0]:
                    if item["id"] in found:
                        found[item["id"]]["chassis"] = make
    except BlockedError:
        raise
    except FetchError:
        return


def search(limits, max_pages):
    if "NL" not in (limits.get("countries") or COUNTRIES):
        return SearchResult([], 0, True)
    found, total, first_page = {}, None, ""
    for page in range(1, max_pages + 1):
        if page > 1:
            pause()
        answer = fetch(build_url(limits, page), NAME)
        first_page = first_page or answer
        listings, total = parse_page(answer)
        for item in listings:
            found.setdefault(item["id"], item)
        if not listings or page * PAGE_SIZE >= total:
            break
    if max_pages > QUICK_PAGES:     # once a day; collect.py keeps the value in between
        read_chassis(limits, first_page, found)
    top = limits.get("price_to")
    kept = [x for x in found.values() if not top or x["price"] is None or x["price"] <= top]
    return SearchResult(kept, total, total is not None and len(found) >= total)


# ---------------------------------------------------------------- advert page

# Only these specification rows go into the description: others (licence plate, "voormalig verhuurvoertuig: Nee")
# are private or would mislead a text search.
_ROWS = ("Automerk camper", "Lengte", "Breedte", "Hoogte", "Stahoogte", "Sanitairindeling", "Keukenindeling",
         "Zitindeling", "Bedindeling", "Maximaal toelaatbaar gewicht")


def parse_details(page):
    text = flight(page)
    vehicle = _dict(json_after(text, '{"vehicle":', dict))
    v, ad = _dict(vehicle.get("vehicle")), _dict(vehicle.get("advertisement"))
    if not v:
        raise LayoutError(f"{NAME}: gegevens van de advertentie niet gevonden")
    rows = {}
    for group in v.get("specificationGroups") or []:
        for row in _dict(group).get("specifications") or []:
            if _dict(row).get("hasValue") and _text(row.get("formattedValue")):
                rows.setdefault(_text(row.get("label")), _text(row["formattedValue"]))
    names = [_text(_dict(a).get("formattedValue")) for a in v.get("accessories") or []]
    heating = None
    for group in v.get("optionGroups") or []:
        options = [_text(_dict(o).get("name")) for o in _dict(group).get("options") or []]
        names += options
        if _text(_dict(group).get("name")).lower() == "verwarming" and any(options):
            heating = 1
    names = list(dict.fromkeys(n for n in names if n))
    sanitary = _text(_dict(_dict(v.get("interior")).get("sanitary")).get("formattedValue"))
    stated = [n for n in names + [sanitary] if not re.search(r"voorberei|optioneel", n, re.I)]

    def has(pattern):
        return 1 if any(re.search(pattern, n, re.I) for n in stated) else None

    body = _plain(_resolve(text, _dict(ad.get("comments")).get("formattedValue")))
    extra = [f"{k}: {rows[k]}" for k in _ROWS if k in rows] + ([f"Opties: {', '.join(names)}"] if names else [])
    started = re.search(r'"availabilityStarts":"([^"]+)"', text)
    return {
        "description": "\n".join([body] * bool(body) + extra),
        "chassis": chassis_make(rows.get("Automerk camper")),
        "length_cm": length_cm(rows.get("Lengte")),
        "beds": digits(rows.get("Aantal slaapplaatsen")) or None,
        "seats": digits(rows.get("Aantal zitplaatsen")) or None,
        "power_hp": digits(rows.get("Vermogen")) if re.search(r"pk", rows.get("Vermogen", ""), re.I) else None,
        "roof": "hefdak" if has(r"\b(?:hefdak|slaaphefdak|slaapdak)\b") else "hoogdak" if has(r"\bhoogdak\b") else "",
        "toilet": has(r"toilet"),
        "shower": has(r"(?<!buiten)(?<!buiten-)(?<!buiten )douche(?!aansluiting)"),
        "heating": heating or has(r"verwarmde leefruimte|standkachel|(?:ring|lucht|vloer|gas|diesel)verwarming"),
        "solar": has(r"zonnepane|zonnecel|solar"),
        "listed_at": parse_date(started[1]) if started else None,
    }


def details(listing):
    """Fields from the advert page that the listing does not have yet."""
    if not _AD.match(listing.get("url") or ""):
        return {}
    new = parse_details(fetch(listing["url"], NAME))
    return {k: x for k, x in new.items() if x not in (None, "") and (k == "description" or listing.get(k) in (None, ""))}
