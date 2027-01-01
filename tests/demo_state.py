"""Writes a fictional state.json for trying the dashboard: python tests/demo_state.py <path>"""
import json
import random
import sys
import time
from pathlib import Path

DAY = 86400
# base, converter, model, length, roof, beds, seats, new price
MODELS = [
    ("Fiat", "Hymer", "Free 540", 541, "hoogdak", 2, 4, 74000), ("Fiat", "Hymer", "Free 540 Blue Evolution", 541, "hoogdak", 2, 4, 82000),
    ("Fiat", "Hymer", "Free 600", 599, "hoogdak", 2, 4, 79000), ("Fiat", "Hymer", "Yellowstone", 599, "hoogdak_hefdak", 4, 4, 88000),
    ("Fiat", "Weinsberg", "CaraBus 540 MQ", 541, "hoogdak", 2, 4, 61000), ("Fiat", "Knaus", "BoxStar 540 Road", 541, "hoogdak", 2, 4, 66000),
    ("Fiat", "Bürstner", "Eliseo C 540", 541, "hoogdak", 2, 4, 63000), ("Fiat", "Carado", "CV 540", 541, "hoogdak", 2, 4, 59000),
    ("Fiat", "Adria", "Twin Plus 600 SPB", 599, "hoogdak", 2, 4, 72000), ("Citroën", "Pössl", "Summit 540", 541, "hoogdak", 2, 4, 62000),
    ("Citroën", "Pössl", "Campster", 495, "hefdak", 4, 5, 58000), ("Volkswagen", "", "California Ocean", 490, "hefdak", 4, 4, 83000),
    ("Volkswagen", "", "Grand California 600", 599, "hoogdak", 2, 4, 89000), ("Mercedes-Benz", "", "Marco Polo", 514, "hefdak", 4, 4, 86000),
    ("Ford", "Westfalia", "Nugget", 534, "hefdak", 4, 5, 73000), ("Fiat", "", "Ducato L2H2 zelfbouw", None, "", None, None, 44000),
]
PLACES = {
    "NL": ["Utrecht", "Zwolle", "Breda", "Apeldoorn", "Alkmaar", "Roermond"],
    "DE": ["Münster", "Kleve", "Köln", "Oldenburg", "Bad Waldsee", "Kassel"],
    "BE": ["Gent", "Hasselt", "Antwerpen", "Brugge", "Namen"],
}
SITES = [
    ("demo_a", "Voorbeeldsite A", ["NL", "BE", "DE"], "ok", ""), ("demo_b", "Voorbeeldsite B", ["NL"], "ok", ""),
    ("demo_c", "Voorbeeldsite C", ["DE"], "ok", ""), ("demo_d", "Voorbeeldsite D", ["BE"], "ok", ""),
    ("demo_e", "Voorbeeldsite E", ["NL"], "empty", "Geen passende buscampers gevonden"),
    ("demo_f", "Voorbeeldsite F", ["DE"], "blocked", "Voorbeeldsite F weigert automatische bezoeken"),
    ("demo_g", "Voorbeeldsite G", ["BE"], "broken", "Voorbeeldsite G: paginagegevens niet gevonden"),
    ("demo_h", "Voorbeeldsite H", ["NL"], "waiting", ""),
]
DEFAULTS = {
    "year_from": 2022, "year_to": None, "length_from": 530, "length_to": 550, "km_to": 75000, "price_from": None,
    "price_to": 100000, "brands": ["Fiat", "Hymer"], "countries": [], "sources": [], "roof": [], "gear": [],
    "toilet": False, "shower": False, "heating": False, "solar": False, "beds_from": None, "seats_from": None,
    "hide_unknown": False,
}


