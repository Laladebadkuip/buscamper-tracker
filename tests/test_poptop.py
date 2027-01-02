import pathlib
import unittest
from unittest import mock

from sources import base
from sources import poptop as S

DIR = pathlib.Path(__file__).parent / "fixtures"
LIST = (DIR / "poptop_list.html").read_text(encoding="utf-8")
DETAIL = (DIR / "poptop_detail.html").read_text(encoding="utf-8")
LIMITS = {"year_from": 2020, "price_to": 100000, "countries": ["NL", "DE", "BE"]}


class Poptop(unittest.TestCase):
    def test_list(self):
        items, cards = S.parse_page(LIST)
        self.assertEqual((len(items), cards), (3, 4))               # the sold camper is skipped
        a, b, _ = items
        self.assertEqual((a["id"], a["price"], a["year"], a["mileage"], a["gear"], a["power_hp"], a["listed_at"], a["version"]),
                         ("poptop:90001", 64950, 2020, 135000, "Automaat", 199, 1796295280, "4Motion Two-tone"))
        self.assertEqual((b["price"], b["gear"], b["image"]), (None, "", None))     # price on request

    def test_search(self):
        with mock.patch.object(base, "fetch", return_value=LIST) as fetch:
            result = S.search(LIMITS, 1)
            self.assertEqual((len(result.listings), result.total, result.complete, fetch.call_count), (2, 4, True, 1))
            S.search(dict(LIMITS, countries=["DE"]), 1)
            self.assertEqual(fetch.call_count, 1)

    def test_details(self):
        d = S.parse_details(DETAIL, {"year": 2020})
        text = d.pop("description")
        self.assertEqual(d, {"power_hp": 199, "mileage": 135000, "gear": "Automaat", "beds": 4, "seats": 4})
        self.assertIn("Standkachel op brandstof", text)
        self.assertNotIn("00 00", text)

    def test_changed_layout(self):
        for parse in (S.parse_page, lambda page: S.parse_details(page, {})):
            with self.assertRaises(base.LayoutError):
                parse("<html></html>")


if __name__ == "__main__":
    unittest.main()
