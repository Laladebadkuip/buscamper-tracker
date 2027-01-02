"""Tests for the Rijmaran reader, with invented adverts."""
import pathlib
import unittest
from unittest import mock

from sources import base, rijmaran

FIXTURES = pathlib.Path(__file__).parent / "fixtures"
LIMITS = {"year_from": 2020, "price_to": 100000, "countries": ["NL", "DE", "BE"]}


def page(name):
    return (FIXTURES / f"rijmaran_{name}.html").read_text(encoding="utf-8")


class RijmaranTest(unittest.TestCase):
    def search(self, *names, limits=LIMITS, max_pages=5):
        with mock.patch.object(base, "fetch", side_effect=[page(n) for n in names]) as fetch, mock.patch.object(base, "pause"):
            result = rijmaran.search(limits, max_pages)
        self.assertEqual(fetch.call_count, len(names))
        return result

    def check(self, item, **fields):
        for key, value in fields.items():
            self.assertEqual(item[key], value, key)

    def test_list(self):
        result = self.search("list")
        self.assertEqual((len(result.listings), result.total, result.complete), (2, 5, True))
        self.check(result.listings[0], id="rijmaran:innovan-600", title="LMC Innovan 600 Fiat", price=78515, body="Campervan",
                   url="https://www.rijmaran.be/motorhomes/innovan-600", image="https://example.test/a.jpg?w=720")

    def test_details(self):
        found = rijmaran.parse_details(page("detail"), {"description": ""})
        self.check(found, version="Fiat 2L3 140 pk", year=2021, mileage=76000, length_cm=599, seats=4, beds=4, roof="hefdak")
        self.assertIn('zonnepaneel', found["description"])

    def test_other_country_reads_nothing(self):
        result = self.search(limits={**LIMITS, "countries": ["DE"]})
        self.assertEqual((result.listings, result.complete), ([], True))

    def test_changed_layout(self):
        with self.assertRaises(base.LayoutError):
            rijmaran.parse_page("<html><body>Onderhoud</body></html>")
        with self.assertRaises(base.LayoutError):
            rijmaran.parse_details("<html><body>Onderhoud</body></html>", {})


if __name__ == "__main__":
    unittest.main()
