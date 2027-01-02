"""Offline tests for the Marktplaats and 2dehands readers. Fixtures keep the real structure with fictional adverts."""
import copy
import json
import pathlib
import unittest
from unittest import mock

from sources import _adevinta, marktplaats, twodehands
from sources.base import BlockedError, LayoutError

FIXTURES = pathlib.Path(__file__).parent / "fixtures"
LIMITS = {"year_from": 2020, "price_to": 100000, "countries": ["NL", "DE", "BE"]}


def load(name):
    return json.loads((FIXTURES / f"{name}.json").read_text(encoding="utf-8"))


def html(found):
    data = {"props": {"pageProps": {"searchRequestAndResponse": found}}}
    return f'<html><script id="__NEXT_DATA__" type="application/json">{json.dumps(data)}</script></html>'


def run(module, pages, limits=LIMITS, max_pages=5):
    """Search with fetch replaced by the given pages. Returns the result and the requested URLs."""
    with mock.patch("sources.base.fetch", side_effect=pages) as fetch, mock.patch("sources.base.pause"):
        result = module.search(limits, max_pages)
    return result, [c.args[0] for c in fetch.call_args_list]


class MarktplaatsSearch(unittest.TestCase):
    def setUp(self):
        self.result, self.urls = run(marktplaats, [html(load("marktplaats"))])
        self.by_id = {x["id"]: x for x in self.result.listings}

    def test_uses_allowed_page(self):
        self.assertEqual(self.urls, ["https://www.marktplaats.nl/l/caravans-en-kamperen/campers/"
                                     "f/buscamper-of-camperbus/11538/"])
        self.assertNotIn("/lrp/api", self.urls[0])

    def test_limits_keep_unknown_values(self):
        # 4 is too old, 5 too expensive, 6 in France; 2 has no year and 3 no price.
        self.assertEqual(sorted(self.by_id), [f"marktplaats:m100000000{n}" for n in (1, 2, 3)])
        self.assertEqual((self.result.total, self.result.complete), (6, True))

    def test_full_advert(self):
        x = self.by_id["marktplaats:m1000000001"]
        want = {"price": 68950, "year": 2023, "mileage": 21500, "make": "Hymer", "fuel": "Diesel", "gear": "Automaat",
                "beds": 4, "toilet": 1, "shower": 1, "heating": 1, "solar": None, "roof": "hefdak", "country": "NL",
                "seller": "Voorbeeld Campers B.V.", "seller_type": "dealer", "body": "Buscamper of Camperbus",
                "length_cm": None}
        self.assertEqual({k: x[k] for k in want}, want)
        self.assertTrue(x["image"].startswith("https://"))
        self.assertIn("541 cm", x["description"])
        self.assertIn("dwarsbed", x["description"])
        self.assertIn("Merk motor: Fiat", x["description"])
        self.assertNotIn("5 tot 6 meter", x["description"])
        self.assertIsNone(x["listed_at"])       # promoted: the date shown is not the placing date

    def test_sparse_private_advert(self):
        x = self.by_id["marktplaats:m1000000002"]
        self.assertEqual(x["price"], 24950)
        self.assertEqual((x["seller"], x["seller_type"]), ("", "private"))
        self.assertEqual(x["make"], "")
        for k in ("year", "mileage", "beds", "toilet", "shower", "heating", "image"):
            self.assertIsNone(x[k], k)
        self.assertIsNotNone(x["listed_at"])

    def test_bids_have_no_price(self):
        x = self.by_id["marktplaats:m1000000003"]
        self.assertIsNone(x["price"])
        self.assertEqual((x["seller"], x["seller_type"]), ("", ""))


