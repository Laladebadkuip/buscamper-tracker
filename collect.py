"""Reads the sites when a refresh is due and writes state.json for the dashboard. See docs/contract.md.

    python collect.py --data data                     # refresh if it is due
    python collect.py --data data --now               # refresh now, as an ordinary run
    python collect.py --data data --force             # refresh now, all pages
    python collect.py --data data --force --limit-pages 1 --no-details    # quick try-out
"""
import argparse
import hashlib
import json
import os
import queue
import statistics
import sys
import threading
import time
import traceback
from pathlib import Path

from grouping import assign_groups, share_vans
from sources import base
from store import Store, dump, mask, mask_fields, merge

INTERVALS = {"15min": 900, "hour": 3600, "day": 86400, "manual": None}
COUNTRIES = ("NL", "DE", "BE")
DAY = 86400
DAILY = DAY - 1800          # some slack, or a daily job would creep forward with every late start
# A source module may set its own QUICK_PAGES and DEEP_PAGES.
QUICK_PAGES = 4             # an ordinary run reads the newest adverts
DEEP_PAGES = 100            # once a day every site is read to the end
DEEP_RETRY = 6 * 3600       # after a failed deep scan
STALE_AFTER = 2 * DAY       # unseen this long, and missed by deep scans, when no scan was complete
GHOST_AFTER = 14 * DAY      # adverts of a site that is no longer in sources/
VISIBLE = 30 * DAY          # inactive adverts stay on the dashboard this long
MANY = 5                    # an empty result after this many adverts is a fault of the site, not a sale
# Together well within the 25 minutes of .github/workflows/collect.yml.
SEARCH_TIME = 12 * 60
DUMMY_PRICE = 2000           # a buscamper from 2020 never costs less: the seller typed 1 euro or sells a part
PART_PRICE = 7500            # from DUMMY_PRICE up to this it is an accessory or a part
OLD_PRICE = 15000            # below this an advert without a build year is an old van
DETAILS_TIME = 6 * 60
DETAILS_PER_SITE = 40
DETAILS_TRIES = 3


# ---------------------------------------------------------------- config.json

def number(low, high, optional=True):
    def check(v):
        if v is None and optional:
            return None
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not low <= v <= high or v != int(v):
            raise ValueError(f"moet een heel getal van {low} tot {high} zijn")
        return int(v)
    return check


def flag(v):
    if not isinstance(v, bool):
        raise ValueError("moet true of false zijn")
    return v


def texts(allowed=None, most=100, longest=60, required=False):
    def check(v):
        v = [] if v is None else v
        if not isinstance(v, list) or len(v) > most:
            raise ValueError(f"moet een lijst met hoogstens {most} waarden zijn")
        if any(not isinstance(x, str) or not x.strip() or len(x) > longest or allowed and x not in allowed for x in v):
            raise ValueError("bevat een onbekende waarde")
        if required and not v:
            raise ValueError("mag niet leeg zijn")
        return list(dict.fromkeys(v))
    return check


def van_brands(v):
    """"Fiat" or "Fiat > Hymer". The first version started with Fiat and Hymer as two loose brands."""
    v = texts()(v)
    return ["Fiat"] if sorted(v) == ["Fiat", "Hymer"] else v


def choice(allowed):
    def check(v):
        if not isinstance(v, str) or v not in allowed:
            raise ValueError("bevat een onbekende waarde")
        return v
    return check


def corrections(v):
    """{"<id>": {"length_cm": 541, ...}}"""
    def simple(x):
        return x is None or isinstance(x, (bool, int, float)) or isinstance(x, str) and len(x) <= 200
    if not isinstance(v, dict) or len(v) > 5000:
        raise ValueError("is ongeldig")
    for id, fields in v.items():
        if len(id) > 200 or not isinstance(fields, dict) or len(fields) > 40:
            raise ValueError("is ongeldig")
        if any(len(k) > 40 or not simple(x) for k, x in fields.items()):
            raise ValueError("bevat een ongeldige waarde")
        number(300, 1200)(fields.get("length_cm"))
    return v


