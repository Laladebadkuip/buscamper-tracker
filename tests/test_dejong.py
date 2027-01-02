import pathlib
import unittest
from unittest import mock

from sources import base
from sources import dejong as S

DIR = pathlib.Path(__file__).parent / "fixtures"
LIST = (DIR / "dejong_list.html").read_text(encoding="utf-8")
DETAIL = (DIR / "dejong_detail.html").read_text(encoding="utf-8")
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
        self.assertEqual((len(items), cards, last), (2, 3, 2))      # the sold camper is skipped
        a, b = items
        self.assertEqual((a["id"], a["price"], a["year"], a["mileage"], a["beds"], a["seats"]),
                         ("dejong:rhc00000000001", 54450, 2020, 41000, 3, 4))
        self.assertEqual(a["image"], "https://www.dejongrecreatie.nl/media-resize/aaa/voorbeeld.jpg")
        self.assertEqual((b["mileage"], b["beds"], b["image"]), (None, None, None))

    def test_pages_and_limits(self):
        result, urls = run_search(5)
        self.assertEqual((len(result.listings), result.total, result.complete), (1, 6, True))
        self.assertEqual(urls, [S.LINK, S.LINK + "2/"])
        self.assertFalse(run_search(1)[0].complete)


class Details(unittest.TestCase):
    def test_fields(self):
        d = S.parse_details(DETAIL, {"year": 2020})
        text = d.pop("description")
        self.assertEqual(d, {"make": "Adria", "model": "Twin 640 Fiat", "power_hp": 140, "mileage": 41000, "gear": "Automaat",
                             "beds": 3, "seats": 4})
        self.assertEqual(text.split("\n"), ["Trekhaak", "Truma Combi Kachel/Boiler", "Een verzonnen voorbeeldtekst."])


if __name__ == "__main__":
    unittest.main()
