import unittest
from pathlib import Path
from unittest import mock

from sources import gaspedaal
from sources.base import BlockedError, FetchError, LayoutError

FIXTURES = Path(__file__).parent / "fixtures"
CAMPER, VOLKSWAGEN, DUCATO = ((FIXTURES / f"gaspedaal_{n}.html").read_text(encoding="utf-8")
                              for n in ("camper", "volkswagen", "ducato"))
LIMITS = {"year_from": 2020, "price_to": 100000, "countries": ["NL", "DE", "BE"]}


class Gaspedaal(unittest.TestCase):
    def search(self, limits, pages, answer):
        with mock.patch.object(gaspedaal, "pause"), mock.patch.object(gaspedaal, "fetch", side_effect=answer) as fetch:
            result = gaspedaal.search(limits, pages)
        return result, [c.args[0].removeprefix(gaspedaal.BASE) for c in fetch.call_args_list]

    @staticmethod
    def site(url, name):
        if url.endswith("/camper") and url.count("/") == 3:
            return CAMPER
        return VOLKSWAGEN if "/volkswagen" in url else DUCATO

    def test_results(self):
        listings, total, _ = gaspedaal.parse_page(CAMPER)
        self.assertEqual((len(listings), total), (4, 842))
        for x in listings:
            self.assertRegex(x["id"], r"^gaspedaal:\d+$")
            self.assertRegex(x["url"], r"^https://www\.gaspedaal\.nl/[a-z0-9/-]+#\d+$")
            self.assertNotIn("redirect", x["url"])
            self.assertTrue(x["make"] and x["model"] and x["year"] and x["price"] and x["listed_at"])
            self.assertEqual((x["body"], x["seller_type"], x["city"]), ("Camper", "dealer", "Voorbeeldstad"))
            self.assertIn(x["gear"], ("Automaat", "Handgeschakeld", ""))

    def test_engine_size(self):
        self.assertIn(2287, [x.get("engine_cc") for x in gaspedaal.parse_page(CAMPER)[0]])
        for stated in ("$undefined", None, 2, 99999):
            ad = {"advertentieId": 1, "autogegevens": {"algemeen": {"merknaam": "Hymer"}, "motor": {"motorinhoud": stated}}}
            self.assertNotIn("engine_cc", gaspedaal.parse_ad(ad, {}))

    def test_undefined_values_stay_empty(self):
        ad = {"advertentieId": 1, "autogegevens": {"algemeen": {"merknaam": "Hymer", "modelnaam": "$undefined"}}}
        x = gaspedaal.parse_ad(ad, {})
        self.assertEqual((x["title"], x["model"], x["fuel"], x["price"], x["year"]), ("Hymer", "", "", None, None))

    def test_seller_name_only_for_dealers(self):
        def seller(portals):
            ad = {"advertentieId": 1, "portalen": portals, "aanbieder": {"aanbiedergegevens": {"naamsvermelding": "Voorbeeld"}}}
            x = gaspedaal.parse_ad(ad, {})
            return x["seller"], x["seller_type"]

        self.assertEqual(seller([{"portaalType": "other"}, {"portaalType": "dealer"}]), ("Voorbeeld", "dealer"))
        self.assertEqual(seller([{"portaalType": "other"}]), ("", ""))
        self.assertEqual(seller(None), ("", ""))

    def test_first_page_only_applies_limits(self):
        result, urls = self.search(LIMITS, 1, self.site)
        self.assertEqual(urls, ["/camper"])
        self.assertTrue(result.listings)
        self.assertTrue(all(x["year"] >= 2020 and x["price"] <= 100000 for x in result.listings))
        self.assertEqual((result.total, result.complete), (None, False))

    def test_paths_are_allowed_and_split(self):
        result, urls = self.search(LIMITS, 12, self.site)
        self.assertEqual(set(urls[1:3]), {"/fiat/ducato/camper", "/hymer"})
        self.assertIn("/volkswagen/camper", urls)
        self.assertIn("/volkswagen/california/camper", urls)
        self.assertEqual(len(urls), len(set(urls)))
        self.assertFalse([u for u in urls if "?" in u or "redirect" in u])
        self.assertFalse(result.complete)

    def test_missing_path_is_skipped_but_refusal_is_not(self):
        def missing(url, name):
            if url.endswith("/hymer"):
                raise FetchError("weg")
            return self.site(url, name)

        def refused(url, name):
            if url.endswith("/hymer"):
                raise BlockedError("geweigerd")
            return self.site(url, name)

        self.assertTrue(self.search(LIMITS, 4, missing)[0].listings)
        with self.assertRaises(BlockedError):
            self.search(LIMITS, 4, refused)

    def test_complete(self):
        page = CAMPER.replace('\\"totalResults\\":842', '\\"totalResults\\":4')
        result, urls = self.search({}, 5, [page])
        self.assertEqual((len(urls), result.total, result.complete), (1, 4, True))

    def test_layout_and_country(self):
        with self.assertRaises(LayoutError):
            gaspedaal.parse_page("<html></html>")
        result, urls = self.search({"countries": ["BE"]}, 2, [])
        self.assertEqual((result.complete, urls), (True, []))


if __name__ == "__main__":
    unittest.main()
