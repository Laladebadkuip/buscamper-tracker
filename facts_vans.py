"""Technical fingerprint: which van fits the engine, power, gearbox, displacement and year of a camper.

The makes sold different engines and gearboxes, so the numbers in an advert often leave one make. Examples: 160 hp is a
Ducato, 165 hp with a manual gearbox a Jumper or Boxer, 170 hp a Transit or Sprinter, and the Jumper and Boxer had no
automatic gearbox before the eight-speed of summer 2024.

A rule removes makes from the list of makes the camper model is known to be built on. It adds one in a single case: evidence
for a Boxer fits the Jumper just as well, and evidence for a MAN TGE fits the Crafter, so that twin is put beside it. When the
advert contradicts itself or the list, nothing is concluded.
"""
import re
import unicodedata

PSA = {"Citroën", "Peugeot"}
STELLANTIS = PSA | {"Opel", "Toyota"}      # Movano and Proace Max are the same van as the Jumper since 2021 / 2024
SMALL_CM = 550                             # Jumpy, Transit Custom, Trafic and the like stay below this
AT8_YEAR = 2025                            # first registration year in which a Jumper/Boxer camper can be an automatic
TWIN = {"Peugeot": "Citroën", "MAN": "Volkswagen"}
OLD = 2020                                 # engines dropped in 2019 still turn up in campers registered this year

# make, power in hp, gearbox (A, M or AM), first and last year of registration, only the small van
_ENGINES = [
    ("Fiat", (120, 140, 160, 180), "AM", 0, 9999, 0), ("Fiat", (177, 178), "AM", 0, 2022, 0), ("Fiat", (130, 150), "AM", 0, OLD, 0),
    *((m, p, g, a, b, s) for m in ("Citroën", "Peugeot") for p, g, a, b, s in (
        ((120, 140, 165), "M", 0, 9999, 0), ((140, 180), "AM", AT8_YEAR, 9999, 0), ((110, 130, 163), "M", 0, OLD, 0),
        ((102, 120, 122, 144, 150), "AM", 0, 9999, 1), ((177, 180), "A", 0, 9999, 1))),
    ("Opel", (120, 140, 165), "M", 2021, 9999, 0), ("Opel", (140, 180), "AM", AT8_YEAR, 9999, 0), ("Opel", (130, 135, 145, 150, 163, 165, 170, 180), "AM", 0, 2022, 0),
    ("Opel", (102, 110, 120, 122, 144, 150, 177, 180), "AM", 0, 9999, 1),
    ("Toyota", (120, 140, 180), "AM", 2024, 9999, 0), ("Toyota", (102, 110, 120, 122, 144, 150, 177, 180), "AM", 0, 9999, 1),
    ("Ford", (105, 110, 130, 136, 155, 170, 185), "AM", 0, 9999, 0), ("Ford", (165,), "A", 0, 9999, 0), ("Ford", (150, 160, 232), "AM", 0, 9999, 1),
    ("Mercedes", (114, 116, 136, 143, 150, 160, 163, 170, 177, 190, 211, 239), "AM", 0, 9999, 0),
    *((m, (102, 110, 122, 140, 150, 160, 163, 177, 204), "AM", 0, 9999, 0) for m in ("Volkswagen", "MAN")),
    *((m, (105, 110, 120, 130, 135, 145, 150, 163, 165, 170, 180), "AM", 0, 9999, 0) for m in ("Renault", "Nissan")),
    ("Iveco", (116, 136, 156, 160, 175, 177, 180, 207, 210), "AM", 0, 9999, 0),
]
_KNOWN = {e[0] for e in _ENGINES}
# What adverts make of a power in kW: 103 kW is 140.0 hp, 96 kW 130.5, 121 kW 164.5, 132 kW 179.5.
_ROUNDED = {101: 102, 109: 110, 111: 110, 119: 120, 121: 120, 129: 130, 131: 130, 139: 140, 141: 140, 145: 144, 149: 150, 151: 150,
            159: 160, 161: 160, 164: 165, 166: 165, 169: 170, 171: 170, 176: 177, 179: 180, 181: 180, 184: 185, 186: 185, 189: 190, 191: 190}


