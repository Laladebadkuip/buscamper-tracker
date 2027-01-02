import datetime
import pathlib
import unittest
import urllib.parse
from unittest import mock

from sources import base
from sources import truckscout24 as site

FIXTURES = pathlib.Path(__file__).parent / "fixtures"
LIMITS = {"year_from": 2020, "price_to": 100000, "countries": ["NL", "DE", "BE"]}
PAGE = (FIXTURES / "truckscout24.html").read_text("utf-8")
DETAIL = (FIXTURES / "truckscout24_detail.html").read_text("utf-8")
BANDS = [(2026, None), (2025, 2025), (2024, 2024), (2023, 2023), (2020, 2022)]
EMPTY = "<h1>Kastenwagen Wohnmobile & Campervans gebraucht kaufen (0)</h1>"


def last_page(total):
    """The fixture as a search that fits on one page."""
    return PAGE.replace("(522)", f"({total})").split('<ul class="pagination')[0]


class TruckScout24Test(unittest.TestCase):
    def setUp(self):
        for target, patch in (("fetch", mock.patch.object(base, "fetch")), ("pause", mock.patch.object(base, "pause")),
                              ("bands", mock.patch.object(site, "year_bands", return_value=BANDS))):
            setattr(self, target, patch.start())
            self.addCleanup(patch.stop)

    def test_url(self):
        url = site.build_url(LIMITS, (2024, 2024), (None, 100000), 2)
        self.assertEqual(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query), [
            ("manufactured-from", "1704063600"), ("manufactured-to", "1704063600"), ("price-to", "100000"),
            ("use-price-gross", "1"), ("countries[]", "NL"), ("countries[]", "DE"), ("countries[]", "BE"), ("page", "2")])
        for forbidden in ("sort=", "categoryId=", "conditions", "?landing", "/main/"):
            self.assertNotIn(forbidden, url)

    def test_cards(self):
        items, total, last = site.parse_page(PAGE)
        self.assertEqual((len(items), total, last), (5, 522, 8))
        vanster, old, reduced, belgian, centimetres = items
        self.assertEqual((vanster["id"], vanster["url"]),
                         ("truckscout24:23441946", "https://www.truckscout24.de/tsp/ts-234-41-946"))
        self.assertEqual((vanster["price"], vanster["mileage"], vanster["year"], vanster["length_cm"], vanster["beds"]),
                         (35888, 119928, 2023, 495, 2))
        self.assertEqual((vanster["gear"], vanster["fuel"], vanster["power_hp"], vanster["city"], vanster["country"]),
                         ("Automatik", "Diesel", 176, "Musterstadt 1", "DE"))
        self.assertEqual((vanster["toilet"], vanster["seats"], vanster["seller"]), (None, None, ""))
        self.assertIn("Aufstelldach", vanster["description"])
        self.assertEqual(old["year"], 1990)
        self.assertEqual((reduced["price"], reduced["gear"], reduced["seats"]), (41750, "Schaltgetriebe", 4))
        self.assertEqual((reduced["toilet"], reduced["shower"], reduced["heating"], reduced["solar"]), (1, 1, 1, None))
        self.assertEqual((belgian["country"], belgian["title"]), ("BE", "Karmann Davis LifeStyle 620 Pop-Up"))
        self.assertEqual(centimetres["length_cm"], 514)
        self.assertEqual([x["chassis"] for x in items], ["", "", "Fiat", "Fiat", ""])     # Fahrgestellhersteller

    def test_engine_size(self):
        facts = site._facts({"Hubraum": "2.179 cm³", "Fahrgestellhersteller": "MERCEDES"})
        self.assertEqual((facts["engine_cc"], facts["chassis"]), (2179, "Mercedes"))
        self.assertEqual((site._facts({})["engine_cc"], site._facts({})["chassis"]), (None, ""))

    def test_search_drops_suggestions_outside_the_limits(self):
        self.fetch.side_effect = [last_page(4)] + [EMPTY] * 4
        result = site.search(LIMITS, 3)
        self.assertEqual((len(result.listings), result.total, result.complete), (4, 4, True))
        self.assertNotIn(1990, [x["year"] for x in result.listings])
        self.assertEqual(self.pause.call_count, 4)
        self.fetch.side_effect = [last_page(4)] + [EMPTY] * 4
        self.assertEqual([x["country"] for x in site.search(dict(LIMITS, countries=["BE"]), 3).listings], ["BE"])

    def test_search_incomplete(self):
        self.fetch.side_effect = [PAGE, PAGE] + [EMPTY] * 4
        self.assertFalse(site.search(LIMITS, 2).complete)

    def test_search_splits_on_price(self):
        self.fetch.side_effect = [PAGE, last_page(3), last_page(2)] + [EMPTY] * 4
        result = site.search(LIMITS, 8)
        urls = [c.args[0] for c in self.fetch.call_args_list]
        self.assertIn("price-to=50000", urls[1])
        self.assertIn("price-from=50001&price-to=100000", urls[2])
        self.assertEqual((result.total, result.complete), (5, True))

    def test_few_matches_are_one_page(self):
        self.assertEqual(site.parse_page(PAGE.replace("(522)", "(5)"))[2], 1)

    def test_layout_change(self):
        for text in ("<html></html>", "<h1>Kastenwagen (12)</h1>"):
            with self.assertRaises(base.LayoutError):
                site.parse_page(text)

    def test_details(self):
        self.fetch.return_value = DETAIL
        new = site.details({"url": site.BASE + "/tsp/ts-234-20-189", "description": "kort", "price": 1, "beds": 2})
        self.assertEqual((new["length_cm"], new["toilet"], new["mileage"], new["year"]), (541, 1, 58048, 2023))
        self.assertEqual(new["listed_at"], base.parse_date("04.12.2026"))
        self.assertIn("Webasto Standheizung", new["description"])
        self.assertNotIn("beds", new)
        self.assertNotIn("X-1", new["description"])
        self.assertEqual(site.details({"url": "https://example.com/tsp/1"}), {})


class YearBandsTest(unittest.TestCase):
    def test_bands(self):
        today = datetime.date(2027, 1, 1)
        self.assertEqual(site.year_bands(2020, today), BANDS)
        self.assertEqual(site.year_bands(2026, today), [(2026, None)])
        self.assertEqual(site.year_bands(2027, today), [(2027, None)])
        self.assertEqual(site.year_bands(None, today), [(None, None)])


if __name__ == "__main__":
    unittest.main()
