"""Tests for the M-Motorhomes reader, with invented adverts."""
import pathlib
import unittest
from unittest import mock

from sources import base, mmotorhomes

FIXTURES = pathlib.Path(__file__).parent / "fixtures"
LIMITS = {"year_from": 2020, "price_to": 100000, "countries": ["NL", "DE", "BE"]}


def page(name):
    return (FIXTURES / f"mmotorhomes_{name}.html").read_text(encoding="utf-8")


class MMotorhomesTest(unittest.TestCase):
    def search(self, *names, limits=LIMITS, max_pages=5):
        with mock.patch.object(base, "fetch", side_effect=[page(n) for n in names]) as fetch, mock.patch.object(base, "pause"):
            result = mmotorhomes.search(limits, max_pages)
        self.assertEqual(fetch.call_count, len(names))
        return result

    def check(self, item, **fields):
        for key, value in fields.items():
            self.assertEqual(item[key], value, key)

    def test_list(self):
        result = self.search("list")
        self.assertEqual((len(result.listings), result.total, result.complete), (1, 3, True))
        self.check(result.listings[0], id="mmotorhomes:carabus-630", price=83700, make="Weinsberg", gear="Automaat", year=None,
                   image="https://example.test/carabus-630.jpg")

    def test_details(self):
        found = mmotorhomes.parse_details(page("detail"), {"description": ""})
        self.check(found, year=2025, mileage=27467, power_hp=165, gear="Handgeschakeld", length_cm=600, seats=4, beds=4)
        self.assertIn('Voorbeeldvan met luifel\n', found["description"])
        self.assertNotIn('example.test', found["description"])

    def test_other_country_reads_nothing(self):
        result = self.search(limits={**LIMITS, "countries": ["DE"]})
        self.assertEqual((result.listings, result.complete), ([], True))

    def test_changed_layout(self):
        with self.assertRaises(base.LayoutError):
            mmotorhomes.parse_page("<html><body>Onderhoud</body></html>")
        with self.assertRaises(base.LayoutError):
            mmotorhomes.parse_details("<html><body>Onderhoud</body></html>", {})


if __name__ == "__main__":
    unittest.main()