class Paging(unittest.TestCase):
    def pages(self, total, counts):
        ad, out, n = load("marktplaats")["listings"][0], [], 0
        for count in counts:
            found = dict(load("marktplaats"), totalResultCount=total, listings=[])
            for _ in range(count):
                n += 1
                found["listings"].append(dict(copy.deepcopy(ad), itemId=f"m{n}"))
            out.append(html(found))
        return out

    def test_reads_to_the_last_page(self):
        result, urls = run(marktplaats, self.pages(65, [30, 30, 5]))
        self.assertEqual((len(result.listings), result.complete), (65, True))
        self.assertTrue(urls[2].endswith("/11538/p/3/"))

    def test_page_limit_is_incomplete(self):
        result, urls = run(marktplaats, self.pages(65, [30, 30, 5]), max_pages=2)
        self.assertEqual((len(result.listings), result.total, result.complete, len(urls)), (60, 65, False, 2))

    def test_empty_page_before_the_end_is_incomplete(self):
        result, _ = run(marktplaats, self.pages(65, [30, 0]))
        self.assertFalse(result.complete)

    def test_repeated_advert_is_kept_once(self):
        page = self.pages(60, [30])[0]
        result, _ = run(marktplaats, [page, page])
        self.assertEqual((len(result.listings), result.complete), (30, False))

    def test_short_page_in_the_middle_is_incomplete(self):
        result, urls = run(marktplaats, self.pages(90, [30, 3, 30]))
        self.assertEqual((len(result.listings), result.complete, len(urls)), (63, False, 3))

    def test_one_missed_advert_is_incomplete(self):
        result, _ = run(marktplaats, self.pages(60, [30, 29]))
        self.assertEqual((len(result.listings), result.complete), (59, False))

    def test_latest_total_counts(self):
        first, last = self.pages(60, [30, 0])[0], self.pages(59, [30, 29])[1]
        self.assertTrue(run(marktplaats, [first, last])[0].complete)

    def test_adverts_outside_the_limits_count_as_read(self):
        result, _ = run(marktplaats, self.pages(35, [30, 5]), dict(LIMITS, price_to=1000))
        self.assertEqual((result.listings, result.complete), ([], True))

    def test_unknown_total_is_incomplete(self):
        self.assertFalse(run(marktplaats, self.pages(None, [5]))[0].complete)

    def test_no_matches(self):
        result, _ = run(marktplaats, self.pages(0, [0]))
        self.assertEqual((result.listings, result.total, result.complete), ([], 0, True))


class OtherEngines(unittest.TestCase):
    def pages(self, **second):
        ad = load("marktplaats")["listings"][0]
        plain = [dict(ad, itemId=f"m{n}", attributes=[], extendedAttributes=[]) for n in (1, 2)]
        first = dict(load("marktplaats"), totalResultCount=2, listings=plain)
        request = {"attributesById": [_adevinta.BUS_ID, _adevinta.OTHER_ENGINE_ID]}
        return [html(first), html(dict(first, **{"searchRequest": request, "totalResultCount": 1, "listings": plain[1:], **second}))]

    def engines(self, pages, max_pages=100):
        result, urls = run(marktplaats, pages, max_pages=max_pages)
        self.assertTrue(result.complete)
        return [x.get("engine_make") for x in result.listings], urls

    def test_full_scan_asks_the_filter(self):
        engines, urls = self.engines(self.pages())
        self.assertEqual((engines, len(urls)), ([None, "other"], 2))
        self.assertTrue(urls[1].startswith("https://www.marktplaats.nl/l/caravans-en-kamperen/campers/f/buscamper-of-camperbus+overige-merken+possl"))
        self.assertIn("/11538+14138+11535+", urls[1])

    def test_ignored_filter_or_error_changes_nothing(self):
        self.assertEqual(self.engines(self.pages(searchRequest={"attributesById": [_adevinta.BUS_ID]}))[0], [None, None])
        self.assertEqual(self.engines([self.pages()[0], "<html></html>"])[0], [None, None])

    def test_ordinary_scan_skips_it(self):
        self.assertEqual(len(self.engines(self.pages()[:1], max_pages=4)[1]), 1)

    def test_shown_engine(self):
        self.assertEqual(_adevinta.engine_make({"engineBrand": ["Overige merken"]}), "other")
        self.assertEqual(_adevinta.engine_make({"engineBrand": ["Fiat"]}), "Fiat")
        self.assertEqual(_adevinta.engine_make({}), "")


