"""Reads buscampers from the ordinary result pages of 2dehands.be (/l/...) through the shared reader in _adevinta.py."""
from . import _adevinta

KEY = "twodehands"
NAME = "2dehands"
BASE = "https://www.2dehands.be"
CATEGORY = "mobilhomes"
COUNTRIES = ["BE"]
# Both sites refused (HTTP 403) after fewer than 60 quick visits, so stay well below that.
DETAIL_PAGES = 10
DETAIL_PAUSE = 5
LINK = _adevinta.page_url(BASE, CATEGORY)
NOTES = ("Grootste Belgische advertentiesite. Nieuwste eerst, 30 per pagina. Alleen advertenties die de "
         "verkoper als buscamper heeft ingedeeld; Franstalige advertenties van 2ememain.be kunnen ontbreken.")


def search(limits, max_pages):
    return _adevinta.search(limits, max_pages, key=KEY, name=NAME, base_url=BASE, category=CATEGORY, country="BE")


def details(listing):
    return _adevinta.details(listing, name=NAME, base_url=BASE)