LIMITS = {
    "year_from": (2020, number(1950, 2100, optional=False)),
    "price_to": (100000, number(1000, 2_000_000, optional=False)),
    "countries": (list(COUNTRIES), texts(COUNTRIES, required=True)),
}
_year, _price, _length, _few = number(1950, 2100), number(0, 2_000_000), number(300, 1200), number(1, 12)
FILTERS = {
    "year_from": (2022, _year), "year_to": (None, _year), "length_from": (530, _length), "length_to": (550, _length),
    "km_to": (75000, number(0, 2_000_000)), "price_from": (None, _price), "price_to": (100000, _price),
    "brands": (["Fiat"], van_brands), "countries": ([], texts(COUNTRIES)), "sources": ([], texts()),
    "roof": ([], texts(("hefdak", "hoogdak", "hoogdak_hefdak", "standaard"))),
    "gear": ([], texts(("automaat", "handgeschakeld"))),
    "toilet": (False, flag), "shower": (False, flag), "heating": (False, flag), "solar": (False, flag),
    "beds_from": (None, _few), "seats_from": (None, _few), "hide_unknown": (False, flag),
}
CONFIG = {
    "interval": ("hour", choice(INTERVALS)), "limits": ({}, LIMITS), "defaults": ({}, FILTERS),
    "favorites": ([], texts(most=5000, longest=200)), "pins": ([], texts(most=5000, longest=200)),
    "edits": ({}, corrections), "alerts": (True, flag),
}


def clean_config(raw, strict=True, fields=CONFIG, path=""):
    """A complete, valid config. Strict raises ValueError (Dutch) on a wrong value, otherwise its default is used."""
    if not isinstance(raw, dict):
        if strict:
            raise ValueError(f"{path.rstrip('.') or 'Instellingen'}: moet een object zijn")
        raw = {}
    out = {}
    for name, (default, check) in fields.items():
        if isinstance(check, dict):
            out[name] = clean_config(raw.get(name, {}), strict, check, f"{path}{name}.")
            continue
        try:
            out[name] = check(raw.get(name, default)) if name in raw else check(json.loads(json.dumps(default)))
        except (ValueError, OverflowError) as e:
            if strict:
                raise ValueError(f"{path}{name} {e}") from e
            print(f"config.json: {path}{name} {e}; using the default")
            out[name] = json.loads(json.dumps(default))
    return out


def load_config(data_dir):
    """Never fails on a damaged file and never overwrites it; only a missing file is created."""
    path = Path(data_dir) / "config.json"
    try:
        raw = json.loads(path.read_text("utf-8-sig"))
    except FileNotFoundError:
        cfg = clean_config({})
        write_json(path, cfg, indent=2)
        return cfg
    except ValueError as e:
        print(f"config.json is not readable ({e}); using the defaults")
        raw = {}
    return clean_config(raw, strict=False)


def write_json(path, obj, indent=None):
    """Atomic: a reader sees the old or the new file, never half of one."""
    path = Path(path)
    tmp = path.with_name(f"{path.name}.{os.getpid()}-{threading.get_ident()}.tmp")
    try:
        tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=indent, separators=None if indent else (",", ":")), "utf-8")
        for attempt in range(20):
            try:
                os.replace(tmp, path)
                return
            except PermissionError:     # Windows: someone is reading the file right now
                if attempt == 19:
                    raise
                time.sleep(.05)
    finally:
        tmp.unlink(missing_ok=True)


# ---------------------------------------------------------------- schedule

def refresh_due(cfg, store, now):
    """Fixed hour and quarter slots, so a late start does not shift later scans."""
    seconds = INTERVALS[cfg["interval"]]
    if seconds is None:
        return False
    last, good = store.get("last_attempt", 0), store.get("last_refresh") or 0
    if not last or last > now or store.get("limits") != cfg["limits"]:
        return True
    if good < last:             # every site failed: try again in the next hour
        seconds = min(seconds, 3600)
    return now - last >= DAILY if seconds == DAY else now // seconds > last // seconds


# ---------------------------------------------------------------- reading the sites

