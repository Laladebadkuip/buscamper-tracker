import pathlib
import unittest
from unittest import mock

from sources import base
from sources import niese as D

DIR = pathlib.Path(__file__).parent / "fixtures"
LIST = (DIR / "niese_list.html").read_text(encoding="utf-8")
DETAIL = (DIR / "niese_detail.html").read_text(encoding="utf-8")
LIMITS = {"year_from": 2020, "price_to": 100000, "countries": ["NL", "DE", "BE"]}


class ListPage(unittest.TestCase):
    def test_fields(self):
        items, count = D.parse_page(LIST)
        self.assertEqual((len(items), count), (2, 4))       # no caravans, nothing reserved
        a = items[0]
        self.assertEqual((a["id"], a["title"], a["price"], a["year"], a["mileage"], a["beds"], a["gear"]),
                         ("niese:1", "Etrusco CV 600 DF", 49980, 2024, 29600, 2, "Automaat"))


class Search(unittest.TestCase):
    def run_search(self, pages, limits=LIMITS):
        with mock.patch.object(base, "fetch", return_value=LIST) as fetch, mock.patch.object(base, "pause"):
            return D.search(limits, pages), [c.args[0] for c in fetch.call_args_list]

    def test_pages_and_limits(self):
        result, urls = self.run_search(5)
        self.assertEqual((len(urls), result.complete, result.total, len(result.listings)), (1, True, 2, 1))

    def test_other_country(self):
        self.assertEqual(self.run_search(2, dict(LIMITS, countries=["NL"]))[1], [])

    def test_changed_layout(self):
        with self.assertRaises(base.LayoutError):
            D.parse_page("<html></html>")
        with self.assertRaises(base.LayoutError):
            D.parse_details("<html></html>", {})


class Details(unittest.TestCase):
    def test_fields(self):
        d = D.parse_details(DETAIL, {"year": 2024})
        text = d.pop("description")
        self.assertEqual(d, {"version": "op Ford", "length_cm": 598, "fuel": "Diesel", "power_hp": 170, "mileage": 29600, "gear": "Automaat",
                             "beds": 2, "seats": 4, "toilet": 1, "shower": 1, "heating": 1})
        self.assertIn("Basisfahrzeug: Ford", text)
        for word in ("567890", "Muster", "TESTVIN"):
            self.assertNotIn(word, text)
