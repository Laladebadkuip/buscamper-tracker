import pathlib
import unittest
from unittest import mock

from sources import base
from sources import campergallery as S

DIR = pathlib.Path(__file__).parent / "fixtures"
LIST = (DIR / "campergallery_list.html").read_text(encoding="utf-8")
DETAIL = (DIR / "campergallery_detail.html").read_text(encoding="utf-8")
LIMITS = {"year_from": 2020, "price_to": 100000, "countries": ["NL", "DE", "BE"]}


def run_search(pages, limits=LIMITS):
    with mock.patch.object(base, "fetch", return_value=LIST) as fetch, mock.patch.object(base, "pause"):
        return S.search(limits, pages), [c.args[0] for c in fetch.call_args_list]


class Common(unittest.TestCase):
    def test_changed_layout(self):
        with self.assertRaises(base.LayoutError):
            S.parse_page("<html></html>")
        with self.assertRaises(base.LayoutError):
            S.parse_details("<html></html>", {})

    def test_other_country(self):
        self.assertEqual(run_search(2, dict(LIMITS, countries=["DE"]))[1], [])


class ListPage(unittest.TestCase):
    def test_fields(self):
        items, cards, last = S.parse_page(LIST)
        self.assertEqual((len(items), cards, last), (3, 4, 2))      # the sold camper is skipped
        a, b, _ = items
        self.assertEqual((a["id"], a["price"], a["year"], a["mileage"], a["gear"], a["beds"]),
                         ("campergallery:900001", 72900, 2021, 42100, "Automaat", 4))
        self.assertEqual((b["price"], b["gear"], b["beds"]), (77900, "Handgeschakeld", None))      # the offer, not the old price

    def test_pages_and_limits(self):
        result, urls = run_search(5)
        self.assertEqual((len(result.listings), result.total, result.complete), (2, 8, True))
        self.assertEqual(urls, [S.LINK, S.LINK + "page/2/"])
        result, _ = run_search(1)
        self.assertEqual((result.complete, result.total), (False, None))


class Details(unittest.TestCase):
    def test_fields(self):
        d = S.parse_details(DETAIL, {"year": 2021})
        text = d.pop("description")
        self.assertEqual(d, {
            "version": "op Fiat", "make": "Hymer", "model": "Free 600", "length_cm": 599, "power_hp": 140, "mileage": 42100,
            "gear": "Automaat", "fuel": "Diesel", "beds": 4, "seats": 4,
            "image": "https://campergallery.nl/wp-content/uploads/2026/10/voorbeeld.jpg"})
        self.assertIn("cassette toilet", text)
        for word in ("zonnepaneel", "00 00", "Voorbeeld"):         # workshop offers and sales staff
            self.assertNotIn(word, text)


if __name__ == "__main__":
    unittest.main()
