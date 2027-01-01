import pathlib
import unittest
from unittest import mock

from sources import base
from sources import thevancompany as T

DIR = pathlib.Path(__file__).parent / "fixtures"
LIST = (DIR / "thevancompany_list.html").read_text(encoding="utf-8")
DETAIL = (DIR / "thevancompany_detail.html").read_text(encoding="utf-8")
LIMITS = {"year_from": 2020, "price_to": 100000, "countries": ["NL", "DE", "BE"]}


class ListPage(unittest.TestCase):
    def test_fields(self):
        a, b, c = T.parse_page(LIST)
        self.assertEqual((a["id"], a["title"], a["version"], a["price"], a["year"], a["mileage"], a["fuel"], a["gear"]),
                         ("thevancompany:possl-roadcar-540", "Pössl Roadcar 540 L1H2", "", 37900, 2021, 114000, "Diesel",
                          "Handgeschakeld"))
        self.assertEqual(a["url"], "https://thevancompany.be/voertuigen/possl-roadcar-540/")
        self.assertEqual((b["title"], b["version"], b["price"]), ("Karmann Duncan 500", "JONGE TWEEDEHANDS", 65000))
        self.assertEqual(c["title"], "Globe-Traveller Voyager XS")

    def test_changed_layout(self):
        for page in ("<html></html>",
                     '<div class="aw-vehicle-list-wrapper"><div class="aw-vehicle-list"><div class="aw-vehicle"></div></div></div>'):
            with self.assertRaises(base.LayoutError):
                T.parse_page(page)


class Search(unittest.TestCase):
    def test_limits(self):
        with mock.patch.object(base, "fetch", return_value=LIST) as fetch:
            result = T.search(LIMITS, 3)
            self.assertEqual((len(result.listings), result.total, result.complete), (2, 3, True))
            self.assertEqual(T.search(dict(LIMITS, countries=["DE"]), 3).listings, [])
        self.assertEqual(fetch.call_count, 1)


class Details(unittest.TestCase):
    def test_fields(self):
        d = T.parse_details(DETAIL, {"title": "Pössl Roadcar 540 L1H2", "year": 2021, "mileage": 114000})
        text = d.pop("description")
        self.assertEqual(d, {"make": "Pössl", "model": "Roadcar", "length_cm": 540, "power_hp": 140, "seats": 4, "beds": 2,
                             "roof": "hefdak", "toilet": 1, "heating": 0, "solar": 1})      # only an outdoor shower
        self.assertNotIn("Voorbeeldstraat", text)

    def test_removed_advert(self):
        with self.assertRaises(base.LayoutError):
            T.parse_details("<html></html>", {})


if __name__ == "__main__":
    unittest.main()
