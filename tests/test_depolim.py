"""Tests for the Depolim reader, with invented adverts."""
import pathlib
import unittest
from unittest import mock

from sources import base, depolim

FIXTURES = pathlib.Path(__file__).parent / "fixtures"
LIMITS = {"year_from": 2020, "price_to": 100000, "countries": ["NL", "DE", "BE"]}


def page(name):
    return (FIXTURES / f"depolim_{name}.html").read_text(encoding="utf-8")


class DepolimTest(unittest.TestCase):
    def search(self, *names, limits=LIMITS, max_pages=5):
        with mock.patch.object(base, "fetch", side_effect=[page(n) for n in names]) as fetch, mock.patch.object(base, "pause"):
            result = depolim.search(limits, max_pages)
        self.assertEqual(fetch.call_count, len(names))
        return result

    def check(self, item, **fields):
        for key, value in fields.items():
            self.assertEqual(item[key], value, key)

    def test_all_pages(self):
        result = self.search("list", "list2")
        self.assertEqual([x["id"] for x in result.listings], ["depolim:11", "depolim:13"])
        self.assertEqual((result.total, result.complete), (3, True))
        self.check(result.listings[0], price=72990, seats=4, body="Buscamper", image="https://example.test/11.jpg")

    def test_one_page_is_not_complete(self):
        self.assertFalse(self.search("list", max_pages=1).complete)

    def test_details(self):
        found = depolim.parse_details(page("detail"), {"description": ""})
        self.check(found, version="Fiat Ducato 140 pk automaat", year=2025, mileage=8837, length_cm=640, gear="Automaat", beds=2)
        self.assertIn('Luifel', found["description"])
        self.assertNotIn('example.test', found["description"])

    def test_other_country_reads_nothing(self):
        result = self.search(limits={**LIMITS, "countries": ["DE"]})
        self.assertEqual((result.listings, result.complete), ([], True))

    def test_changed_layout(self):
        with self.assertRaises(base.LayoutError):
            depolim.parse_page("<html><body>Onderhoud</body></html>")
        with self.assertRaises(base.LayoutError):
            depolim.parse_details("<html><body>Onderhoud</body></html>", {})


if __name__ == "__main__":
    unittest.main()
