import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from grouping import assign_groups, same_vehicle, share_vans  # noqa: E402


def van(id="a:1", **kw):
    item = dict(id=id, source=id.split(":")[0], title="Hymer Free 540", base="Fiat", converter="Hymer", year=2022, mileage=45312,
                price=69900, length_cm=541, roof="hoogdak", country="NL", city="Zwolle", seller="Camper BV", first_seen=1, active=1)
    item.update(kw)
    return item


class Vans(unittest.TestCase):
    def shared(self, **b):
        two = van(**{"id": "b:1", "base": "", "base_maybe": ["Citroën", "Fiat"], **b})
        share_vans([van(), two])
        return two["base_maybe"]

    def test_other_site_names_the_van(self):
        self.assertEqual(self.shared(price=68000), ["Fiat"])
        for change in (dict(id="a:2"), dict(mileage=45000), dict(year=2023), dict(converter="Pössl"), dict(converter=""), dict(price=50000)):
            with self.subTest(change):
                self.assertEqual(self.shared(**change), ["Citroën", "Fiat"])
        mixed = [van(), van("b:1", base="Citroën"), van("c:1", base="", base_maybe=[])]
        share_vans(mixed)
        self.assertEqual(mixed[2]["base_maybe"], [])


class Same(unittest.TestCase):
    def check(self, expected, a=None, **b):
        one, two = van(**(a or {})), van(**{"id": "b:1", **b})
        self.assertEqual((same_vehicle(one, two), same_vehicle(two, one)), (expected, expected))

    def test_same_van_on_two_sites(self):
        self.check(True)
        self.check(True, mileage=45000, price=68500, length_cm=540, seller="Iemand anders", title="Ducato")
        self.check(True, base="", length_cm=None, roof="", country="")
        self.check(True, roof="hoogdak_hefdak")

    def test_contradictions(self):
        for change in (dict(year=2023), dict(mileage=46000), dict(price=66000), dict(length_cm=599), dict(roof="hefdak"),
                       dict(converter="Pössl"), dict(base="Ford"), dict(country="DE")):
            with self.subTest(change):
                self.check(False, **change)
        self.check(False, dict(gear="automaat"), gear="handgeschakeld")

    def test_too_little_evidence(self):
        for change in (dict(mileage=None), dict(price=None), dict(year=None), dict(base="", converter="")):
            with self.subTest(change):
                self.check(False, **change)

    def test_price_drop_that_reached_one_site_first(self):
        self.check(True, dict(price=60000, price_history=[{"ts": 1, "price": 69900}, {"ts": 2, "price": 60000}]))

    def test_same_site_only_exact_reposts(self):
        self.check(True, id="a:2")
        self.check(False, id="a:2", price=69800)
        self.check(False, id="a:2", title="Andere titel")
        self.check(False, id="a:2", seller="Ander")
        self.check(False, dict(mileage=45000, seller="", city=""), id="a:2", mileage=45000, seller="", city="")

    def test_nearly_new(self):
        new = dict(mileage=10)
        self.check(True, new, mileage=10, seller="Camper B.V.")
        self.check(False, new, mileage=10, seller="Ander")
        self.check(False, new, mileage=10, price=69800)
        self.check(True, dict(mileage=87), mileage=87, seller="Ander")
        self.check(False, new, id="a:2", mileage=10)            # two identical vans in stock
        self.check(True, dict(mileage=10, active=0), id="a:2", mileage=10)


class Groups(unittest.TestCase):
    def test_oldest_advert_names_the_group(self):
        ads = [van("c:1", first_seen=3), van("b:1", first_seen=1), van("a:1", first_seen=2), van("d:1", year=2021)]
        self.assertEqual({x["id"]: x["group"] for x in assign_groups(ads)}, {"b:1": "b:1", "a:1": "b:1", "c:1": "b:1", "d:1": "d:1"})

    def test_no_chains(self):
        ads = [van("a:1", mileage=45000), van("b:1", mileage=45400, first_seen=2), van("c:1", mileage=45800, first_seen=3)]
        self.assertEqual([x["group"] for x in assign_groups(ads)], ["a:1", "a:1", "c:1"])

    def test_identical_stock_is_paired_one_to_one(self):
        ads = [van(f"{s}:{n}", mileage=10, first_seen=n) for s in "ab" for n in (1, 2)]
        self.assertEqual({x["id"]: x["group"] for x in assign_groups(ads)}, {"a:1": "a:1", "b:1": "a:1", "a:2": "a:2", "b:2": "a:2"})

    def test_hidden_oldest(self):
        ads = [van("a:1"), van("b:1", first_seen=5), van("c:1", first_seen=7)]
        out = assign_groups(ads, lambda x: x["id"] != "a:1")
        self.assertEqual([(x["id"], x["group"], x["first_seen"]) for x in out], [("b:1", "b:1", 1), ("c:1", "b:1", 7)])


if __name__ == "__main__":
    unittest.main()
