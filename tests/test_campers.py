import json
import unittest
from unittest import mock

from sources import base, campers as C

A, B_, D = ("11111111-1111-4111-8111-11111111111" + x for x in "123")


def advert(id=A, **fields):
    f = {"ResBrand": "Hymer", "ResBrandType": "Free 540 | 140pk", "ResPrice": "69950", "ResYearBuild": "2022",
         "ResKilometerstand": "45312", "ResLength": "5.41", "ResUitvoering": "Buscamper", "Fuel": "Diesel",
         "ResTransmisie": "Automaat", "ResVermogen": "140 pk", "ResAantalslaapplaatsen": "2", "aantal_zitplaatsen": "4",
         "ResCassettetoilet": "Ja", "ResDoucheWasbak": {"value": "Ja", "name": "Douche"},
         "ResDescriptionWebsite": "Nette camper&lt;br /&gt;Basis: Fiat Ducato", **fields}
    return {"advid": id, "path": f"/campers/hymer-free-540-|-140pk/{id}", "opties": f,
            "account": {"company": {"name": "Voorbeeld Campers"}, "contact": {"address": {"main": {"city": "ZWOLLE"}}}},
            "images": [{"url": "https://images.example.test/b.jpg", "sortorder": "1"},
                       {"url": "https://images.example.test/a.jpg", "sortorder": "0"}]}


def answer(*ads, total=None):
    return json.dumps({"hits": {"total": len(ads) if total is None else total}, "advs": list(ads)})


class Campers(unittest.TestCase):
    def one(self, **fields):
        return C.parse_page(json.loads(answer(advert(**fields))))[0][0]

    def test_fields(self):
        x = self.one()
        want = dict(id="campers:" + A, title="Hymer Free 540 | 140pk", price=69950, year=2022, mileage=45312, length_cm=541,
                    gear="Automaat", power_hp=140, beds=2, seats=4, toilet=1, shower=1, solar=None, city="Zwolle", country="",
                    seller="Voorbeeld Campers", image="https://images.example.test/a_300.jpg",
                    description="Nette camper\nBasis: Fiat Ducato",
                    url=f"https://campers.nl/campers-te-koop/buscamper/hymer-free-540-%7C-140pk/{A}")
        self.assertEqual({k: x[k] for k in want}, want)

    def test_missing_and_odd_values(self):
        x = self.one(ResBrandType=None, ResBrand="Hymer Free 540 met hefdak", ResPrice="0", ResKilometerstand={}, ResHefdak="Ja",
                     ResCassettetoilet="Nee", ResPostalcodeLocation="1234 AB")
        self.assertEqual((x["title"], x["make"], x["price"], x["mileage"], x["roof"], x["toilet"], x["country"]),
                         ("Hymer Free 540 met hefdak", "", None, None, "hefdak", 0, "NL"))

    def test_search_pages_limits_and_paid_adverts(self):
        paid = dict(advert(D), blikvanger=True)
        pages = [answer(advert(A), paid, total=27), answer(advert(B_, ResPrice="150000"), total=27)]
        with mock.patch.object(base, "fetch", side_effect=pages) as fetch, mock.patch.object(base, "pause"):
            r = C.search({"year_from": 2020, "price_to": 100000}, 5)
        self.assertEqual(([x["id"] for x in r.listings], r.total, r.complete), (["campers:" + A], 27, False))
        sent = [c.kwargs["data"] for c in fetch.call_args_list]
        self.assertEqual([(d["fromstart"], d["bouwjaar_van"], d["prijs_tot"]) for d in sent], [(1, 2020, 100000), (2, 2020, 100000)])

    def test_unreadable_answers(self):
        for data in ({}, [], {"hits": {"total": 3}}, {"hits": {"total": 1}, "advs": [5]}):
            with self.subTest(data), self.assertRaises(base.LayoutError):
                C.parse_page(data)
        with mock.patch.object(base, "fetch", return_value=answer(total=9)), self.assertRaises(base.LayoutError):
            C.search({}, 2)

    def test_country_from_the_postcode(self):
        for place, want in (("1234 AB Zwolle", {"country": "NL"}), ("12345 Musterstadt", {"country": "DE"}),
                            ("1234 Voorbeeld", {"country": "BE"}), ("Zwolle", {})):
            with self.subTest(place):
                self.assertEqual(C.parse_details(f'<p class="seller-adres2">{place}</p><div class="descText">x</div>'), want)
        with self.assertRaises(base.LayoutError):
            C.parse_details("<html></html>")


if __name__ == "__main__":
    unittest.main()
