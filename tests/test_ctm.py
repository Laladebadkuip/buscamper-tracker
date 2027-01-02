"""Tests for the CTM Motorhomes reader, with invented adverts."""
import pathlib
import unittest
from unittest import mock

from sources import base, ctm

FIXTURES = pathlib.Path(__file__).parent / "fixtures"
LIMITS = {"year_from": 2020, "price_to": 100000, "countries": ["NL", "DE", "BE"]}


def page(name):
    return (FIXTURES / f"ctm_{name}.html").read_text(encoding="utf-8")


class CtmTest(unittest.TestCase):
    def search(self, *names, limits=LIMITS, max_pages=5):
        with mock.patch.object(base, "fetch", side_effect=[page(n) for n in names]) as fetch, mock.patch.object(base, "pause"):
            result = ctm.search(limits, max_pages)
        self.assertEqual(fetch.call_count, len(names))
        return result

    def check(self, item, **fields):
        for key, value in fields.items():
            self.assertEqual(item[key], value, key)

    def test_list(self):
        items, cards, total = ctm.parse_page(page("list"))
        self.assertEqual((len(items), cards, total), (2, 5, 5))      # sold vehicles and other types are left out
        self.check(items[0], id="ctm:karmann-davis-590", price=64727, year=2026, length_cm=599, mileage=None, gear="Automaat",
                   version="Citroën 140pk Automaat", power_hp=140, seats=4, beds=2, city="Lier", country="BE", body="Campervan")
        self.check(items[1], price=47500, mileage=2564, gear="Handgeschakeld", city="Maldegem")

    def test_limits(self):
        result = self.search("list")
        self.assertEqual([x["id"] for x in result.listings], ["ctm:karmann-davis-590"])
        self.assertEqual((result.total, result.complete), (5, True))

    def test_details(self):
        found = ctm.parse_details(page("detail"), {"description": ""})
        self.check(found, version="Ford 2.0 165pk AT8", length_cm=598, year=2026, mileage=2564, seats=2, beds=2)
        self.assertIn('Zonnepaneel', found["description"])
        self.assertNotIn('Voorbeeldstraat', found["description"])

    def test_other_country_reads_nothing(self):
        result = self.search(limits={**LIMITS, "countries": ["DE"]})
        self.assertEqual((result.listings, result.complete), ([], True))

    def test_changed_layout(self):
        with self.assertRaises(base.LayoutError):
            ctm.parse_page("<html><body>Onderhoud</body></html>")
        with self.assertRaises(base.LayoutError):
            ctm.parse_details("<html><body>Onderhoud</body></html>", {})


if __name__ == "__main__":
    unittest.main()