class Problems(unittest.TestCase):
    def test_layout_changes(self):
        lost_filter = dict(load("marktplaats"), searchRequest={"attributesById": []})
        for page in ("<html></html>", html({}), html(lost_filter), html(dict(load("marktplaats"), listings=[])),
                     html(dict(load("marktplaats"), listings=[{"x": 1}]))):
            with self.subTest(page=page[:80]), self.assertRaises(LayoutError):
                run(marktplaats, [page])

    def test_refusal_is_passed_on(self):
        with self.assertRaises(BlockedError):
            run(marktplaats, [BlockedError("geweigerd")])


class TwodehandsSearch(unittest.TestCase):
    def test_search(self):
        result, urls = run(twodehands, [html(load("twodehands"))])
        self.assertEqual(urls, ["https://www.2dehands.be/l/caravans-en-kamperen/mobilhomes/"
                                "f/buscamper-of-camperbus/11538/"])
        a, b, c = result.listings
        self.assertEqual((a["id"], a["price"], a["country"], a["beds"], a["seller_type"]),
                         ("twodehands:m2000000001", 53500, "BE", 2, "dealer"))
        self.assertEqual((b["price"], b["country"]), (None, "BE"))
        self.assertEqual(c["country"], "")      # abroad, country not stated

    def test_named_countries(self):
        found = load("twodehands")
        for name, code in {"Zweden": "SE", "Tsjechië": "CZ", "Hongarije": "HU", "België": "BE", "Belgie": "BE",
                           "Italië": "IT", "Duitsland": "DE", "Marokko": "XX", None: ""}.items():
            with self.subTest(name=name):
                ad = dict(found["listings"][0], location={"countryName": name, "abroad": True})
                listing = _adevinta.parse_listing(ad, key="x", base_url="", country="BE")
                self.assertEqual(listing["country"], code)
                self.assertEqual(_adevinta.within(listing, LIMITS), code in ("BE", "DE", ""))

    def test_country_limit(self):
        result, _ = run(twodehands, [html(load("twodehands"))], dict(LIMITS, countries=["NL"]))
        self.assertEqual([x["country"] for x in result.listings], [""])


class Details(unittest.TestCase):
    def setUp(self):
        self.listing = next(x for x in run(marktplaats, [html(load("marktplaats"))])[0].listings
                            if x["id"].endswith("2"))

    def test_only_new_fields(self):
        with mock.patch("sources.base.fetch", return_value=load("marktplaats_detail")["html"]):
            new = marktplaats.details(self.listing)
        text = new.pop("description")
        self.assertEqual(new, {"year": 2021, "mileage": 48500, "fuel": "Diesel", "gear": "Handgeschakeld", "beds": 2,
                               "toilet": 1, "shower": 1, "roof": "hefdak", "engine_make": "Fiat"})
        self.assertIn("Totale lengte: 5.410mm.\nZonnepaneel 200 Wp", text)
        self.assertIn("Interieur: Boiler, Douche", text)

    def test_forbidden_or_foreign_urls_are_not_fetched(self):
        with mock.patch("sources.base.fetch") as fetch:
            for url in (self.listing["url"] + "?c=abc", "https://example.com/v/x"):
                self.assertEqual(marktplaats.details(dict(self.listing, url=url)), {})
        fetch.assert_not_called()

    def test_unreadable_page(self):
        with self.assertRaises(LayoutError):
            _adevinta.parse_details("<html></html>", self.listing, "Marktplaats")


if __name__ == "__main__":
    unittest.main()
