import pathlib
import unittest
from unittest import mock

from sources import base
from sources import hainaut as H

DIR = pathlib.Path(__file__).parent / "fixtures"
LIST = (DIR / "hainaut_list.html").read_text(encoding="utf-8")
DETAIL = (DIR / "hainaut_detail.html").read_text(encoding="utf-8")
LIMITS = {"year_from": 2020, "price_to": 100000, "countries": ["NL", "DE", "BE"]}


class ListPage(unittest.TestCase):
    def test_fields(self):
        items, total = H.parse_page(LIST)
        self.assertEqual((len(items), total), (2, 2))               # the suggested new vehicle is skipped
        a, b = items
        self.assertEqual((a["id"], a["title"], a["make"], a["price"], a["city"]),
                         ("hainaut:9001", "Adria Twin 540", "Adria", 49900, "Gosselies"))
        self.assertEqual((a["year"], a["mileage"], a["length_cm"], a["seats"], a["beds"]), (None, None, None, 4, 3))
        self.assertTrue(a["url"].startswith("https://") and a["image"].endswith(".jpg"))
        self.assertEqual((b["make"], b["price"]), ("Chausson", 60900))      # no logo: make from the photo; new price

    def test_changed_layout(self):
        for page in ("<html></html>", '<div id="results-container">5 véhicules trouvés</div>'):
            with self.assertRaises(base.LayoutError):
                H.parse_page(page)

    def test_no_results(self):
        self.assertEqual(H.parse_page('<div id="results-container">0 véhicules trouvés</div>'), ([], 0))


class Search(unittest.TestCase):
    def run_search(self, page=LIST, limits=LIMITS):
        with mock.patch.object(base, "fetch", return_value=page) as fetch:
            return H.search(limits, 3), fetch.call_count

    def test_one_page(self):
        result, calls = self.run_search()
        self.assertEqual((len(result.listings), result.total, result.complete, calls), (2, 2, True, 1))

    def test_more_than_one_page_is_not_complete(self):
        self.assertFalse(self.run_search(LIST.replace("2 véhicules", "25 véhicules"))[0].complete)

    def test_limits(self):
        self.assertEqual(len(self.run_search(limits=dict(LIMITS, price_to=50000))[0].listings), 1)
        self.assertEqual(self.run_search(limits=dict(LIMITS, countries=["NL"]))[1], 0)


class Details(unittest.TestCase):
    def test_fields(self):
        d = H.parse_details(DETAIL, {"seats": 4, "beds": 3})
        text = d.pop("description")
        self.assertEqual(d, {"length_cm": 540, "power_hp": 140, "mileage": 52000, "year": 2022, "gear": "Handgeschakeld",
                             "roof": "hefdak", "toilet": 1, "heating": 1, "solar": 1})      # only an outdoor shower
        self.assertIn("lit transversal, dinette transformable\n", text)
        self.assertIn("Un fourgon soigné.", text)
        self.assertNotIn("conseiller", text)

    def test_removed_advert(self):
        with self.assertRaises(base.LayoutError):
            H.parse_details("<html></html>", {})


if __name__ == "__main__":
    unittest.main()
