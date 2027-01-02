import json
import unittest
from pathlib import Path
from unittest import mock

from sources import viabovag
from sources.base import BlockedError, LayoutError

FIXTURES = Path(__file__).parent / "fixtures"
RESULTS = (FIXTURES / "viabovag_results.html").read_text(encoding="utf-8")
DETAIL = (FIXTURES / "viabovag_detail.html").read_text(encoding="utf-8")
LIMITS = {"year_from": 2020, "price_to": 100000, "countries": ["NL", "DE", "BE"]}


class ViaBovag(unittest.TestCase):
    def search(self, limits, pages, answers):
        with mock.patch.object(viabovag, "pause"), mock.patch.object(viabovag, "fetch", side_effect=answers) as fetch:
            return viabovag.search(limits, pages), [c.args[0] for c in fetch.call_args_list]

    def test_url_uses_path_filters(self):
        self.assertEqual(viabovag.build_url(LIMITS, 2), "https://www.viabovag.nl/kamperen/prijs-tot-en-met-100000/"
                         "bouwjaar-vanaf-2020/busmodel/voertuigsoort-camper/pagina-2")
        self.assertIn("/prijs-tot-en-met-90000/", viabovag.build_url({"price_to": 85000}))
        self.assertEqual(viabovag.build_url({}), viabovag.LINK)

    def test_results(self):
        listings, total = viabovag.parse_page(RESULTS)
        self.assertEqual((len(listings), total), (4, 322))
        hymer = next(x for x in listings if x["id"] == "viabovag:vb00003")
        self.assertEqual((hymer["price"], hymer["mileage"], hymer["year"]), (72990, 23419, 2021))
        self.assertEqual((hymer["make"], hymer["model"], hymer["version"]), ("Hymer", "Ayers Rock", "540"))
        self.assertEqual((hymer["gear"], hymer["fuel"], hymer["body"]), ("Automaat", "Diesel", "busmodel"))
        self.assertEqual((hymer["country"], hymer["seller_type"]), ("NL", "dealer"))
        self.assertIsNone(next(x for x in listings if "Boxlife" in x["title"])["mileage"])

    def test_search_stops_at_cap_and_is_incomplete(self):
        result, urls = self.search(LIMITS, 2, [RESULTS, RESULTS])
        self.assertEqual((len(result.listings), result.total, result.complete), (4, 322, False))
        self.assertTrue(urls[1].endswith("/pagina-2"))

    def test_search_complete_and_exact_price(self):
        page = RESULTS.replace('\\"count\\":322', '\\"count\\":4')
        result, urls = self.search({"price_to": 85000}, 5, [page])
        self.assertEqual((len(urls), result.complete), (1, True))
        self.assertTrue(all(x["price"] <= 85000 for x in result.listings))
        self.assertLess(len(result.listings), 4)

    def test_other_country_needs_no_request(self):
        result, urls = self.search({"countries": ["DE"]}, 3, [])
        self.assertEqual((result.listings, result.complete, urls), ([], True, []))

    @staticmethod
    def results(chosen="", options=()):
        """The fixture as the site sends it, with the filter for the van and, if given, the one chosen."""
        facets = [{"name": "CamperChassisBrand", "options": [{"name": n, "label": n, "count": c} for n, c in options]}]
        selected = [{"id": "CamperChassisBrand", "label": chosen}] if chosen else []
        extra = json.dumps({"selectedFacets": selected, "facets": facets}, separators=(",", ":"))
        return f"<script>self.__next_f.push([1,{json.dumps(extra)}])</script>" + RESULTS

    def test_full_scan_reads_the_van_filter(self):
        first = self.results(options=[("fiat", 4), ("citroen", 0), ("fiat-22-m-jet", 1)]).replace('\\"count\\":322', '\\"count\\":4')
        result, urls = self.search(LIMITS, 100, [first, self.results("Fiat")])
        self.assertEqual(urls[1:], [viabovag.build_url(LIMITS) + "/merk-voertuig-fiat"])
        self.assertEqual({x["chassis"] for x in result.listings}, {"Fiat"})

    def test_ignored_van_filter_or_error_labels_nothing(self):
        first = self.results(options=[("fiat", 4)]).replace('\\"count\\":322', '\\"count\\":4')
        for answer in (self.results(), self.results("Citroen"), "<html></html>"):
            result, _ = self.search(LIMITS, 100, [first, answer])
            self.assertEqual(len(result.listings), 4)
            self.assertFalse([x for x in result.listings if x.get("chassis")])
        with self.assertRaises(BlockedError):
            self.search(LIMITS, 100, [first, BlockedError("geweigerd")])

    def test_ordinary_scan_skips_the_van_filter(self):
        first = self.results(options=[("fiat", 4)]).replace('\\"count\\":322', '\\"count\\":4')
        self.assertEqual(len(self.search(LIMITS, viabovag.QUICK_PAGES, [first])[1]), 1)

    def test_chassis_make(self):
        for text, make in {"Citroen": "Citroën", "Fiat 2.2 m-jet": "Fiat", "MAN": "MAN", "Onbekend": "", "": "", None: ""}.items():
            self.assertEqual(viabovag.chassis_make(text), make)

    def test_errors(self):
        with self.assertRaises(LayoutError):
            viabovag.parse_page("<html></html>")
        with self.assertRaises(LayoutError):
            viabovag.parse_details("<html></html>")
        with self.assertRaises(BlockedError):
            self.search(LIMITS, 2, BlockedError("geweigerd"))

    def test_details(self):
        listing = next(x for x in viabovag.parse_page(RESULTS)[0] if x["id"] == "viabovag:vb00003")
        with mock.patch.object(viabovag, "fetch", return_value=DETAIL):
            new = viabovag.details(listing)
        self.assertEqual((new["length_cm"], new["beds"], new["power_hp"]), (540, 2, 140))
        self.assertEqual((new["toilet"], new["shower"], new["heating"]), (1, 1, 1))
        self.assertNotIn("solar", new)
        self.assertNotIn("roof", new)
        self.assertTrue(new["description"].startswith("Deze camper is zéér compleet.\nTotale lengte: 541 cm.\nVoorbeeldtekst & meer\n"))
        self.assertIn("Automerk camper: Fiat", new["description"])
        self.assertEqual(new["chassis"], "Fiat")
        self.assertNotIn("XX000X", new["description"])
        self.assertNotIn("verhuur", new["description"])

    def test_outdoor_shower_and_preparation_do_not_count(self):
        page = (DETAIL.replace("Douche & toilet", "Onbekend").replace("Zonnepaneel", "-"))
        for name in ("Douchevlonder", "Douche"):
            page = page.replace(f'\\"{name}\\"', '\\"Zonnepaneel-voorbereiding\\"')
        new = viabovag.parse_details(page)
        self.assertIsNone(new["shower"])
        self.assertIsNone(new["solar"])

    def test_details_ignores_foreign_address(self):
        with mock.patch.object(viabovag, "fetch") as fetch:
            self.assertEqual(viabovag.details({"url": "https://example.com/x"}), {})
        fetch.assert_not_called()


if __name__ == "__main__":
    unittest.main()
