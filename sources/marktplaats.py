"""Reads buscampers from the ordinary result pages of Marktplaats.nl (/l/...) through the shared reader in _adevinta.py."""
from . import _adevinta

KEY = "marktplaats"
NAME = "Marktplaats"
BASE = "https://www.marktplaats.nl"
CATEGORY = "campers"
COUNTRIES = ["NL"]
# Both sites refused (HTTP 403) after about 115 quick visits, so stay well below that.
DETAIL_PAGES = 10
DETAIL_PAUSE = 5
LINK = _adevinta.page_url(BASE, CATEGORY)
NOTES = ("Grootste Nederlandse advertentiesite, particulier en dealer. Nieuwste eerst, 30 per pagina. "
         "Alleen advertenties die de verkoper als buscamper heeft ingedeeld.")


def search(limits, max_pages):
    return _adevinta.search(limits, max_pages, key=KEY, name=NAME, base_url=BASE, category=CATEGORY, country="NL")


def details(listing):
    return _adevinta.details(listing, name=NAME, base_url=BASE)
