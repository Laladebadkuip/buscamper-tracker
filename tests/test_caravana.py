import pathlib
import unittest
from unittest import mock

from sources import base
from sources import caravana as C

DIR = pathlib.Path(__file__).parent / "fixtures"
LIST = (DIR / "caravana_list.html").read_text(encoding="utf-8")
DETAIL = (DIR / "caravana_detail.html").read_text(encoding="utf-8")
LIMITS = {"year_from": 2020, "price_to": 100000, "countries": ["NL", "DE", "BE"]}


class ListPage(unittest.TestCase):
    def test_fields(self):
        items, total = C.parse_page(LIST)
        self.assertEqual((len(items), total), (3, 1367))
        a, b, _ = items
        self.assertEqual((a["price"], a["year"], a["mileage"], a["length_cm"], a["power_hp"]), (58900, 2026, 11323, 541, 140))
        self.assertEqual((a["make"], a["model"], a["title"], a["body"]), ("Etrusco", "CV 540", "Etrusco CV 540", "Kastenwagen"))
        self.assertEqual((a["city"], a["country"], a["seller"], a["seller_type"], a["gear"], a["beds"], a["seats"]),
                         ("Musterstadt", "DE", "Beispiel Caravaning GmbH", "dealer", "handgeschakeld", 4, 4))
        self.assertTrue(a["image"].startswith("https://api.caravana.de/media/vehicles/"))
        self.assertEqual(a["url"], "https://www.caravana.de/wohnmobil/etrusco/cv-serie/etrusco-cv-540-db-000001")   # from the page
        self.assertEqual(b["url"], "https://www.caravana.de/wohnmobil/vantourer/urban/vantourer-urban-prime-000002")   # built
        self.assertEqual((b["length_cm"], b["image"], b["body"]), (514, None, "Urban Camper"))

    def test_chassis(self):
        self.assertEqual([x["chassis"] for x in C.parse_page(LIST)[0]], ["", "Mercedes", ""])
        v = {"engine": {"chassis": "", "details": "Citroën Jumper 2,2 Blue HDI - 120 PS"}}      # only on advert pages
        found = C._common(v)
        self.assertEqual((found["chassis"], found["description"]), ("Citroën", "Motor: Citroën Jumper 2,2 Blue HDI - 120 PS"))

    def test_open_fields_stay_unknown(self):
        c = C.parse_page(LIST)[0][2]
        for key in ("price", "year", "mileage", "length_cm", "beds", "seats"):
            self.assertIsNone(c[key], key)
        self.assertEqual((c["gear"], c["country"], c["description"]), ("", "", ""))

    def test_slug(self):
        self.assertEqual([C._slug(x) for x in ("L!VE WAVE", "Bürstner", "Van first class - two rooms")],
                         ["l-ve-wave", "buerstner", "van-first-class-two-rooms"])

    def test_changed_layout(self):
        data = '<script id="__NEXT_DATA__" type="application/json">{}</script>'
        for page in ("<html></html>", data.replace("{}", '{"props":{"pageProps":{}}}'),
                     data.replace("{}", '{"props":{"pageProps":{"totalItems":1,"vehicles":[{}]}}}')):
            with self.assertRaises(base.LayoutError):
                C.parse_page(page)


class Search(unittest.TestCase):
    def run_search(self, pages, page=LIST, limits=LIMITS):
        with mock.patch.object(base, "fetch", return_value=page) as fetch, mock.patch.object(base, "pause") as pause:
            result = C.search(limits, pages)
        self.assertTrue(all(c.args[0] >= 2 for c in pause.call_args_list))        # crawl-delay in robots.txt
        return result, [c.args[0] for c in fetch.call_args_list]

    def test_filters_and_cap(self):
        result, urls = self.run_search(2)
        self.assertEqual(urls[1], "https://www.caravana.de/wohnmobil?typeof=Kastenwagen&typeof=Urban+Camper&condition=USED"
                                  "&registrationYearFrom=2020&priceTo=100000&sort=createdAt&order=desc&limit=36&page=2")
        self.assertEqual((result.total, result.complete, len(result.listings)), (1367, False, 3))

    def test_last_page(self):
        result, urls = self.run_search(9, LIST.replace("1367", "40"))
        self.assertEqual((len(urls), result.complete), (2, True))

    def test_limits_are_checked_again(self):
        result, _ = self.run_search(1, limits=dict(LIMITS, price_to=55000))
        self.assertNotIn(58900, [x["price"] for x in result.listings])

    def test_empty_page_in_the_middle(self):
        empty = '<script id="__NEXT_DATA__">{"props":{"pageProps":{"totalItems":90,"vehicles":[]}}}</script>'
        with self.assertRaises(base.LayoutError):
            self.run_search(3, empty)

    def test_other_country(self):
        self.assertEqual(self.run_search(2, limits=dict(LIMITS, countries=["NL"]))[1], [])


class Details(unittest.TestCase):
    def test_fields(self):
        listing = C.parse_page(LIST)[0][0]
        d = C.parse_details(DETAIL, listing)
        text = d.pop("description")
        self.assertEqual(d.pop("listed_at"), base.parse_date("2026-12-15"))
        self.assertEqual(d, {"chassis": "Fiat", "version": "Solar+Navi", "fuel": "diesel", "toilet": 1, "solar": 1, "heating": 1, "roof": "hefdak"})
        for part in ("Basisfahrzeug: Fiat Ducato", "Ausstattung: ", "Schlafdach schwarz", "Länge 541 cm, 140 PS"):
            self.assertIn(part, text)
        for private in ("000000", "beispiel.example", "<"):
            self.assertNotIn(private, text)

    def test_removed_or_other_advert(self):
        with self.assertRaises(base.LayoutError):
            C.parse_details("<html></html>", {})
        with self.assertRaises(base.LayoutError):
            C.parse_details(DETAIL, {"id": "caravana:other"})


if __name__ == "__main__":
    unittest.main()
