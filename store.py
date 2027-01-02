"""SQLite storage for the collector: adverts, prices, statistics and the state of every site."""
import json
import re
import sqlite3

KEEP_DAYS = 90          # forget adverts that were gone for this long
DAY = 86400
FIXED = ("id", "source", "url")
SOURCE_FIELDS = ("state", "message", "last_run", "deep_try", "deep_ok")


# ---------------------------------------------------------------- privacy: everything stored here becomes public

PHONE_MASK, EMAIL_MASK = "[telefoonnummer verborgen]", "[e-mailadres verborgen]"
_AT, _DOT = r"[\[({]\s*(?:at|ät|apenstaartje)\s*[\])}]", r"[\[({]\s*(?:dot|punt|punkt)\s*[\])}]"
_EMAIL = re.compile(rf"[\w.+-]{{1,64}}(?:@[\w-]+(?:\.[\w-]+)*"
                    rf"|\s*(?:@|{_AT})\s*[\w-]+(?:(?:\.|\s*{_DOT}\s*)[\w-]+)*(?:\.|\s*{_DOT}\s*)[a-z]{{2,}}\b)", re.I)
_BARE = re.compile(r"(?<![\d.,])(?:31 ?6|32 ?4\d|49 ?1[567])\d{7,9}(?![\d])")       # wa.me/31612345678
_SEP = r"[ \t\u00a0\u2009\u202f()/.\u2013-]{1,4}"
_START = re.compile(r"(?<!\d)(?<!\d[.,/-])\(?(?:\+\s?\(?[1-9]|00[ .-]?[1-9]|0(?=[ ./()\u2013-]{0,3}[1-9]))")
_RUN = re.compile(rf"\(?\+?\s?\(?\d+(?:{_SEP}\d+){{0,15}}")
_UNIT = re.compile(r"\s*(?:km|kilometer|pk|ps|hp|kw|kg|cm|mm|m|cc|l|liter|euro?|€|%|x|,-)(?![a-z])", re.I)
_YEAR = re.compile(r"(?:19|20)\d\d")


def _phone_end(text, start):
    """End of the phone number that starts here, or None. Dates, prices and mileages are left alone."""
    run = _RUN.match(text, start)
    if not run:
        return None
    groups = [(m[0], start + m.start(), start + m.end()) for m in re.finditer(r"\d+", run[0])]
    plus = "+" in text[start:groups[0][1]]
    words = [g for g, *_ in groups]
    joined = "".join(words)
    foreign = plus or joined.startswith("00")
    code = joined if plus else joined[2:] if foreign else ""
    if not foreign:
        gaps = [text[a[2]:b[1]] for a, b in zip(groups, groups[1:])]
        day = len(words[0]) == 2 and 1 <= int(words[0]) <= 31
        month = len(words) > 1 and len(words[1]) == 2 and 1 <= int(words[1]) <= 12
        date = (day and len(words) > 1 and int(words[0]) <= 12 and len(words[1]) == 4 and _YEAR.match(words[1])
                or day and month and len(words) > 2 and (
                    len(words[2]) == 4 and _YEAR.match(words[2])
                    or len(words[2]) == 2 and gaps[0] == gaps[1] and gaps[0] in "./-" and gaps[2:3] != gaps[:1])
                or day and len(words) > 2 and words[1] in ("00", "15", "30", "45") and gaps[0] == "." != gaps[1])  # 09.00 - 17.30
    best, digits = None, ""
    for i, (word, a, b) in enumerate(groups):
        digits += word
        rest = text[b:b + 12]
        if re.match(r"[.,]\d", rest) and not re.match(r"\.\d", rest) or _UNIT.match(rest):
            continue
        # "0348 123456 45.000 km" and "0348 123456 2022": the last part is not part of the number.
        if best and (_YEAR.fullmatch(word) or word[0] == "0" or re.match(r"\.\d{3}(?!\d)", rest) or len(word) == 1 and len(words[i - 1]) > 1):
            break
        if foreign:
            national = digits[2 if plus else 4:]
            national = national[1:] if national.startswith("0") else national
            low, high = {"31": (9, 9), "32": (8, 9), "49": (7, 11)}.get(code[:2], (7, 12))
        else:
            national = digits
            low, high = (10, 10) if digits.startswith("06") else (9, 12)
            if date and not (digits.startswith("06") and i == len(groups) - 1):
                continue
        if low <= len(national) <= high:
            best = b
        elif len(national) > high:
            break
    return best


def mask(text):
    """Hide phone numbers (Dutch, Belgian, German) and e-mail addresses."""
    if not isinstance(text, str) or not text:
        return text
    text = _EMAIL.sub(EMAIL_MASK, text)
    out, done, at = [], 0, 0
    while m := _START.search(text, at):
        end = _phone_end(text, m.start())
        if end is None:
            at = m.start() + 1
            continue
        out += [text[done:m.start()], PHONE_MASK]
        done = at = end
    return _BARE.sub(PHONE_MASK, "".join(out) + text[done:])


def mask_fields(item):
    return {k: mask(v) if k in ("title", "version", "description", "name", "seller", "model") else v for k, v in item.items()}


# ---------------------------------------------------------------- storage

