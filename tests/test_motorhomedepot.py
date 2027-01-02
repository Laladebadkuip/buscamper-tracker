import pathlib
import unittest
from unittest import mock

from sources import base
from sources import motorhomedepot as S

LIST = (pathlib.Path(__file__).parent / "fixtures" / "motorhomedepot_list.html").read_text(encoding="utf-8")
ONE_PAGE = LIST.replace('van <span class="thick">2</span>', 'van <span class="thick">1</span>')
LIMITS = {"year_from": 2020, "price_to": 100000, "countries": ["NL", "DE", "BE"]}


class MotorhomeDepot(unittest.TestCase):
    def run_search(self, pages, answers, limits=LIMITS):
        with mock.patch.object(base, "fetch", side_effect=answers) as fetch, mock.patch.object(base, "pause") as pause:
            result = S.search(limits, pages)
        self.assertTrue(all(c.args == (10,) for c in pause.call_args_list))         # Crawl-delay
        return result, [c.args[0] for c in fetch.call_args_list]

    def test_list(self):
        items, cards, pages = S.parse_page(LIST)
        self.assertEqual((len(items), cards, pages), (2, 3, 2))     # the sold camper is skipped
        a, b = items
        self.assertEqual((a["id"], a["title"], a["price"], a["year"], a["mileage"], a["beds"], a["city"]),
                         ("motorhomedepot:900001", "Adria Twin Axess 600 SP", 69999, 2024, 16000, 2, "Holten"))
        self.assertEqual(a["image"], "https://mhdcore.motorhomedepot.nl/storage/vehicles/December2026/voorbeeld.jpg")
        self.assertEqual((b["mileage"], b["city"], b["image"]), (None, "Assen", None))

    def test_long_result_is_split_by_price(self):
        result, urls = self.run_search(20, [LIST, ONE_PAGE, ONE_PAGE])
        self.assertEqual((len(result.listings), result.complete), (2, True))
        self.assertEqual([u.split("&")[1:3] for u in urls], [["price_from=0", "price_to=100000"], ["price_from=0", "price_to=50000"],
                                                             ["price_from=50000", "price_to=100000"]])

    def test_cap(self):
        self.assertFalse(self.run_search(1, [LIST])[0].complete)
        self.assertTrue(self.run_search(1, [ONE_PAGE])[0].complete)

    def test_too_many_at_one_price(self):
        self.assertFalse(self.run_search(50, [LIST] * 50, dict(LIMITS, price_to=900))[0].complete)

    def test_other_country(self):
        self.assertEqual(self.run_search(2, [], dict(LIMITS, countries=["DE"]))[1], [])

    def test_changed_layout(self):
        with self.assertRaises(base.LayoutError):
            S.parse_page("<html></html>")


if __name__ == "__main__":
    unittest.main()
