import pathlib
import unittest
from unittest import mock

from sources import base
from sources import camperscaravans as C

DIR = pathlib.Path(__file__).parent / "fixtures"
LIST = (DIR / "camperscaravans_list.html").read_text(encoding="utf-8")
DETAIL = (DIR / "camperscaravans_detail.html").read_text(encoding="utf-8")
LIMITS = {"year_from": 2020, "price_to": 100000, "countries": ["NL", "DE", "BE"]}


class ListPage(unittest.TestCase):
    def test_fields(self):
        items, total = C.parse_page(LIST)
        self.assertEqual((len(items), total), (2, 879))      # the paid "blikvanger" is skipped
        a, b = items
        self.assertEqual((a["price"], a["year"], a["mileage"], a["length_cm"]), (64900, 2022, 38959, 541))
        self.assertEqual((a["seller"], a["seller_type"], a["city"], a["country"]),
                         ("Voorbeeld Campers B.V.", "dealer", "Voorbeeldstad", ""))
        self.assertIn("free-540-%7C-hefdak/00000000", a["url"])
        self.assertTrue(a["image"].startswith("https://www.camperscaravans.nl/ccimg/"))
        self.assertEqual((b["price"], b["mileage"], b["length_cm"]), (None, 0, None))
        self.assertEqual((b["seller"], b["seller_type"]), ("", "private"))
        self.assertIn("citro%C3%ABn", b["url"])

    def test_changed_layout(self):
        for page in ("<html></html>", "<p>12 advertenties gevonden</p>"):
            with self.assertRaises(base.LayoutError):
                C.parse_page(page)

    def test_no_results(self):
        self.assertEqual(C.parse_page("<p>0 advertenties gevonden</p>"), ([], 0))


class Search(unittest.TestCase):
    def run_search(self, pages, page=LIST, limits=LIMITS):
        with mock.patch.object(base, "fetch", return_value=page) as fetch, mock.patch.object(base, "pause"):
            return C.search(limits, pages), [c.args[0] for c in fetch.call_args_list]

    def test_filters_and_cap(self):
        result, urls = self.run_search(2)
        self.assertEqual(urls[1], "https://www.camperscaravans.nl/rubriek/campers?zUitvoering=Buscamper"
                                  "&orderby=advcreated-desc&bouwjaar_van=2020&prijs_tot=100000&page=2")
        self.assertEqual((result.total, result.complete, len(result.listings)), (879, False, 2))

    def test_complete_counts_distinct_adverts_before_filtering(self):
        result, urls = self.run_search(9, LIST.replace("879", "2"), dict(LIMITS, price_to=1000))
        self.assertEqual((len(urls), len(result.listings), result.complete), (1, 1, True))

    def test_last_page_with_missing_adverts_is_not_complete(self):
        result, urls = self.run_search(9, LIST.replace("879", "30"))      # page 2 repeats page 1
        self.assertEqual((len(urls), result.complete), (2, False))

    def test_other_country(self):
        self.assertEqual(self.run_search(2, limits=dict(LIMITS, countries=["DE"]))[1], [])


class Details(unittest.TestCase):
    def test_fields(self):
        d = C.parse_details(DETAIL, {"title": "Hymer Free 540", "body": "Buscamper", "year": 2022})
        text = d.pop("description")
        self.assertEqual(d, {
            "make": "Hymer", "model": "Free 540", "fuel": "Diesel", "gear": "Automaat", "power_hp": 140, "length_cm": 541,
            "mileage": 38959, "beds": 4, "toilet": 1, "solar": 1,
            "country": "NL"})
        self.assertNotIn("te koop op", text)

    def test_field_that_says_no(self):
        self.assertEqual(C.parse_details(DETAIL.replace("Cassettetoilet", "Nee"), {})["toilet"], 0)

    def test_dates_and_mileage_in_text_survive(self):
        page = DETAIL.replace("Compacte", "APK tot 01-05-2027, 03-2022 45.000 km, compacte")
        self.assertIn("APK tot 01-05-2027, 03-2022 45.000 km", C.parse_details(page, {})["description"])

    def test_removed_advert(self):
        with self.assertRaises(base.LayoutError):
            C.parse_details("<html></html>", {})


if __name__ == "__main__":
    unittest.main()