def dump(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"))


def merge(raw, details):
    """The search result plus what the advert page added. The newest search result wins, except for the long text."""
    out = dict(raw)
    for key, value in details.items():
        if key == "description" or key in FIXED or value in (None, ""):
            continue
        if out.get(key) in (None, ""):
            out[key] = value
    short, long = (raw.get("description") or "").strip(), (details.get("description") or "").strip()
    out["description"] = long if len(long) >= len(short) else short
    return out


class Store:
    def __init__(self, path):
        self.con = sqlite3.connect(path, timeout=30)
        self.con.row_factory = sqlite3.Row
        self.con.executescript("""
        CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT);
        CREATE TABLE IF NOT EXISTS sources (
            key TEXT PRIMARY KEY, state TEXT, message TEXT, last_run REAL,
            deep_try REAL, deep_ok REAL);       -- last deep scan: started, and read without a fault
        CREATE TABLE IF NOT EXISTS listings (
            id TEXT PRIMARY KEY, source TEXT NOT NULL,
            raw TEXT NOT NULL,                  -- newest search result
            details TEXT NOT NULL DEFAULT '{}', -- what the advert page added
            details_read INTEGER NOT NULL DEFAULT 0, details_tries INTEGER NOT NULL DEFAULT 0,
            facts TEXT NOT NULL,                -- facts.enrich(raw + details)
            first_seen REAL NOT NULL, last_seen REAL NOT NULL, active INTEGER NOT NULL DEFAULT 1,
            kept INTEGER NOT NULL DEFAULT 1);   -- a buscamper within the limits
        CREATE INDEX IF NOT EXISTS ix_source ON listings(source, active);
        CREATE TABLE IF NOT EXISTS prices (id TEXT NOT NULL, ts REAL NOT NULL, price INTEGER NOT NULL);
        CREATE INDEX IF NOT EXISTS ix_prices ON prices(id, ts);
        CREATE TABLE IF NOT EXISTS stats (ts REAL PRIMARY KEY, count INTEGER, median INTEGER, min INTEGER, max INTEGER);
        """)

    def __enter__(self):
        return self

    def __exit__(self, kind, *_):
        if kind is None:
            self.con.commit()
        self.con.close()

    def commit(self):
        self.con.commit()

    def get(self, key, default=None):
        row = self.con.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
        return json.loads(row["value"]) if row else default

    def set(self, key, value):
        self.con.execute("INSERT OR REPLACE INTO settings VALUES(?,?)", (key, json.dumps(value)))

    # ------------------------------------------------------------ adverts

    def row(self, id):
        return self.con.execute("SELECT * FROM listings WHERE id=?", (id,)).fetchone()

    def rows(self, where="1", args=()):
        return self.con.execute(f"SELECT * FROM listings WHERE {where} ORDER BY first_seen, id", args).fetchall()

    def count(self, source):
        return self.con.execute("SELECT COUNT(*) FROM listings WHERE source=? AND active=1 AND kept=1",
                                (source,)).fetchone()[0]

    def save(self, raw, facts, kept, now):
        """Add or update an advert that a search just returned."""
        self.con.execute("""INSERT INTO listings(id,source,raw,facts,kept,first_seen,last_seen) VALUES(?,?,?,?,?,?,?)
                            ON CONFLICT(id) DO UPDATE SET raw=excluded.raw, facts=excluded.facts, kept=excluded.kept,
                            last_seen=excluded.last_seen, active=1""",
                         (raw["id"], raw["source"], dump(raw), dump(facts), int(kept), now, now))
        self.add_price(raw["id"], facts.get("price"), now)

    def set_facts(self, id, facts, kept, now):
        self.con.execute("UPDATE listings SET facts=?, kept=? WHERE id=?", (dump(facts), int(kept), id))
        self.add_price(id, facts.get("price"), now)

    def add_price(self, id, price, now):
        if not price:
            return
        last = self.con.execute("SELECT price FROM prices WHERE id=? ORDER BY ts DESC, rowid DESC LIMIT 1", (id,)).fetchone()
        if last is None or last["price"] != price:
            self.con.execute("INSERT INTO prices VALUES(?,?,?)", (id, now, price))

    def retire(self, source, before):
        """Adverts of this site that were last seen before this time are no longer for sale."""
        return self.con.execute("UPDATE listings SET active=0 WHERE source=? AND active=1 AND last_seen<?",
                                (source, before)).rowcount

    def price_history(self):
        out = {}
        for r in self.con.execute("SELECT id, ts, price FROM prices ORDER BY ts, rowid"):
            out.setdefault(r["id"], []).append({"ts": r["ts"], "price": r["price"]})
        return out

    def forget(self, source):
        """Removes every advert of a site that may no longer be read."""
        self.con.execute("DELETE FROM prices WHERE id IN (SELECT id FROM listings WHERE source=?)", (source,))
        self.con.execute("DELETE FROM listings WHERE source=?", (source,))

    def clean_up(self, now):
        self.con.execute("DELETE FROM listings WHERE last_seen<? AND (active=0 OR kept=0)", (now - KEEP_DAYS * DAY,))
        self.con.execute("DELETE FROM prices WHERE id NOT IN (SELECT id FROM listings)")

    # ------------------------------------------------------------ sites and statistics

    def set_source(self, key, **values):
        self.con.execute("INSERT OR IGNORE INTO sources(key) VALUES(?)", (key,))
        for field, value in values.items():
            assert field in SOURCE_FIELDS
            self.con.execute(f"UPDATE sources SET {field}=? WHERE key=?", (value, key))

    def sources(self):
        return {r["key"]: dict(r) for r in self.con.execute("SELECT * FROM sources")}

    def add_stats(self, ts, count, median, low, high):
        self.con.execute("INSERT OR REPLACE INTO stats VALUES(?,?,?,?,?)", (ts, count, median, low, high))

    def stats(self):
        return [dict(r) for r in self.con.execute("SELECT * FROM stats ORDER BY ts")]