def in_parallel(jobs, seconds):
    """Run {key: function}, one thread each. Yields (key, result, error) as each one finishes.
    Jobs that are not finished in time get a FetchError; their threads are left behind."""
    done = queue.Queue()

    def work(key, job):
        try:
            done.put((key, job(), None))
        except Exception as e:
            if not isinstance(e, base.FetchError):
                traceback.print_exc()
            done.put((key, None, e))
    end, waiting = time.monotonic() + seconds, set(jobs)
    for item in jobs.items():
        threading.Thread(target=work, args=item, daemon=True).start()
    while waiting:
        try:
            key, result, error = done.get(timeout=max(.001, end - time.monotonic()))
        except queue.Empty:
            break
        waiting.discard(key)
        yield key, result, error
    for key in sorted(waiting):
        yield key, None, base.FetchError("Niet op tijd klaar met lezen")


def within(item, limits):
    """An unknown year, price or country passes. Country "XX" is a known one outside our list and does not."""
    return ((not item.get("year") or item["year"] >= limits["year_from"])
            and (not item.get("price") or item["price"] <= limits["price_to"])
            and (not item.get("country") or item["country"] in limits["countries"]))


def on_van(item, choice):
    """Whether an advert belongs to one choice in the brand filter. Same rules as onVan() in static/filters.js."""
    base, _, converter = (x.strip().casefold() for x in choice.partition(">"))
    mine = (item.get("converter") or "").casefold()
    if converter and (mine if converter == "-" else mine != converter):
        return False
    maybe = [b.casefold() for b in ([item["base"]] if item.get("base") else item.get("base_maybe") or [])]
    if base == "onbekend":
        return len(maybe) != 1
    brands = [b.casefold() for b in item.get("brands") or []]
    return maybe == [base] or not converter and base in brands


def fits(item, filters):
    """Python version of matches() in static/filters.js, only used to read the most interesting adverts first."""
    f = filters
    for field, low, high in (("year", "year_from", "year_to"), ("length_cm", "length_from", "length_to"),
                             ("mileage", None, "km_to"), ("price", "price_from", "price_to"),
                             ("beds", "beds_from", None), ("seats", "seats_from", None)):
        v = item.get(field)
        if v is not None and (low and f[low] is not None and v < f[low] or high and f[high] is not None and v > f[high]):
            return False
    if f["brands"] and not any(on_van(item, choice) for choice in f["brands"]):
        return False
    if any(f[k] and item.get(field) and item[field] not in f[k]
           for k, field in (("countries", "country"), ("sources", "source"), ("roof", "roof"), ("gear", "gear"))):
        return False
    return not any(f[k] and item.get(k) == 0 for k in ("toilet", "shower", "heating", "solar"))


def is_link(value):
    return isinstance(value, str) and value.startswith(("https://", "http://"))


