"""Tests for the DD Mobilhomes reader, with invented adverts."""
import pathlib
import unittest
from unittest import mock

from sources import base, ddmobilhomes

FIXTURES = pathlib.Path(__file__).parent / "fixtures"
LIMITS = {"year_from": 2020, "price_to": 100000, "countries": ["NL", "DE", "BE"]}


def page(name):
    return (FIXTURES / f"ddmobilhomes_{name}.html").read_text(encoding="utf-8")


class DdMobilhomesTest(unittest.TestCase):
    def search(self, *names, limits=LIMITS, max_pages=5):
        with mock.patch.object(base, "fetch", side_effect=[page(n) for n in names]) as fetch, mock.patch.object(base, "pause"):
            result = ddmobilhomes.search(limits, max_pages)
        self.assertEqual(fetch.call_count, len(names))
        return result

    def check(self, item, **fields):
        for key, value in fields.items():
            self.assertEqual(item[key], value, key)

    def test_both_pages(self):
        result = self.search("new", "used")
        self.assertEqual([x["id"] for x in result.listings], ["ddmobilhomes:101", "ddmobilhomes:201"])
        self.assertEqual((result.total, result.complete), (5, True))
        self.check(result.listings[0], price=64990, make="Sunlight", gear="Automaat", year=None, mileage=None)
        self.check(result.listings[1], price=56000, year=2025, mileage=30000, body="Campervan")

    def test_one_page_is_not_complete(self):
        self.assertFalse(self.search("new", max_pages=1).complete)

    def test_details(self):
        found = ddmobilhomes.parse_details(page("detail"), {"description": ""})
        self.check(found, year=2025, mileage=30000, power_hp=140, gear="Handgeschakeld", length_cm=640, seats=4, beds=2, fuel="Diesel")
        self.assertIn('Luifel', found["description"])

    def test_other_country_reads_nothing(self):
        result = self.search(limits={**LIMITS, "countries": ["DE"]})
        self.assertEqual((result.listings, result.complete), ([], True))

    def test_changed_layout(self):
        with self.assertRaises(base.LayoutError):
            ddmobilhomes.parse_page("<html><body>Onderhoud</body></html>")
        with self.assertRaises(base.LayoutError):
            ddmobilhomes.parse_details("<html><body>Onderhoud</body></html>", {})


if __name__ == "__main__":
    unittest.main()
