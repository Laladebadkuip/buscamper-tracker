"""Which vans a camper model is built on, from maker data and from adverts that state it. See docs/model-vans.json."""
import json
import re
from pathlib import Path

import facts_vans

_DOCS = Path(__file__).parent / "docs"
FILES = (_DOCS / "model-vans.json", _DOCS / "model-bases.json")
# {"converter", "model": pattern, "year_from", "year_to", "hp": [..], "bases": [..], "source"}; the first rule that fits counts.
_RULES = {}
for _r in json.loads(FILES[0].read_text("utf-8")):
    _RULES.setdefault(_r["converter"], []).append((re.compile(_r["model"], re.I), _r["year_from"] or 0, _r["year_to"] or 9999, _r["hp"], _r["bases"]))
# "Hymer|Yellowstone" -> ["Fiat"], counted from adverts.
_COUNTED = json.loads(FILES[1].read_text("utf-8"))
_VAN_NAMES = re.compile(r"\b(?:fiat|ducato|citro[eë]n|jumper|spacetourer|peugeot|boxer|traveller|ford|transit|tourneo|custom|mercedes(?:[- ]benz)?|sprinter|vito|v-klasse"
                        r"|volkswagen|vw|crafter|t6(?:\.1)?|renault|master|trafic|man tge|tge|opel|movano|zafira|toyota|proace)\b", re.I)
_YEARS = range(2020, 2028)
_NEW_KM = 500


def _by_rules(converter, text, years, power):
    """Every van the rules allow in any of these years, or None when they say nothing."""
    out, silent = [], False
    for year in years:
        bases = next((b for rx, first, last, hp, b in _RULES.get(converter, ())
                      if first <= year <= last and (not hp or power in hp) and rx.search(text)), None)
        silent |= bases is None
        out += [b for b in bases or () if b not in out]
    return None if silent or not out else out


def _by_count(converter, model):
    line = " ".join(re.sub(r"\b[A-Za-z]{0,2}\d{3}\w*\b", "", model).split())
    return next((list(_COUNTED[k]) for k in (f"{converter}|{model}", f"{converter}|{line}", converter) if k in _COUNTED), [])


def possible(raw, converter, model, gear, fuel, length_cm):
    """One van: almost certainly that one. Several: it can be any of them. Empty: no idea."""
    if not converter:
        return []
    text = " ".join(_VAN_NAMES.sub(" ", " | ".join(str(raw.get(k) or "") for k in ("title", "version", "model"))).split())
    year, power, km = raw.get("year"), raw.get("power_hp"), raw.get("mileage")
    years = [year] if year else _YEARS[-2:] if km is not None and km <= _NEW_KM else _YEARS
    maybe = _by_rules(converter, text, years, power) or _by_count(converter, model)
    engine = raw.get("engine_make")     # from Marktplaats and 2dehands: "other" is not one of these three
    if engine in maybe:
        return [engine]
    if engine == "other":
        maybe = [b for b in maybe if b not in ("Fiat", "Ford", "Mercedes")] or maybe
    head = f"{raw.get('title') or ''} {raw.get('version') or ''}"
    about = f"{raw.get('description') or ''} {raw['engine_cc']} ccm" if raw.get("engine_cc") else raw.get("description") or ""
    evidence = (head, about, year, power, raw.get("gear") or gear, fuel, length_cm)
    if len(maybe) != 1:
        return facts_vans.candidates(*evidence, maybe)
    fits = facts_vans.fitting(*evidence)
    # Model and engine disagree: leave it open.
    return maybe if fits is None or maybe[0] in fits else maybe + sorted(fits)
