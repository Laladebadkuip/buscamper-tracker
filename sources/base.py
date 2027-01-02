"""Shared helpers for every source. The module contract is in docs/contract.md."""
import datetime
import http.client
import json
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field

from bs4 import BeautifulSoup

HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; BuscamperTracker/1.0)",
    "Accept": "text/html,application/xhtml+xml,application/json;q=0.9,*/*;q=0.8",
    "Accept-Language": "nl-NL,nl;q=0.9,de;q=0.8,en;q=0.7",
}
MAX_BYTES = 15_000_000
_BOT = re.compile(r"captcha challenge|pardon our interruption|verifying your browser"
                  r"|<title>\s*(?:just a moment|access denied|attention required|zugriff verweigert)", re.I)


class FetchError(Exception):
    """The site could not be read. The message is Dutch and shown on the dashboard."""


class BlockedError(FetchError):
    """The site refused us. Never worked around."""


class LayoutError(FetchError):
    """The page no longer looks the way the parser expects."""


@dataclass
class SearchResult:
    listings: list = field(default_factory=list)
    total: int | None = None
    complete: bool = False


def fetch(url, name, *, headers=None, timeout=25, data=None):
    """One ordinary GET, or a POST of the form fields in data. Returns decoded text, or raises a FetchError with a Dutch message."""
    req = urllib.request.Request(url, data=urllib.parse.urlencode(data).encode() if data else None,
                                 headers=dict(HEADERS, **(headers or {})))
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read(MAX_BYTES + 1)
            charset = r.headers.get_content_charset() or "utf-8"
    except urllib.error.HTTPError as e:
        if e.code in (401, 403, 429, 503):
            raise BlockedError(f"{name} weigert automatische bezoeken (HTTP {e.code})") from e
        raise FetchError(f"{name} gaf een fout (HTTP {e.code})") from e
    except (OSError, ValueError, http.client.HTTPException) as e:
        raise FetchError(f"{name} is niet bereikbaar ({type(e).__name__})") from e
    if len(raw) > MAX_BYTES:
        raise LayoutError(f"{name} gaf een onverwacht grote pagina")
    try:
        text = raw.decode(charset, "replace")
    except LookupError:
        text = raw.decode("utf-8", "replace")
    if _BOT.search(text[:20000]):
        raise BlockedError(f"{name} vraagt om een botcontrole")
    return text


def fetch_json(url, name, **kw):
    try:
        return json.loads(fetch(url, name, **kw))
    except json.JSONDecodeError as e:
        raise LayoutError(f"{name} gaf geen leesbare gegevens") from e


def pause(seconds=1.5):
    time.sleep(seconds)


def soup(page):
    return BeautifulSoup(page, "html.parser")


def next_data(page, name):
    m = re.search(r'<script[^>]*id="__NEXT_DATA__"[^>]*>(.*?)</script>', page, re.S)
    if not m:
        raise LayoutError(f"{name}: paginagegevens niet gevonden")
    try:
        return json.loads(m[1])
    except ValueError as e:
        raise LayoutError(f"{name}: paginagegevens niet leesbaar") from e


def digits(value):
    """'€ 12.950,-' -> 12950; '54.000 km' -> 54000; '12.950,00' -> 12950; None -> None"""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return int(value)
    m = re.search(r"\d{1,3}(?:[.,\s\u00a0\u202f']\d{3})+(?!\d)|\d+", str(value))
    return int(re.sub(r"\D", "", m[0])) if m else None


def year_of(value):
    m = re.search(r"(?<!\d)(?:19|20)\d{2}(?!\d)", str(value or ""))
    return int(m[0]) if m else None


def length_cm(value):
    """'5,41 m', '541 cm', '5413 mm', '5.41', 541 -> 541. Implausible camper lengths give None."""
    m = re.search(r"\d+(?:[.,]\d+)?", str(value if value is not None else "").replace(".", ",", 1)
                  if re.match(r"^\d[.]\d{3}\s*mm", str(value or "")) is None else str(value).replace(".", ""))
    if not m:
        return None
    n = float(m[0].replace(",", "."))
    cm = n * 100 if n < 15 else n / 10 if n > 2000 else n
    return round(cm) if 350 <= cm <= 1200 else None


_TZ = datetime.timezone.utc


def parse_date(text, now=None):
    """Vandaag/Gisteren/Heute/Gestern, 02.12.2026, 2026-12-02..., '5 dec 26' -> unix time or None."""
    s = str(text or "").strip().lower()
    if not s:
        return None
    today = datetime.datetime.fromtimestamp(now or time.time(), _TZ).replace(hour=12, minute=0, second=0, microsecond=0)
    if s.startswith(("vandaag", "heute", "today")):
        return min(today.timestamp(), now or time.time())
    if s.startswith(("gisteren", "gestern", "yesterday")):
        return (today - datetime.timedelta(days=1)).timestamp()
    if s.startswith("eergisteren"):
        return (today - datetime.timedelta(days=2)).timestamp()
    months = ("jan", "feb", "mrt|maa|mär|mar", "apr", "mei|mai|may", "jun", "jul", "aug", "sep", "okt|oct", "nov", "dec|dez")
    try:
        if m := re.match(r"(\d{4})-(\d{2})-(\d{2})", s):
            y, mo, d = map(int, m.groups())
        elif m := re.search(r"(\d{1,2})[./-](\d{1,2})[./-](\d{4}|\d{2})\b", s):
            d, mo, y = map(int, m.groups())
        elif m := re.search(r"(\d{1,2})\.?\s+([a-zä]{3})[a-z]*\.?\s*'?(\d{4}|\d{2})?", s):
            d, y = int(m[1]), int(m[3] or today.year)
            mo = next((i for i, p in enumerate(months, 1) if re.fullmatch(p, m[2])), 0)
        else:
            return None
        stated = datetime.datetime(y + 2000 if y < 100 else y, mo, d, 12, tzinfo=_TZ)
        if m.re.groups == 3 and m[3] is None and stated > today + datetime.timedelta(days=1):
            stated = stated.replace(year=y - 1)  # '30 dec' read on 1 January
        return min(stated.timestamp(), now or time.time())
    except ValueError:
        return None


def make_listing(source, id, url, title, price, *, version="", description="", mileage=None, year=None, fuel="",
                 gear="", power_hp=None, image=None, country="", city="", seller="", seller_type="", listed_at=None,
                 make="", model="", body="", length_cm=None, roof="", beds=None, seats=None, toilet=None, shower=None,
                 heating=None, solar=None):
    return {
        "id": f"{source}:{id}", "source": source, "url": url, "title": " ".join((title or "").split()) or "Advertentie",
        "version": version or "", "description": (description or "").strip(), "price": price, "mileage": mileage,
        "year": year, "fuel": fuel or "", "gear": gear or "", "power_hp": power_hp, "image": image,
        "country": (country or "").upper(), "city": city or "", "seller": seller or "", "seller_type": seller_type or "",
        "listed_at": listed_at, "make": make or "", "model": model or "", "body": body or "", "length_cm": length_cm,
        "roof": roof or "", "beds": beds, "seats": seats, "toilet": toilet, "shower": shower, "heating": heating,
        "solar": solar,
    }