class Collector:
    def __init__(self, store, cfg, sources, facts, now):
        self.store, self.cfg, self.sources, self.facts, self.now = store, cfg, sources, facts, now
        self.readable = set()       # sites that answered during this run

    def keep(self, item):
        return bool(self.facts.is_buscamper(item)) and within(item, self.cfg["limits"])

    def enrich(self, raw, details):
        item = self.facts.enrich(merge(raw, details))
        if item.get("price") and item["price"] < DUMMY_PRICE:
            item["price"] = None
        return item, self.keep(item) and not self.too_cheap(raw, item)

    @staticmethod
    def too_cheap(raw, item):
        price = raw.get("price") or 0
        return DUMMY_PRICE <= price < PART_PRICE or (not item.get("year") and 0 < price < OLD_PRICE)

    def recheck(self):
        """Apply changed limits and, when facts.py changed, the new rules to every stored advert."""
        version = facts_version(self.facts)
        changed = self.store.get("facts_version") != version
        for r in self.store.rows():
            try:
                if changed:
                    item, kept = self.enrich(json.loads(r["raw"]), json.loads(r["details"]))
                    self.store.set_facts(r["id"], item, kept, self.now)
                elif (kept := self.keep(item := json.loads(r["facts"])) and not self.too_cheap(json.loads(r["raw"]), item)) != bool(r["kept"]):
                    self.store.con.execute("UPDATE listings SET kept=? WHERE id=?", (int(kept), r["id"]))
            except Exception:
                traceback.print_exc()       # one odd advert keeps its old facts
        self.store.set("facts_version", version)
        self.store.commit()

    # ------------------------------------------------------------ search

    def scan(self, force=False, limit_pages=None):
        """Search every site and save each result as it arrives. True when at least one site could be read."""
        limits, jobs, deep = self.cfg["limits"], {}, set()
        states = self.store.sources()
        for key, mod in self.sources.items():
            if getattr(mod, "BLOCKED", None):
                self.store.set_source(key, state="blocked", message=mod.BLOCKED)
                continue
            if not set(mod.COUNTRIES) & set(limits["countries"]):
                self.store.set_source(key, state="off", message="Niet nodig voor de gekozen landen")
                continue
            s = states.get(key) or {}
            # Until the first deep scan succeeds every run is deep, or old stock would show up later as new.
            if not limit_pages and (force or not s.get("deep_ok") or self.now - s["deep_ok"] >= DAILY
                                    and self.now - (s.get("deep_try") or 0) >= DEEP_RETRY):
                deep.add(key)
                self.store.set_source(key, deep_try=self.now)
            pages = limit_pages or (getattr(mod, "DEEP_PAGES", DEEP_PAGES) if key in deep
                                    else getattr(mod, "QUICK_PAGES", QUICK_PAGES))
            jobs[key] = lambda mod=mod, pages=pages, copy=json.loads(json.dumps(limits)): mod.search(copy, pages)
        self.store.commit()
        good = False
        for key, result, error in in_parallel(jobs, SEARCH_TIME):
            if error is None:
                error = self.store_result(key, result, key in deep, (states.get(key) or {}).get("deep_ok"))
            if error is None:
                good = True
                self.readable.add(key)
                count = self.store.count(key)
                if self.store.sources()[key]["deep_ok"]:
                    state, message = ("ok", "") if count else ("empty", "Geen passende buscampers gevonden")
                else:
                    state, message = "waiting", "Nog niet helemaal gelezen"
                self.store.set_source(key, state=state, message=message, last_run=self.now)
                print(f"{key}: {len(result.listings)} read, {count} for sale{'' if result.complete else ' (not all pages)'}")
            else:
                state = "blocked" if isinstance(error, base.BlockedError) else "broken"
                message = str(error) if isinstance(error, base.FetchError) else f"Onverwachte fout ({type(error).__name__})"
                self.store.set_source(key, state=state, message=message, last_run=self.now)
                print(f"{key}: {state}: {message}")
            self.store.commit()
        for (key,) in self.store.con.execute("SELECT DISTINCT source FROM listings").fetchall():
            if key not in self.sources:
                self.store.retire(key, self.now - GHOST_AFTER)
        return good

    def store_result(self, key, result, deep, last_deep):
        before, read, failed = self.store.count(key), len(result.listings), 0
        name = self.sources[key].NAME
        if not read and before >= MANY:
            return base.LayoutError(f"{name} gaf ineens geen resultaten")
        for raw in result.listings:
            try:
                self.store_listing(key, raw)
            except Exception:
                failed += 1
                if failed == 1:
                    traceback.print_exc()
        if failed * 2 > read:
            return base.LayoutError(f"{name}: advertenties niet leesbaar")
        # A sudden big drop, or adverts we could not read, are no proof that the rest was sold.
        trusted = not failed and (before < MANY or read * 5 >= before)
        if result.complete and trusted:
            self.store.retire(key, self.now)
        elif deep and last_deep:
            # Missed by this deep scan and by the one before. Shallow scans never see old adverts, so they prove nothing.
            self.store.retire(key, min(self.now - STALE_AFTER, last_deep))
        if (trusted or not last_deep) and (deep or result.complete):
            self.store.set_source(key, deep_ok=self.now)
        return None

    def store_listing(self, key, raw):
        raw = mask_fields(raw)
        if not raw["id"].startswith(key + ":") or not is_link(raw["url"]):
            raise ValueError(f"Invalid advert {raw['id']!r}")
        if not is_link(raw.get("image")):
            raw["image"] = None
        row = self.store.row(raw["id"])
        if row:
            old = json.loads(row["raw"])
            if old["title"] == raw["title"]:        # a field that is missing this time has not changed
                raw.update({k: v for k, v in old.items() if k != "price" and raw.get(k) in (None, "")})
            raw["listed_at"] = old.get("listed_at") or raw.get("listed_at")
        item, kept = self.enrich(raw, json.loads(row["details"]) if row else {})
        if row or kept:
            self.store.save(raw, item, kept, self.now)

    # ------------------------------------------------------------ advert pages

    def read_details(self):
        """Read new adverts of every site. First the ones that may fit the starting filters but leave something out."""
        todo = {}
        for r in self.store.rows("active=1 AND kept=1 AND details_read=0 AND details_tries<?", (DETAILS_TRIES,)):
            mod = self.sources.get(r["source"])
            if not hasattr(mod, "details") or r["source"] not in self.readable:
                continue
            item = json.loads(r["facts"])
            unclear = any(item.get(k) in (None, "") for k in ("year", "mileage", "length_cm", "country"))
            unsure = not item.get("base") and len(item.get("base_maybe") or []) != 1     # the page often names the van
            unclear |= unsure
            fit = fits(item, {**self.cfg["defaults"], "brands": []} if unsure else self.cfg["defaults"])
            rank = 0 if fit and unclear else 1 if fit else 2 if item.get("length_cm") is None else 3
            todo.setdefault(r["source"], []).append((rank, r["details_tries"], -r["first_seen"], r["id"], r["raw"]))
        end = time.monotonic() + DETAILS_TIME

        def work(key, adverts, out):
            failures = 0
            for i, (*_, id, raw) in enumerate(adverts):
                if i:
                    base.pause(getattr(self.sources[key], "DETAIL_PAUSE", 1.5))
                if time.monotonic() >= end or failures >= 3:
                    return
                try:
                    found = mask_fields(self.sources[key].details(json.loads(raw)) or {})
                    dump(found)         # must be storable
                    out.append((id, found))
                    failures = 0
                except base.BlockedError as e:
                    print(f"{key}: advert pages refused: {e}")
                    return
                except Exception as e:
                    print(f"{key}: {id} not read: {type(e).__name__}: {e}")
                    out.append((id, None))
                    failures += 1
        read = {key: [] for key in todo}
        jobs = {key: lambda key=key, adverts=sorted(adverts)[:getattr(self.sources[key], "DETAIL_PAGES", DETAILS_PER_SITE)]: work(key, adverts, read[key])
                for key, adverts in todo.items()}
        for key, *_ in in_parallel(jobs, DETAILS_TIME + 30):
            for id, details in list(read[key]):
                self.store_details(id, details)
            self.store.commit()
            print(f"{key}: {len(read[key])} advert pages opened")

    def store_details(self, id, details):
        if details is not None:
            try:
                item, kept = self.enrich(json.loads(self.store.row(id)["raw"]), details)
                self.store.con.execute("UPDATE listings SET details=?, details_read=1 WHERE id=?", (dump(details), id))
                self.store.set_facts(id, item, kept, self.now)
                return
            except Exception:
                traceback.print_exc()
        self.store.con.execute("UPDATE listings SET details_tries=details_tries+1 WHERE id=?", (id,))

    def add_stats(self):
        rows = [json.loads(r["facts"]).get("price") for r in self.store.rows("active=1 AND kept=1")]
        prices = [p for p in rows if p]
        if prices:
            self.store.add_stats(self.now, len(rows), round(statistics.median(prices)), min(prices), max(prices))


