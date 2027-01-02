import json
import pathlib
import unittest
import urllib.parse
from unittest import mock

from sources import autoscout24 as site
from sources import base

FIXTURES = pathlib.Path(__file__).parent / "fixtures"
LIMITS = {"year_from": 2020, "price_to": 100000, "countries": ["NL", "DE", "BE"]}


def load(name):
    return json.loads((FIXTURES / name).read_text("utf-8"))


def page(props):
    return f'<script id="__NEXT_DATA__" type="application/json">{json.dumps({"props": {"pageProps": props}})}</script>'


class AutoScout24Test(unittest.TestCase):
    def setUp(self):
        for target in ("fetch", "pause"):
            patcher = mock.patch.object(base, target)
            setattr(self, target, patcher.start())
            self.addCleanup(patcher.stop)

    def serve(self, caravans, cars):
        self.fetch.side_effect = lambda url, name: page(caravans if "/lst-caravan" in url else cars)

    def test_url(self):
        url = urllib.parse.urlsplit(site.build_url(site.SECTIONS[0], LIMITS, 3))
        query = dict(urllib.parse.parse_qsl(url.query))
        self.assertEqual(url.path, "/lst-caravan")
        self.assertEqual(query, {"atype": "N", "body": "204", "sort": "age", "desc": "1", "cy": "NL,D,B",
                                 "fregfrom": "2020", "priceto": "100000", "page": "3"})

    def test_urls_allowed_by_robots(self):
        for section in site.SECTIONS:
            path = site.build_url(section, LIMITS).removeprefix(site.BASE)
            self.assertFalse(path.startswith(("/lst?", "/lst/?", "/lst-moto")), path)

    def test_campers(self):
        items, total, pages = site.parse_page(page(load("autoscout24.json")))
        self.assertEqual((total, pages, len(items)), (2984, 151, 3))
        ford, new, sunlight = items
        self.assertEqual((ford["price"], ford["year"], ford["country"], ford["beds"]), (66590, 2026, "DE", None))
        self.assertIn("Nugget", ford["title"])
        self.assertIsNone(new["year"])
        self.assertEqual(new["beds"], 2)
        self.assertEqual((sunlight["title"], sunlight["make"], sunlight["mileage"], sunlight["beds"], sunlight["power_hp"]),
                         ("Sunlight Cliff 600", "Sunlight", 6800, 4, 140))
        self.assertEqual((sunlight["seller"], sunlight["seller_type"]), ("Voorbeeld Campers 3", "dealer"))
        self.assertTrue(sunlight["url"].startswith("https://www.autoscout24.com/offers/"))
        self.assertTrue(sunlight["image"].endswith("/720x540.webp"))

    def test_engine_size(self):
        items = site.parse_page(page(load("autoscout24.json")))[0]
        self.assertEqual(items[0]["engine_cc"], 1996)
        self.assertEqual([site.engine_cc(x) for x in ("2,179 cc", 2287, "2.2", "0 cc", None)], [2179, 2287, None, None, None])

    def test_van_make(self):
        for text, make in (("VW Crafter", "Volkswagen"), ("FIAT", "Fiat"), ("Citroen Jumper", "Citroën"), ("Knaus", ""),
                           ("Fiat Ducato / Citroën Jumper", ""), ("Karmann", ""), (None, "")):
            self.assertEqual(site.van_make(text), make, text)

    def test_details_name_the_van(self):
        for fields, chassis in (({"hsnTsn": "3001/BAN", "rawDisplacementInCCM": 2179}, "Citroën"), ({"hsnTsn": "9999/000"}, ""),
                                ({"hsnTsn": None, "chassisManufacturerName": ""}, ""), ({"chassisManufacturerName": "Ford"}, "Ford")):
            advert = load("autoscout24_detail.json")
            advert["listingDetails"]["vehicle"].update(fields)
            new = site.parse_details(page(advert))
            self.assertEqual((new["chassis"], new["engine_cc"]), (chassis, fields.get("rawDisplacementInCCM")))

    def test_private_seller_name_is_not_stored(self):
        raw = load("autoscout24.json")["listings"][0]
        raw["seller"] = {"type": "Private", "contactName": "Jan Voorbeeld"}
        item = site.parse_listing(raw)
        self.assertEqual((item["seller"], item["seller_type"]), ("Particulier", "private"))
        self.assertNotIn("Jan", json.dumps(item))

    def test_search_reads_all_sections(self):
        caravans = dict(load("autoscout24.json"), numberOfResults=3, numberOfPages=1)
        self.serve(caravans, load("autoscout24_cars.json"))
        result = site.search(LIMITS, 5)
        self.assertEqual(self.fetch.call_count, 4)
        self.assertEqual(self.pause.call_count, 3)
        self.assertEqual((len(result.listings), result.total, result.complete), (4, 6, True))
        self.assertEqual(result.listings[-1]["title"], "Volkswagen T6.1 California")

    def test_search_incomplete(self):
        self.serve(load("autoscout24.json"), load("autoscout24_cars.json"))
        self.assertFalse(site.search(LIMITS, 2).complete)
        self.serve(dict(load("autoscout24.json"), numberOfResults=5000, numberOfPages=1), load("autoscout24_cars.json"))
        self.assertFalse(site.search(LIMITS, 2).complete)

    def test_no_results(self):
        empty = {"listings": [], "numberOfResults": 0, "numberOfPages": 0}
        self.serve(empty, empty)
        result = site.search(LIMITS, 3)
        self.assertEqual((result.listings, result.total, result.complete), ([], 0, True))

    def test_layout_change(self):
        for text in ("<html></html>", page({"something": 1})):
            with self.assertRaises(base.LayoutError):
                site.parse_page(text)

    def test_details(self):
        self.fetch.return_value = page(load("autoscout24_detail.json"))
        listing = site.parse_page(page(load("autoscout24.json")))[0][2]
        new = site.details(listing)
        self.assertEqual((new["length_cm"], new["toilet"], new["heating"]), (599, 1, 1))
        self.assertNotIn("shower", new)
        self.assertNotIn("beds", new)       # already known
        self.assertIn("Länge: 599cm\n4 Schlafplätze (2 im Aufstelldach)", new["description"])
        self.assertIn("Awning", new["description"])
        self.assertEqual(new["listed_at"], base.parse_date("2026-12-29"))

    def test_details_skips_disallowed_urls(self):
        self.assertEqual(site.details({"url": "https://www.autoscout24.com/offers/-1234"}), {})
        self.assertEqual(site.details({"url": "https://example.com/offers/x"}), {})
        self.fetch.assert_not_called()


if __name__ == "__main__":
    unittest.main()