def listing(rng, n, now):
    base, converter, model, length, roof, beds, seats, new = MODELS[n % len(MODELS)] if n % 3 else MODELS[rng.randrange(8)]
    year = rng.choice([2020, 2021, 2022, 2022, 2023, 2023, 2024, 2025])
    km = max(900, (2027 - year) * rng.randrange(7000, 19000))
    price = min(99950, max(29950, round(new * (1 - .055 * (2027 - year)) * rng.uniform(.95, 1.15) / 500) * 500 - 50))
    site = SITES[rng.randrange(4)]
    country = rng.choice(site[2])
    gear = rng.choice(["automaat", "automaat", "handgeschakeld", ""])
    found = now - (40 * DAY if n % 4 == 0 else rng.uniform(.2, 40) * DAY)
    history = [{"ts": found, "price": price}]
    if n % 5 == 1:
        found = now - 30 * DAY
        history = [{"ts": found, "price": price + 3500}, {"ts": now - 14 * DAY, "price": price + 2000}, {"ts": now - 3 * DAY, "price": price}]
    elif n % 13 == 2:
        found = now - 20 * DAY
        history = [{"ts": found, "price": price - 1000}, {"ts": now - 5 * DAY, "price": price}]
    name = " ".join(x for x in (converter or base, model) if x)
    known = length is not None and n % 9 != 4
    yes = lambda: rng.choice([1, 1, 1, 0, None])  # noqa: E731
    toilet, shower, heating, solar = (yes() for _ in range(4))
    title = {"DE": f"{name} {gear and gear.capitalize()} Solar Standheizung Kastenwagen", "BE": f"{name} buscamper | {year} | 1e eigenaar",
             "NL": f"{base} {name} 140 pk {gear} | airco | camera".replace(f"{base} {base}", base)}[country]
    sold = n % 15 == 7
    return {
        "id": f"{site[0]}:{1000 + n}", "source": site[0], "url": f"https://example.com/{site[0]}/{1000 + n}",
        "title": " ".join(title.split()), "version": "", "price": None if n == 20 else price, "mileage": None if n % 17 == 5 else km, "year": year,
        "fuel": "diesel", "gear": gear, "power_hp": rng.choice([120, 140, 160, 180, None]),
        "image": None if n % 11 == 3 else f"https://placehold.co/640x480/2a2a2a/8a8a8a?text=Voorbeeld+{n + 1}",
        "country": country, "city": rng.choice(PLACES[country]), "seller": rng.choice(["Camperbedrijf Voorbeeld", "Demo Campers", ""]),
        "seller_type": rng.choice(["dealer", "dealer", "private", ""]), "listed_at": found - DAY, "make": base, "model": model, "body": "Buscamper",
        "length_cm": length if known else None, "length_est": int(known and n % 4 == 1), "roof": roof if n % 7 != 6 else "",
        "beds": beds if n % 6 else None, "seats": seats if n % 5 else None, "toilet": toilet, "shower": shower, "heating": heating, "solar": solar,
        "camper_type": "bus" if model != "Ducato L2H2 zelfbouw" else "unknown", "base": base, "converter": converter,
        "brands": [x for x in (base, converter) if x], "name": name,
        "excerpt": f"Fictieve voorbeeldadvertentie. Nette {name} uit {year} met {km} km op de teller. Dwarsbed achterin, keuken met "
                   "koelkast, draaibare voorstoelen en luifel. Onderhoudsboekje aanwezig en direct beschikbaar.",
        "first_seen": found, "last_seen": now - (6 * DAY if sold else 600), "active": 0 if sold else 1,
        "first_price": history[0]["price"], "previous_price": history[-2]["price"] if len(history) > 1 else None,
        "price_history": [] if n == 20 else history, "group": f"{site[0]}:{1000 + n}",
    }


def build(now=None):
    now, rng = now or time.time(), random.Random(540)
    rows = [listing(rng, n, now) for n in range(54)]
    for n in (1, 4, 9, 9, 13, 22):  # the same van on another site
        twin = dict(rows[n])
        site = next(s for s in SITES[:4] if s[0] not in {r["source"] for r in rows if r["group"] == twin["group"]})
        price = twin["price"] + rng.choice([-500, 0, 750])
        twin.update(id=f"{site[0]}:{2000 + len(rows)}", source=site[0], url=f"https://example.com/{site[0]}/{2000 + len(rows)}",
                    price=price, first_price=price, previous_price=None, active=1, last_seen=now - 600,
                    first_seen=twin["first_seen"] + DAY / 10, length_est=0)
        twin["price_history"] = [{"ts": twin["first_seen"], "price": price}]
        rows.append(twin)
    prices = sorted(r["price"] for r in rows if r["active"] and r["price"])
    median = prices[len(prices) // 2]
    stats = [{"ts": now - d * DAY, "count": len(prices) - d // 3, "median": median + d * 70 + rng.randrange(-400, 400),
              "min": prices[0], "max": prices[-1]} for d in range(30, -1, -1)]
    limits = {"year_from": 2020, "price_to": 100000, "countries": ["NL", "DE", "BE"]}
    config = {"interval": "hour", "limits": limits, "defaults": DEFAULTS, "favorites": [rows[3]["id"]], "pins": [], "edits": {}, "alerts": True}
    sources = [{"key": k, "name": name, "link": f"https://example.com/{k}", "countries": c, "notes": "", "state": s, "message": m,
                "count": sum(r["source"] == k and r["active"] for r in rows), "last_run": None if s == "waiting" else now - 600}
               for k, name, c, s, m in SITES]
    return {"generated": now, "last_refresh": now - 600, "interval": "hour", "limits": limits, "config": config, "sources": sources,
            "stats": stats, "listings": rows}


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Gebruik: python tests/demo_state.py <pad naar state.json>")
    target = Path(sys.argv[1]).resolve()
    if target.parent == Path(__file__).resolve().parents[1] / "data":
        sys.exit("Kies een pad buiten data/: daar staan de echte gegevens.")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(build(), ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"Voorbeeldgegevens geschreven naar {target}")
