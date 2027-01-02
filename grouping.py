"""Recognises the same van advertised on several sites. Conservative: a missed match is better than a wrong one."""
import re
import unicodedata

KM_TOLERANCE = .01
PRICE_TOLERANCE = .03
TWIN_PRICE = .06
LENGTH_TOLERANCE = 5        # cm: sites round 541 to 540
NEARLY_NEW = 200            # km: dealers often have several identical vans with delivery mileage
_LEGAL = re.compile(r"\b(?:b\s?v|n\s?v|bvba|srl|gmbh|co|kg|ohg|ug|ag|e\s?k|vof)\b")


def fold(text):
    text = unicodedata.normalize("NFKD", str(text or "")).lower()
    return " ".join(re.findall(r"[a-z0-9]+", "".join(c for c in text if not unicodedata.combining(c))))


def seller_name(text):
    name = fold(text)
    return " ".join(_LEGAL.sub(" ", name).split()) or name


def near(a, b, tolerance):
    return abs(a - b) <= tolerance * max(a, b)


def same_known(a, b, key, normal=fold):
    return bool(normal(a.get(key))) and normal(a.get(key)) == normal(b.get(key))


def differs(a, b, key, normal=fold):
    """True when both adverts state the value and the values disagree."""
    return bool(normal(a.get(key)) and normal(b.get(key))) and normal(a[key]) != normal(b[key])


def same_price(a, b):
    """Sites update a lowered price at different moments, so an earlier price of one may match the other."""
    def earlier(x):
        return [h["price"] for h in x.get("price_history") or []]
    return (near(a["price"], b["price"], PRICE_TOLERANCE)
            or any(near(p, b["price"], PRICE_TOLERANCE) for p in earlier(a))
            or any(near(p, a["price"], PRICE_TOLERANCE) for p in earlier(b)))


def same_vehicle(a, b):
    km_a, km_b = a.get("mileage"), b.get("mileage")
    # Without a mileage, year and price alone would join different vans.
    if km_a is None or km_b is None or not a.get("price") or not b.get("price"):
        return False
    if not a.get("year") or a["year"] != b.get("year") or not near(km_a, km_b, KM_TOLERANCE) or not same_price(a, b):
        return False
    if any(differs(a, b, k) for k in ("base", "converter", "country", "gear", "fuel")):
        return False
    if not same_known(a, b, "base") and not same_known(a, b, "converter"):
        return False
    if a.get("length_cm") and b.get("length_cm") and abs(a["length_cm"] - b["length_cm"]) > LENGTH_TOLERANCE:
        return False
    roofs = {a.get("roof") or "", b.get("roof") or ""}
    # "hoogdak_hefdak" agrees with an advert that names only one of the two.
    if "" not in roofs and len(roofs) > 1 and ("hoogdak_hefdak" not in roofs or "standaard" in roofs):
        return False

    same_dealer = same_known(a, b, "seller", seller_name) and same_known(a, b, "city") and a["price"] == b["price"]
    same_site = a.get("source") == b.get("source")
    if min(km_a, km_b) < NEARLY_NEW:
        unrounded = km_a == km_b and km_a >= 20 and km_a % 5 != 0
        if not unrounded and not same_dealer:
            return False
        if same_site and not unrounded and a.get("active", 1) and b.get("active", 1):
            return False        # two identical vans in stock at one dealer
    if same_site:
        exact = km_a == km_b and a["price"] == b["price"] and fold(a.get("title")) == fold(b.get("title"))
        if not exact or differs(a, b, "seller", seller_name) or differs(a, b, "city"):
            return False
        if km_a % 1000 == 0 and not (same_known(a, b, "seller", seller_name) or same_known(a, b, "city")):
            return False
    return True


def share_vans(listings):
    """The same camper on another site may name the van: same year, exact mileage and converter, about the same price."""
    known = {}
    def key(x):
        km = x.get("mileage")
        return (x["year"], km, fold(x["converter"])) if km and km > 300 and km % 1000 and x.get("year") and x.get("converter") else None
    for x in listings:
        if x.get("base") and key(x):
            known.setdefault(key(x), []).append(x)
    for x in listings:
        if x.get("base") or not key(x):
            continue
        vans = {y["base"] for y in known.get(key(x), ()) if y["source"] != x["source"]
                and (not x.get("price") or not y.get("price") or near(x["price"], y["price"], TWIN_PRICE))}
        if len(vans) == 1:
            x["base_maybe"] = list(vans)


def assign_groups(listings, shown=lambda item: True):
    """Returns the shown adverts with `group`: the id of the oldest shown advert of the same van.

    Adverts join in order of first_seen and must match every member, so a newer advert never changes an older group.
    When an older advert is no longer shown, the one that takes over inherits its first_seen: the van is not new."""
    by_year, out = {}, []
    for item in sorted(listings, key=lambda x: (x["first_seen"], x["id"])):
        groups = by_year.setdefault(item.get("year"), [])
        group = next((g for g in groups if all(same_vehicle(item, other) for other in g)), None)
        if group is None:
            group = []
            groups.append(group)
        group.append(item)
    for group in (g for groups in by_year.values() for g in groups):
        visible = [x for x in group if shown(x)]
        for item in visible:
            item["group"] = visible[0]["id"]
        if visible:
            visible[0]["first_seen"] = group[0]["first_seen"]
        out += visible
    return sorted(out, key=lambda x: (x["first_seen"], x["id"]))