def _rx(pattern):
    return re.compile(pattern)


# Engine names and systems that only some makes use.
_WORDS = [(_rx(p), frozenset(makes)) for p, makes in (
    (r"\bu-?connect\b", {"Fiat"}),
    (r"(?<![a-z])blue ?-?hdi\b|(?<![a-z])e?-?hdi\b", STELLANTIS),
    (r"(?<![a-z])eco ?-?blue\b|(?<![a-z])tdci\b", {"Ford"}),
    (r"(?<![a-z])dci\b", {"Renault", "Nissan", "Opel"}),
    (r"(?<![a-z])(?:bi)?tdi\b|\b4 ?-?motion\b", {"Volkswagen", "MAN"}),
    (r"(?<![a-z])cdi\b|\b4 ?-?matic\b|\bmbux\b|\b[79] ?g-?tronic\b", {"Mercedes"}),
)]
_MULTIJET = _rx(r"\bmulti ?-?jet\w*|(?<![a-z])m-?jet\d?\b|(?<![a-z])mjt\b")
_ENGINE_TAIL = r"(?= ?-?(?:l\b(?! ?(?:tank|wasser|water))|ltr|liter motor|litre|multi|m-?jet|mjt|mj\b|e?-?hdi|blue|jtd|diesel|turbo|d\b|td|1[2-8]\d\b|[/-] ?1[2-8]\d\b))"
_LITRES = _rx(r"(?<![\d.,])(2[.,][0-35])(?:00)?" + _ENGINE_TAIL)
_CC = _rx(r"(?<![\d.,])(1[.]?9[59]\d|1[.]?968|2[.]?1[4789]\d|2[.]?287|2[.]?29[89]) ?(?:cc|ccm|cm ?(?:3|cub))\b")
_GEARS = _rx(r"\b(6|8|9)[ -]{0,3}(?:gang|gange|traps|trap|speed|stufen|versnelling\w*)\b(?! ?-?(?:schalt|manuel|hand))")
_AT9 = _rx(r"\bat ?-?9g?\b")
_POWER = _rx(r"(?<![\d.,])(\d{2,3}) ?-?(ps|pk|hp|cv|ch|pferdestarken|kw)\b(?! ?/? ?(?:h\b|std|heiz|kachel|verwarm|lade|laad))")
_AUTO = _rx(r"(?<!klima)(?<!klima-)\b(?:automaa?t(?:ik|ic|ique|isch)?(?:getriebe)?|automaatbak)\b")
_AWD = _rx(r"\b4 ?x ?4\b|\ballrad\w*|\bawd\b|\b4 ?wd\b|\bvierwielaandrijving")


def _fold(text):
    s = unicodedata.normalize("NFKD", str(text or "").replace("³", " cub"))
    s = "".join(c for c in s if not unicodedata.combining(c)).lower()
    return re.sub(r"\s+", " ", s.replace("\u2013", "-").replace("\u2014", "-"))


def _powers(text):
    """Engine powers named in the text, in hp. '103 kW / 140 PS' is one power."""
    found = set()
    for m in _POWER.finditer(text):
        n = int(m[1])
        hp = round(n * 1.35962) if m[2] == "kw" else n
        if 95 <= hp <= 260:
            hp = _ROUNDED.get(hp, hp)
            found.add(hp)
    return found


def _power(head, text, field):
    """The one power of this vehicle, or None. The title beats the site's field, which beats the description."""
    field = _ROUNDED.get(field, field) if isinstance(field, int) and field > 60 else None
    for found in (_powers(head), {field} if field else set(), _powers(text)):
        if field in found:
            return field
        if found:
            return found.pop() if len(found) == 1 else None
    return None


def _gearbox(head, text, gear):
    g = _fold(gear)
    if g.startswith(("auto", "semi")):
        return "A"
    if g:
        return "M"
    return "A" if _AUTO.search(head) else ""


def _by_power(power, gearbox, year, length_cm):
    """Makes with such an engine. Unknown gearbox, year or length keeps every make that could fit."""
    return {make for make, powers, gears, first, last, small in _ENGINES
            if power in powers and (not gearbox or gearbox in gears) and (not year or first <= year <= last)
            and not (small and length_cm and length_cm > SMALL_CM)}


