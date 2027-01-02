# Data contract

All parts of Buscamper Tracker share these formats. Code and comments are in English, everything the user sees is in Dutch.

## 1. Source module: `sources/<key>.py`

    KEY, NAME, BASE (origin), LINK (search page a person can open), COUNTRIES (subset of NL, BE, DE), NOTES
    BLOCKED = "reason"                        # optional: never fetched, shown as blocked with LINK
    QUICK_PAGES, DEEP_PAGES                   # optional: max_pages of an ordinary and of the daily full scan
    DETAIL_PAGES, DETAIL_PAUSE                # optional: advert pages per run, seconds between them
    def search(limits: dict, max_pages: int) -> SearchResult
    def details(listing: dict) -> dict        # optional: reads one advert page, returns only newly found raw fields

`limits` = {"year_from": 2020, "price_to": 100000, "countries": ["NL","DE","BE"]}. Use the site's own filters for
these and for its buscamper/Kastenwagen/camper-van category where they exist, newest first. Listings of other
camper types may come through; `facts.py` removes them. Stop on the last page; `complete` is True only if every match was read.
Raise BlockedError / LayoutError / FetchError (Dutch message). Unknown values are None or "". Never invent data.
Requests go through `base.fetch`; one ordinary request at a time with `base.pause()` between pages. Follow robots.txt.
Never work around a refusal or bot check.

## 2. Raw listing: `base.make_listing(...)`

id "<key>:<site id>", source, url, title, version, description (all useful advert text), price (int EUR or None),
mileage (km), year, fuel, gear, power_hp, image (https url), country (ISO), city, seller, seller_type ("dealer"|"private"|""),
listed_at (unix), and when the site states them as fields: make, model, body (the site's own category text), length_cm,
roof, beds, seats, toilet, shower, heating, solar. Optional, set on the returned dict: chassis (van make as a site field), engine_cc,
engine_make ("Fiat", "Ford", "Mercedes" or "other").

## 3. Facts: `facts.enrich(raw) -> dict` (copy of raw plus)

- camper_type: "bus" | "other" | "unknown"   ("other" = semi-integrated, alcove, integrated, caravan, parts, rental ad, bare van)
- base: van make ("Fiat", "Volkswagen", ...) or ""       converter: ("Hymer", "Pössl", ...) or ""
- base_maybe: when base is "", the vans this model can be built on, from maker data (docs/model-vans.json), counted
  adverts (docs/model-bases.json) and the engine (facts_vans.py). One name = almost certain, several = one of these
- brands: unique list of base + converter (+ make)       model: short model name or ""
- length_cm: int or None; length_est: 1 when derived from a known model length, else 0
- roof: "hefdak" | "hoogdak" | "hoogdak_hefdak" | "standaard" | ""
- toilet, shower, heating, solar: 1 (stated), 0 (explicitly absent), None (unknown)
- beds, seats: int or None
- gear: "automaat" | "handgeschakeld" | ""      fuel: "diesel" | "benzine" | "elektrisch" | "hybride" | ""
- name: short display name, e.g. "Hymer Free 540"

## 4. `data/config.json` (edited by the dashboard)

    {"interval": "hour",                     // 15min | hour | day | manual
     "limits": {"year_from": 2020, "price_to": 100000, "countries": ["NL","DE","BE"]},
     "defaults": <filters>,                  // starting filters, also used for alerts
     "favorites": [ids], "pins": [ids], "edits": {"<id>": {"length_cm": 541, ...}}, "alerts": true}

`<filters>` = {"year_from": 2022, "year_to": null, "length_from": 530, "length_to": 550, "km_to": 75000,
"price_from": null, "price_to": 100000, "brands": ["Fiat"], "countries": [], "sources": [], "roof": [],
"gear": [], "toilet": false, "shower": false, "heating": false, "solar": false, "beds_from": null, "seats_from": null,
"hide_unknown": false}. An empty list, null or false means no restriction.
`brands` is ordered by van: "Fiat" = everything built on a Fiat, "Fiat > Hymer" = only Hymer on Fiat, "Fiat > -" = no camper
brand named, "Onbekend" = van not known. An advert whose van is not certain belongs only to "Onbekend".

`static/filters.js` (works in the browser as `window.Filters` and in Node through module.exports) holds
`DEFAULTS`, `matches(listing, filters)` and `unknowns(listing, filters)` (names of active filters the advert says nothing
about). Dashboard and alerts both use it. A missing value passes unless hide_unknown is true.

## 5. `data/state.json` (written by `collect.py`)

    {"generated": ts, "last_refresh": ts, "interval": "hour", "limits": {...}, "config": {... config.json ...},
     "sources": [{"key","name","link","countries","notes","state": "ok|empty|blocked|broken|waiting|off","message","count","last_run"}],
     "stats": [{"ts","count","median","min","max"}],       // one entry per full scan
     "listings": [ facts listing without description, plus
        "excerpt" (first 240 chars), "first_seen","last_seen","active" (0|1),"first_price","previous_price",
        "price_history": [{"ts","price"}], "group": id of the oldest advert of the same vehicle ]}

Inactive listings stay 30 days. `edits` are applied by the dashboard and alerts, not stored in the listing.
Local mode: `python server.py` serves static/ on http://localhost:8643, GET /data/state.json, PUT /api/config, POST /api/refresh,
GET /api/status -> {"refreshing": bool}. Online mode: the dashboard reads the `data` branch and writes config.json through the GitHub API.