def facts_version(facts):
    """Changes when facts.py, a facts_*.py next to it or one of its data files changes."""
    path, digest = Path(getattr(facts, "__file__", None) or "-"), hashlib.sha256()
    files = [*sorted({path, *path.parent.glob("facts_*.py")}), *map(Path, getattr(facts, "DATA_FILES", ()))]
    for file in files if path.is_file() else ():
        digest.update(file.read_bytes().replace(b"\r\n", b"\n"))
    return digest.hexdigest()


# ---------------------------------------------------------------- state.json

def export(data_dir, store, cfg, sources, now):
    history, listings = store.price_history(), []
    for r in store.rows("kept=1"):
        item = mask_fields(json.loads(r["facts"]))
        prices = history.get(r["id"], [])
        item["excerpt"] = mask(" ".join((item.pop("description", "") or "").split()))[:240]
        item.update(first_seen=r["first_seen"], last_seen=r["last_seen"], active=r["active"],
                    first_price=prices[0]["price"] if prices else None,
                    previous_price=prices[-2]["price"] if len(prices) > 1 else None, price_history=prices)
        listings.append(item)
    share_vans(listings)
    listings = assign_groups(listings, lambda x: x["active"] or x["last_seen"] >= now - VISIBLE)
    states, described = store.sources(), []
    for key, mod in sources.items():
        s, blocked = states.get(key) or {}, getattr(mod, "BLOCKED", None)
        described.append({
            "key": key, "name": mod.NAME, "link": mod.LINK, "countries": list(mod.COUNTRIES), "notes": mod.NOTES,
            "state": "blocked" if blocked else s.get("state") or "waiting",
            "message": blocked or s.get("message") or "", "count": store.count(key), "last_run": s.get("last_run")})
    # Alerts call an advert new when previous generated < first_seen <= generated; run() takes care of the first half.
    generated = max(time.time(), now)
    store.set("generated", generated)
    write_json(Path(data_dir) / "state.json", {
        "generated": generated, "last_refresh": store.get("last_refresh"), "interval": cfg["interval"],
        "limits": cfg["limits"], "config": cfg, "sources": described, "stats": store.stats(), "listings": listings})


