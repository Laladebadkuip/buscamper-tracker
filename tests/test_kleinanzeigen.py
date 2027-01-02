import pathlib
import unittest
from unittest import mock

from sources import base
from sources import kleinanzeigen as K

DIR = pathlib.Path(__file__).parent / "fixtures"
LIST = (DIR / "kleinanzeigen_list.html").read_text(encoding="utf-8")
DETAIL = (DIR / "kleinanzeigen_detail.html").read_text(encoding="utf-8")
LIMITS = {"year_from": 2020, "price_to": 100000, "countries": ["NL", "DE", "BE"]}


class ListPage(unittest.TestCase):
    def setUp(self):
        items, self.ids, self.total = K.parse_page(LIST)
        self.items = {x["id"].split(":")[1]: x for x in items}

    def test_counts_and_skips_rentals_and_wanted_ads(self):
        self.assertEqual((len(self.ids), self.total), (7, 19440))
        self.assertEqual(sorted(self.items), ["1001", "1002", "1003", "1006", "1007"])

    def test_private_advert(self):
        x = self.items["1001"]
        self.assertEqual((x["price"], x["year"], x["city"], x["country"]), (51900, 2022, "Musterstadt", "DE"))
        self.assertEqual(x["url"], "https://www.kleinanzeigen.de/s-anzeige/carado-cv540/1001-220-1")
        self.assertTrue(x["image"].endswith("rule=$_59.AUTO"))
        self.assertIn("4000€", x["description"])
        self.assertTrue(x["listed_at"])

    def test_dealer_and_dates(self):
        x = self.items["1002"]
        self.assertEqual((x["seller"], x["seller_type"]), ("Muster Caravaning GmbH", "dealer"))
        self.assertEqual(x["listed_at"], base.parse_date("18.12.2026"))

    def test_unknown_values_stay_empty(self):
        self.assertIsNone(self.items["1007"]["price"])
        self.assertIsNone(self.items["1007"]["listed_at"])

    def test_no_guesses_from_text(self):      # "41.500 km", "Zahnriemen bei 120.000 km", "Bj. 2002"
        self.assertEqual({x["mileage"] for x in self.items.values()}, {None})
        self.assertIsNone(self.items["1003"]["year"])

    def card(self, title, snippet="Kastenwagen", price="45.000 €"):
        return K.parse_page(f'''<article data-adid="1" data-href="/s-anzeige/x/1-220-1"><h3>{title}</h3><p>{snippet}</p>
            <p>{price}</p></article>''')[0]

    def test_longer_text_from_the_picture_data(self):
        def text(data):
            return self.card("Camper", f'Kurz</p><script type="application/ld+json">{data}</script><p>')[0]["description"]

        self.assertEqual(text('{"description": "Kurz und lang, Basis Citroën Jumper"}'), "Kurz und lang, Basis Citroën Jumper")
        for broken in ("{", "[]", '{"description": null}', '{"description": "K"}'):
            self.assertEqual(text(broken), "Kurz")

    def test_sale_adverts_are_kept(self):
        for title in ("Fiat Ducato, nie vermietet", "Pössl, nicht vermietet", "Ehemaliger Mietwagen Hymer", "Neuer Besitzer gesucht",
                      "Camper: Liebhaber gesucht", "Suche neuen Besitzer für Camper", "Camper aus Vermietung"):
            for price in ("45.000 €", "VB"):
                self.assertEqual(len(self.card(title, price=price)), 1, title)
        for snippet in ("Wurde nie vermietet", "Ehemaliger Mietwagen", "nicht zu vermieten"):
            self.assertEqual(len(self.card("Camper", snippet, "VB")), 1, snippet)

    def test_rentals_and_wanted_are_dropped(self):
        for title in ("Camper zu vermieten", "Wohnmobil mieten", "Ich vermiete ein Wohnmobil", "Suche Camper", "Wohnmobil gesucht"):
            self.assertEqual(self.card(title, price="99 €"), [], title)
        self.assertEqual(self.card("Camper", "ab 99 € pro Tag", "99 €"), [])

    def test_empty_page_needs_a_clear_statement(self):
        self.assertEqual(K.parse_page("<p>Es wurden leider keine Ergebnisse für <b>x</b> gefunden.</p>"), ([], set(), 0))
        for page in ("<p>Du hast keine Anzeigen auf der Merkliste</p>", "<p>1 - 25 von 19.440 Kastenwagen</p>"):
            with self.assertRaises(base.LayoutError):
                K.parse_page(page)

    def test_changed_layout(self):
        with self.assertRaises(base.LayoutError):
            K.parse_page("<html><body>Hallo</body></html>")


class Search(unittest.TestCase):
    def run_search(self, pages, page=LIST, limits=LIMITS):
        with mock.patch.object(base, "fetch", return_value=page) as fetch, mock.patch.object(base, "pause"):
            return K.search(limits, pages), [c.args[0] for c in fetch.call_args_list]

    def test_year_and_price_are_checked_here(self):
        result, _ = self.run_search(1, LIST.replace("19.440", "7"))
        self.assertEqual([x["id"][-4:] for x in result.listings], ["1001", "1002", "1003", "1007"])
        self.assertTrue(result.complete)

    def test_short_page_is_not_complete(self):
        for page in (LIST, LIST.replace("1 - 25 von 19.440", ""), LIST.replace("19.440", "8")):
            result, urls = self.run_search(3, page)
            self.assertFalse(result.complete)
            self.assertIsNone(result.total)
            self.assertNotIn("seite:", "".join(urls))      # that query stops, the brands go on

    def test_paging_respects_robots(self):
        with mock.patch.object(K, "PAGE_SIZE", 7):
            result, urls = self.run_search(200)
        self.assertEqual(len(urls), 5 * (1 + len(K.BRANDS)))
        self.assertEqual(urls[1], "https://www.kleinanzeigen.de/s-wohnwagen-mobile/kastenwagen/seite:2/c220+wohnwagen_mobile.art_s:kastenwagen")
        self.assertTrue(urls[5].endswith("+wohnwagen_mobile.marke_s:fiat"))
        self.assertFalse([u for u in urls if any(w in u for w in ("seite:6", "preis:", "sortierung:", "ez_i", "anbieter:"))])
        self.assertFalse(result.complete)

    def test_other_country(self):
        result, urls = self.run_search(2, limits=dict(LIMITS, countries=["NL"]))
        self.assertEqual((result.listings, urls), ([], []))


class Details(unittest.TestCase):
    def test_fields(self):
        d = K.parse_details(DETAIL, {"title": "Carado CV540 Pro Aufstelldach", "year": 2022, "mileage": None})
        self.assertIn("Truma Combi 6", d.pop("description"))
        self.assertEqual(d, {"body": "Kastenwagen", "make": "Carado", "mileage": 41500, "seller_type": "private"})

    def test_dates_and_mileage_in_text_survive(self):
        page = DETAIL.replace("Gepflegter", "TÜV bis 01-05-2027, EZ 03-2022 45.000 km, gepflegter")
        self.assertIn("01-05-2027, EZ 03-2022 45.000 km", K.parse_details(page, {})["description"])

    def test_disallowed_address_is_not_read(self):
        with mock.patch.object(base, "fetch") as fetch:
            self.assertEqual(K.details({"url": K.BASE + "/s-anzeige/camper2go-bus/1-220-1"}), {})
        fetch.assert_not_called()

    def test_removed_advert(self):
        with self.assertRaises(base.LayoutError):
            K.parse_details("<html></html>", {})


if __name__ == "__main__":
    unittest.main()
