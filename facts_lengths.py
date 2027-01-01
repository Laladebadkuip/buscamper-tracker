"""Camper lengths by model name, read from docs/model-lengths.json. Used by facts.py, which passes folded text (lower case, no accents)."""
import json
import re
import unicodedata
from pathlib import Path

FILE = Path(__file__).resolve().parent / "docs" / "model-lengths.json"
_NAMES = {"C.I.": "CI", "Karmann-Mobil": "Karmann", "Ahorn Camp": "Ahorn"}      # names in the file -> names in facts.py
_SAME_VAN = ({"Fiat", "Citroën", "Peugeot", "Opel"}, {"Volkswagen", "MAN"})      # the same van under other badges
_MAKES = {"fiat": "Fiat", "citroen": "Citroën", "peugeot": "Peugeot", "opel": "Opel", "ford": "Ford", "mercedes": "Mercedes", "vw": "Volkswagen",
          "volkswagen": "Volkswagen", "man": "MAN", "renault": "Renault", "toyota": "Toyota"}
# Seen on sellers' own pages (several adverts, or the site's length field), not in the file.
_EXTRA = [("Mega Mobil", ["Revolution 640", "Mega Mobil 640"], 636, "Fiat"), ("Tourne", ["Mobil 640", "Tourne 640"], 636, "Citroën"),
          ("Pilote", ["Atlas Trail A 603 G", "Atlas A 603"], 598, "Ford"), ("Dreamer", ["D42"], 541, "Fiat"), ("Giottiline", ["Giottivan Rapido 60T"], 599, "Fiat")]


def _fold(text):
    return "".join(c for c in unicodedata.normalize("NFKD", str(text)) if not unicodedata.combining(c)).lower()


def _pattern(name):
    """'V594 S' also matches 'V594S' and 'V 594 S', on word boundaries."""
    parts = re.findall(r"\d+(?:[.,]\d+)?|[a-z]+|[^\sa-z\d-]", _fold(name))
    return r"(?<![a-z0-9])" + r"[ -]?".join(re.escape(p).replace(r"\.", "[.,]") for p in parts) + r"(?![a-z0-9]|[.,]\d)"


def _makes(base):
    found = {make for word, make in _MAKES.items() if re.search(rf"\b{word}\b", _fold(base))}
    if re.search(r"jumpy|space ?tourer|proace", _fold(base)):
        return found | {"Citroën", "Peugeot", "Opel", "Toyota", "Fiat"}
    for group in _SAME_VAN:
        if found & group:
            found = found | group
    return found


def _load():
    entries, ambiguous = [], set()
    for x in json.loads(FILE.read_text(encoding="utf-8")):
        if "ambiguous" in x:
            ambiguous |= {_fold(name) for name in x["ambiguous"]}
        else:
            names = {re.sub(r" ?\(.*?\)", "", n).strip() for n in (x["model"], *x["aliases"])}
            entries.append((_NAMES.get(x["converter"], x["converter"]), names, x["length_cm"], _makes(x.get("base") or "")))
    entries += [(c, set(names), cm, _makes(base)) for c, names, cm, base in _EXTRA]
    table, numbers, letters = {}, {}, {}
    for converter, names, cm, makes in entries:
        for name in names:
            base_van = re.fullmatch(r"(Ducato|Jumper|Boxer|Transit|Sprinter|Crafter|Master) L(\d)", name)
            if base_van:
                letters.setdefault(base_van[1], {})[int(base_van[2])] = cm
            if len(name) > 1 and not name.isdigit():
                table.setdefault(converter, {}).setdefault(_fold(name), []).append((cm, makes))
            # 'CaraTour ... 550' when words stand between line and number
            m = re.match(r"([^\d]{4,}?)[ -]*(\d{3})\b", _fold(name))
            if m:
                line = m[1].strip(" -").removeprefix(_fold(converter)).strip(" -")
                line = re.sub(r" (?:ford|mercedes|4x4|c)$", "", line)
                if len(line) >= 4:
                    numbers.setdefault(converter, {}).setdefault((line, m[2]), []).append((cm, makes))
    compiled = {c: [(re.compile(_pattern(n)), None if n in ambiguous else v, n) for n, v in sorted(names.items(), key=lambda i: -len(i[0]))]
                for c, names in table.items()}
    loose = {c: [(re.compile(_pattern(line)), re.compile(rf"(?<![\d.,€])(?<![a-uw-z]){n}(?!\d|[.,]\d| ?(?:km|cm|mm|eur|€|ps|pk|kw|kg|,-|w\b|ah\b))"), v)
                 for (line, n), v in sorted(rows.items(), key=lambda i: -len(i[0][0]))] for c, rows in numbers.items()}
    return compiled, loose, letters


_TABLE, _LOOSE, BASE_VANS = _load()


def _pick(options, make):
    """The length when every version that fits the van make has (nearly) the same one."""
    fits = [cm for cm, makes in options if not make or not makes or make in makes]
    return fits[0] if fits and max(fits) - min(fits) <= 2 else None


def by_name(converter, text, make):
    """(known, cm). known: the table has this model; cm None: the name leaves a choice, or doesn't exist on this van."""
    for rx, options, _ in _TABLE.get(converter, ()):
        if rx.search(text):
            return True, _pick(options, make) if options else None
    for line, number, _ in _LOOSE.get(converter, ()):
        if line.search(text) and number.search(text):
            options = [o for l, n, v in _LOOSE[converter] if l.pattern == line.pattern and n.search(text) for o in v]
            return True, _pick(options, make)
    return False, None