def daily_work_done():
    """Tells collect.yml that this is the moment to squash the history of the data branch."""
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as f:
            f.write("squash=true\n")


def load_modules():
    """Call this before starting threads: first imports in parallel can deadlock."""
    import facts
    import sources
    return sources.SOURCES, facts


def run(data_dir, *, now_please=False, force=False, limit_pages=None, details=True, sources=None, facts=None, now=None):
    """One check. Returns True when the sites were visited."""
    if sources is None or facts is None:
        sources, facts = load_modules()
    now = now or time.time()
    os.makedirs(data_dir, exist_ok=True)
    cfg = load_config(data_dir)
    with Store(Path(data_dir) / "tracker.db") as store:
        now = max(now, (store.get("generated") or 0) + .001)        # also when this computer's clock is behind
        collector = Collector(store, cfg, sources, facts, now)
        known = store.sources()
        new_site = any(key not in known for key, mod in sources.items() if not getattr(mod, "BLOCKED", None))
        due = force or now_please or new_site or refresh_due(cfg, store, now)
        for key, mod in sources.items():
            if getattr(mod, "BLOCKED", None):
                store.forget(key)
        collector.recheck()
        if due:
            good = collector.scan(force, limit_pages)
            store.set("last_attempt", now)
            store.set("limits", cfg["limits"])
            if good:
                store.set("last_refresh", now)
                store.commit()
                if details:
                    collector.read_details()
                stats = store.stats()
                if not limit_pages and (force or not stats or now - stats[-1]["ts"] >= DAILY):
                    collector.add_stats()
                    daily_work_done()
            else:
                print("No site could be read; the adverts stay as they were")
            store.clean_up(now)
            store.commit()
        else:
            print(f"Not due yet ({cfg['interval']})")
        # The dashboard may have saved settings while the sites were being read.
        export(data_dir, store, load_config(data_dir), sources, now)
    return due


def main(argv=None):
    ap = argparse.ArgumentParser(description="Collect campervan adverts")
    ap.add_argument("--data", default="data", help="folder for config.json, tracker.db and state.json")
    ap.add_argument("--now", action="store_true", help="refresh now, also when it is not due")
    ap.add_argument("--force", action="store_true", help="refresh now, all pages")
    ap.add_argument("--limit-pages", type=int, metavar="N", help="read at most N pages per site")
    ap.add_argument("--no-details", action="store_true", help="do not open advert pages")
    args = ap.parse_args(argv)
    if args.limit_pages is not None and args.limit_pages < 1:
        ap.error("--limit-pages must be at least 1")
    run(args.data, now_please=args.now, force=args.force, limit_pages=args.limit_pages, details=not args.no_details)
    return 0


if __name__ == "__main__":
    sys.exit(main())
