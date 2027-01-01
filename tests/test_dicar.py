import pathlib
import unittest
from unittest import mock

from sources import base
from sources import dicar as D

DIR = pathlib.Path(__file__).parent / "fixtures"
LIST = (DIR / "dicar_list.html").read_text(encoding="utf-8")
DETAIL = (DIR / "dicar_detail.html").read_text(encoding="utf-8")
LIMITS = {"year_from": 2020, "price_to": 100000, "countries": ["NL", "DE", "BE"]}


class ListPage(unittest.TestCase):
    def test_fields(self):
        items, cards, last = D.parse_page(LIST)
        self.assertEqual((len(items), cards, last), (3, 4, 2))      # the sold vehicle is skipped
        a, b, _ = items
        self.assertEqual((a["id"], a["price"], a["year"], a["mileage"], a["gear"], a["beds"], a["seats"], a["roof"]),
                         ("dicar:900001", 55900, 2024, 13900, "Handgeschakeld", 2, 4, ""))
        self.assertEqual((a["city"], a["country"], a["length_cm"]), ("Geel", "BE", None))
        self.assertIn("sunlight-cliff-540", a["image"])
        self.assertEqual((b["price"], b["gear"], b["roof"], b["beds"]), (None, "Automaat", "hefdak", 4))

    def test_changed_layout(self):
        for page in ("<html></html>", '<div id="products"><div class="c-motorhomes-item"></div></div>'):
            with self.assertRaises(base.LayoutError):
                D.parse_page(page)


class Search(unittest.TestCase):
    def run_search(self, pages, limits=LIMITS):
        with mock.patch.object(base, "fetch", return_value=LIST) as fetch, mock.patch.object(base, "pause"):
            return D.search(limits, pages), [c.args[0] for c in fetch.call_args_list]

    def test_pages_and_limits(self):
        result, urls = self.run_search(5)
        self.assertEqual((len(urls), result.complete, len(result.listings)), (2, True, 2))      # 2019 is too old
        self.assertTrue(urls[1].endswith("/?_sfm_build_type=Minivan-,-Van&sf_paged=2"))

    def test_cap(self):
        result, _ = self.run_search(1)
        self.assertEqual((result.complete, result.total), (False, None))

    def test_other_country(self):
        self.assertEqual(self.run_search(2, dict(LIMITS, countries=["DE"]))[1], [])


class Details(unittest.TestCase):
    def test_fields(self):
        d = D.parse_details(DETAIL, {"year": 2024})
        text = d.pop("description")
        self.assertEqual(d, {
            "version": "op Fiat", "make": "Sunlight", "model": "Cliff 540", "length_cm": 541, "power_hp": 140,
            "mileage": 13900, "gear": "Handgeschakeld", "beds": 2, "seats": 4, "city": "Geel", "toilet": 1, "shower": 1,
            "heating": 1, "solar": 1})
        self.assertIn("Motortype: 2.3 Mtj", text)
        self.assertNotIn("000 00", text)

    def test_unstated_equipment_is_left_out(self):
        page = DETAIL.replace("Geïntegreerde douche", "Buitendouche").replace("Zonnepaneel", "TV").replace(
            "Truma Combi verw. Gas", "Truma boiler").replace("Ringverwarming", "Voorruitverwarming")
        self.assertFalse({"shower", "solar", "heating"} & set(D.parse_details(page, {})))

    def test_removed_advert(self):
        with self.assertRaises(base.LayoutError):
            D.parse_details("<html></html>", {})


if __name__ == "__main__":
    unittest.main()
