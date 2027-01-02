import pathlib
import unittest
from unittest import mock

from sources import base
from sources import gast as D

DIR = pathlib.Path(__file__).parent / "fixtures"
LIST = (DIR / "gast_list.html").read_text(encoding="utf-8")
DETAIL = (DIR / "gast_detail.html").read_text(encoding="utf-8")
LIMITS = {"year_from": 2020, "price_to": 100000, "countries": ["NL", "DE", "BE"]}


class ListPage(unittest.TestCase):
    def test_fields(self):
        items, total = D.parse_page(LIST)
        self.assertEqual((len(items), total), (3, 3))
        a, b, _ = items
        self.assertEqual((a["id"], a["title"], a["price"], a["year"], a["mileage"], a["length_cm"], a["power_hp"], a["gear"]),
                         ("gast:poessl-2win", "Pössl 2Win", 65490, None, None, 599, 140, "Automaat"))
        self.assertEqual((a["version"], b["year"], b["length_cm"]), ("op Citroen Jumper Citroen 35 Light", 2020, None))


class Search(unittest.TestCase):
    def run_search(self, pages, limits=LIMITS):
        with mock.patch.object(base, "fetch", return_value=LIST) as fetch, mock.patch.object(base, "pause"):
            return D.search(limits, pages), [c.args[0] for c in fetch.call_args_list]

    def test_pages_and_limits(self):
        result, urls = self.run_search(5)
        self.assertEqual((len(urls), result.complete, result.total, len(result.listings)), (1, True, 3, 2))

    def test_other_country(self):
        self.assertEqual(self.run_search(2, dict(LIMITS, countries=["NL"]))[1], [])

    def test_changed_layout(self):
        with self.assertRaises(base.LayoutError):
            D.parse_page("<html></html>")
        with self.assertRaises(base.LayoutError):
            D.parse_details("<html></html>", {})


class Details(unittest.TestCase):
    def test_fields(self):
        d = D.parse_details(DETAIL, {"year": 2020})
        text = d.pop("description")
        self.assertEqual(d, {"length_cm": 599, "mileage": 59030, "power_hp": 140, "fuel": "Diesel", "gear": "Handgeschakeld", "beds": 2,
                             "seats": 4, "solar": 1})
        self.assertIn("2. Batterie", text)
        for word in ("567890", "Muster", "TESTVIN"):
            self.assertNotIn(word, text)