def _by_words(text, year, length_cm=None):
    """One set of fitting makes for every engine name, displacement and gearbox the text states."""
    sets = [makes for rx, makes in _WORDS if rx.search(text)]
    if _MULTIJET.search(text):      # since the makes share one engine, sellers use Fiat's name for it in a Jumper or Boxer too
        sets.append({"Fiat"} if year and year < AT8_YEAR else STELLANTIS | {"Fiat"})
    litres = {m[1].replace(",", ".") for m in _LITRES.finditer(text)}
    if len(litres) == 1:
        size = litres.pop()
        if size == "2.3":
            sets.append({"Fiat", "Renault", "Nissan", "Opel", "Iveco"})
        elif size == "2.2":
            sets.append((STELLANTIS if year and year <= OLD else STELLANTIS | {"Fiat"}) | {"Mercedes"})
        elif size == "2.0":
            sets.append(_KNOWN - {"Fiat"} - (STELLANTIS if (length_cm or 0) > SMALL_CM and year != OLD else set()))
    sizes = {int(m[1].replace(".", "")) for m in _CC.finditer(text)}
    if len(sizes) == 1:
        size = sizes.pop()
        sets.append({2287: {"Fiat", "Iveco"}, 1968: {"Volkswagen", "MAN"}, 1950: {"Mercedes"}, 2143: {"Mercedes"}, 2179: STELLANTIS | {"Ford"}, 1995: {"Ford"}, 1996: {"Ford", "Renault"},
                     2298: {"Renault", "Nissan", "Opel", "Iveco"}, 2299: {"Renault", "Nissan", "Opel"}}.get(size, _KNOWN))
    gears = {m[1] for m in _GEARS.finditer(text)} | ({"9"} if _AT9.search(text) else set())
    if gears == {"9"}:
        sets.append({"Fiat", "Mercedes"} | ({"Renault", "Nissan"} if not year or year >= 2024 else set()))
    elif gears == {"8"} and year and year < 2024:
        sets.append(_KNOWN - {"Fiat"})
    return sets


def fitting(title_and_version, description="", year=None, power_hp=None, gear="", fuel="", length_cm=None):
    """The makes whose vans match the evidence, whatever the camper model: a set, or None when nothing was said or it is contradictory."""
    if fuel and not _fold(fuel).startswith("diesel"):
        return None
    head, text = _fold(title_and_version), _fold(description)
    gearbox = _gearbox(head, text, gear)
    power = _power(head, text, power_hp)
    sets = _by_words(f"{head} | {text}", year, length_cm)
    if power and power != 150:      # nearly every make has a small van with 150 hp
        by_power = _by_power(power, gearbox, year, length_cm)
        if power == 165 and _AWD.search(head):
            by_power.add("Ford")    # the manual 165 hp Transit has four-wheel drive
        if by_power:
            sets.append(by_power)
    elif not power and gearbox == "A" and year and year < AT8_YEAR and (length_cm or 0) > SMALL_CM:
        sets.append(_KNOWN - PSA)
    if not sets:
        return None
    return set.intersection(*map(set, sets)) or None


def candidates(title_and_version, description, year, power_hp, gear, fuel, length_cm, maybe):
    """`maybe` without the makes the evidence rules out. Unchanged when there is no evidence, or none of them fits it."""
    fits = fitting(title_and_version, description, year, power_hp, gear, fuel, length_cm)
    if fits is None:
        return list(maybe)
    if not maybe:
        words = _by_words(_fold(f"{title_and_version} | {description}"), year, length_cm)
        return sorted(fits) if words and len(fits) == 1 else []
    left = [m for m in maybe if m in fits or m not in _KNOWN]
    if left and "Ford" in fits and "Ford" not in maybe and _AWD.search(_fold(title_and_version)):
        return list(maybe)          # only Ford builds such a four-wheel drive itself: the list may be incomplete
    if left and len(left) < len(maybe):
        left += [TWIN[m] for m in left if TWIN.get(m) in fits and TWIN[m] not in left]
    return left or list(maybe)
