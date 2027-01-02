import pathlib
import unittest
from unittest import mock

from sources import base
from sources import palmowski as D

DIR = pathlib.Path(__file__).parent / "fixtures"
LIST = (DIR / "palmowski_list.html").read_text(encoding="utf-8")
DETAIL = (DIR / "palmowski_detail.html").read_text(encoding="utf-8")
LIMITS = {"year_from": 2020, "price_to": 100000, "countries": ["NL", "DE", "BE"]}


class ListPage(unittest.TestCase):
    def test_fields(self):
        items, last = D.parse_page(LIST)
        self.assertEqual((len(items), last), (3, 2))
        a, b, _ = items
        self.assertEqual((a["id"], a["title"], a["price"], a["year"], a["mileage"], a["length_cm"], a["power_hp"], a["gear"]),
                         ("palmowski:42000000000001", "Karmann Dexter 550 - Hubdach", 46999, 2021, 74120, 541, 150, "Automaat"))
        self.assertEqual((a["city"], a["beds"], a["image"]), ("Bielefeld", 4, "https://img.example.org/karmann-dexter-550-hubdach-42000000000001.jpg"))
        self.assertEqual((b["id"], b["year"], b["length_cm"], b["city"]), ("palmowski:rm-26-00001", 2027, None, ""))


class Search(unittest.TestCase):
    def run_search(self, pages, limits=LIMITS):
        with mock.patch.object(base, "fetch", return_value=LIST) as fetch, mock.patch.object(base, "pause"):
            return D.search(limits, pages), [c.args[0] for c in fetch.call_args_list]

    def test_pages_and_limits(self):
        result, urls = self.run_search(5)
        self.assertEqual((len(urls), result.complete, result.total, len(result.listings)), (2, True, 3, 2))
        self.assertTrue(urls[1].endswith("&wpcsp=2"))

    def test_cap(self):
        self.assertFalse(self.run_search(1)[0].complete)

    def test_other_country(self):
        self.assertEqual(self.run_search(2, dict(LIMITS, countries=["NL"]))[1], [])

    def test_changed_layout(self):
        with self.assertRaises(base.LayoutError):
            D.parse_page("<html></html>")
        with self.assertRaises(base.LayoutError):
            D.parse_details("<html></html>", {})


class Details(unittest.TestCase):
    def test_fields(self):
        d = D.parse_details(DETAIL, {})
        text = d.pop("description")
        self.assertEqual(d, {"version": "op Peugeot Boxer 2.2", "fuel": "Diesel", "power_hp": 140, "year": 2026, "length_cm": 541,
                             "roof": "hefdak", "toilet": 1, "shower": 1, "heating": 1, "solar": 1})
        self.assertIn("Basisfahrzeug: Peugeot Boxer 2.2", text)
        for word in ("567890", "Muster", "TESTVIN"):
            self.assertNotIn(word, text)
