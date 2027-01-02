import contextlib
import io
import json
import os
import sys
import tempfile
import time
import types
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import collect  # noqa: E402
from sources import base  # noqa: E402
from store import EMAIL_MASK, PHONE_MASK, Store, mask, merge  # noqa: E402

HOUR, DAY = 3600, 86400
T0 = (time.time() // HOUR) * HOUR - 100 * DAY


def ad(n, key="een", **kw):
    fields = dict(mileage=40000 + 1000 * n, year=2022, country="NL", length_cm=541, make="Fiat", description="Nette bus")
    fields.update(kw)
    price = fields.pop("price", 60000 + 5000 * n)
    title = fields.pop("title", f"Camper {n}")
    return base.make_listing(key, n, f"https://example.test/{key}/{n}", title, price, **fields)


class Site:
    """A stub source module. `answer` is a SearchResult, an exception or a function."""
    LINK, NOTES = "https://example.test/", ""

    def __init__(self, key="een", ads=(), complete=True, countries=("NL",), **extra):
        self.KEY, self.NAME, self.COUNTRIES = key, key.title(), list(countries)
        self.calls, self.answer = [], None
        self.show(*ads, complete=complete)
        self.__dict__.update(extra)

    def show(self, *ads, complete=True):
        self.answer = base.SearchResult(list(ads), len(ads), complete)

    def search(self, limits, max_pages):
        self.calls.append(max_pages)
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer() if callable(self.answer) else self.answer


def stub_facts(**kw):
    def enrich(raw):
        return dict(raw, brands=[raw["make"]] if raw["make"] else [], base=raw["make"], converter="", name=raw["title"],
                    camper_type="other" if "alkoof" in raw["description"] else "bus")
    return types.SimpleNamespace(enrich=enrich, is_buscamper=lambda x: x["camper_type"] != "other", **kw)


class Case(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.data = Path(folder.name)
        self.facts = stub_facts()
        for patch in (mock.patch.object(base, "pause"), mock.patch.dict(os.environ)):
            patch.start()
            self.addCleanup(patch.stop)
        os.environ.pop("GITHUB_OUTPUT", None)

    def run_at(self, hours, *sites, **kw):
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            self.ran = collect.run(self.data, now=T0 + hours * HOUR, sources={s.KEY: s for s in sites}, facts=self.facts, **kw)
        self.state = json.loads((self.data / "state.json").read_text("utf-8"))
        # Exports use the real clock. The next simulated run must be able to start earlier than that.
        with Store(self.data / "tracker.db") as s:
            s.set("generated", 0)
        return {x["id"]: x for x in self.state["listings"]}

    def source(self, key="een"):
        return next(s for s in self.state["sources"] if s["key"] == key)


class Config(Case):
    def test_defaults_follow_the_contract(self):
        cfg = collect.load_config(self.data)
        self.assertEqual(cfg["limits"], {"year_from": 2020, "price_to": 100000, "countries": ["NL", "DE", "BE"]})
        self.assertEqual(cfg["defaults"]["brands"], ["Fiat"])
        self.assertEqual((cfg["interval"], cfg["alerts"], cfg["edits"]), ("hour", True, {}))
        self.assertTrue((self.data / "config.json").exists())
        old = collect.clean_config({"defaults": {"brands": ["Hymer", "Fiat"]}})
        self.assertEqual(old["defaults"]["brands"], ["Fiat"])

    def test_van_choices(self):
        either = dict(base="", base_maybe=["Citroën", "Fiat"], converter="Pössl", brands=["Pössl"])
        hymer = dict(base="Fiat", converter="Hymer", brands=["Fiat", "Hymer"])
        for item, choice, expected in ((hymer, "Fiat", True), (hymer, "Fiat > Hymer", True), (hymer, "Fiat > -", False), (hymer, "Ford", False),
                                       (either, "Fiat", False), (either, "Ford", False), (either, "Onbekend > Pössl", True)):
            self.assertIs(collect.on_van(item, choice), expected, choice)

    def test_wrong_values_fall_back_or_raise(self):
        bad = {"interval": "minute", "limits": {"year_from": "x", "price_to": 50000}, "favorites": ["a:1", "a:1"], "alerts": 1}
        with contextlib.redirect_stdout(io.StringIO()):
            cfg = collect.clean_config(bad, strict=False)
        self.assertEqual((cfg["interval"], cfg["limits"]["year_from"], cfg["limits"]["price_to"]), ("hour", 2020, 50000))
        self.assertEqual((cfg["favorites"], cfg["alerts"]), (["a:1"], True))
        for wrong in ({"limits": {"countries": []}}, {"limits": {"price_to": True}}, {"limits": {"price_to": 10 ** 9}}, {"limits": 3},
                      {"defaults": {"roof": ["rond"]}}, {"defaults": {"km_to": 1.5}}, {"edits": {"a:1": {"length_cm": 9}}},
                      {"edits": {"a:1": {"x": []}}}, {"favorites": [3]}, []):
            with self.subTest(wrong), self.assertRaises(ValueError):
                collect.clean_config(wrong)

    def test_damaged_file_is_not_overwritten(self):
        (self.data / "config.json").write_text("{oops")
        self.run_at(0, Site(ads=[ad(1)]))
        self.assertEqual((self.data / "config.json").read_text(), "{oops")


class Schedule(Case):
    def test_slots(self):
        site = Site(ads=[ad(1)])
        for hours, expected in ((.9, True), (.95, False), (1.01, True), (1.9, False), (2, True)):
            self.run_at(hours, site)
            self.assertEqual(self.ran, expected, hours)

    def test_manual_day_and_changed_limits(self):
        site = Site(ads=[ad(1)])
        self.run_at(0, site)
        cfg = collect.load_config(self.data)
        cfg["interval"] = "manual"
        collect.write_json(self.data / "config.json", cfg)
        self.run_at(50, site)
        self.assertFalse(self.ran)
        self.run_at(50, site, now_please=True)
        self.assertTrue(self.ran)
        cfg["interval"] = "day"
        collect.write_json(self.data / "config.json", cfg)
        self.run_at(60, site)
        self.assertFalse(self.ran)
        cfg["limits"]["price_to"] = 90000
        collect.write_json(self.data / "config.json", cfg)
        self.run_at(60.1, site)
        self.assertTrue(self.ran)

    def test_deep_once_a_day_and_on_first_and_forced_runs(self):
        site, own = Site(ads=[ad(1)], complete=False), Site("twee", complete=False, QUICK_PAGES=20, DEEP_PAGES=25)
        for hours in (0, 1, 2, 24, 25):
            self.run_at(hours, site, own)
        self.run_at(25.1, site, own, now_please=True)
        self.run_at(25.5, site, own, force=True)
        self.run_at(25.6, site, own, force=True, limit_pages=1)
        self.assertEqual(site.calls, [100, 4, 4, 100, 4, 4, 100, 1])
        self.assertEqual(own.calls, [25, 20, 20, 25, 20, 20, 25, 1])
        self.assertEqual(len(self.state["stats"]), 3)

    def test_failed_deep_scan_is_retried_after_six_hours(self):
        site = Site(ads=[ad(1)], complete=False)
        self.run_at(0, site)
        site.answer = base.FetchError("stuk")
        self.run_at(24, site)
        site.show(ad(1), complete=False)
        self.run_at(25, site)
        self.run_at(30, site)
        self.assertEqual(site.calls, [100, 100, 4, 100])

    def test_every_run_is_deep_until_one_succeeds(self):
        site, other = Site(), Site("twee", ads=[ad(1, "twee")])
        site.answer = base.FetchError("stuk")
        for hours in (0, 1):
            self.run_at(hours, site, other)
            self.assertEqual(self.source()["state"], "broken")
        site.show(ad(1), complete=False)
        self.run_at(1.5, site, other, now_please=True, limit_pages=1)
        self.assertEqual(self.source()["state"], "waiting")
        for hours in (2, 3):
            self.run_at(hours, site, other)
            self.assertEqual(self.source()["state"], "ok")
        self.assertEqual(site.calls, [100, 100, 1, 100, 4])


class Scan(Case):
    def test_export(self):
        site = Site(ads=[ad(1, description="x " * 300), ad(2, price=None, year=None, country=""), ad(3, price=100001),
                         ad(4, year=2019), ad(5, country="FR"), ad(7, country="XX"), ad(6, description="Mooie alkoof")])
        out = self.run_at(0, site, Site("vast", BLOCKED="Weigert bezoek"))
        self.assertEqual(set(out), {"een:1", "een:2"})
        one = out["een:1"]
        self.assertNotIn("description", one)
        self.assertEqual(len(one["excerpt"]), 240)
        self.assertEqual((one["active"], one["group"], one["first_price"], one["previous_price"]), (1, "een:1", 65000, None))
        self.assertEqual(out["een:2"]["price_history"], [])
        self.assertEqual((self.source()["state"], self.source()["count"]), ("ok", 2))
        self.assertEqual((self.source("vast")["state"], self.source("vast")["message"]), ("blocked", "Weigert bezoek"))
        self.assertEqual(self.state["stats"][0]["count"], 2)
        self.assertEqual(self.state["stats"][0]["median"], 65000)
        self.assertEqual(list(self.data.glob("*.tmp")), [])

    def test_blocked_site_is_never_fetched(self):
        site = Site(BLOCKED="Nee")
        self.run_at(0, site, force=True)
        self.assertEqual(site.calls, [])

    def test_new_site_is_read_at_once(self):
        old, new = Site(ads=[ad(1)]), Site("twee", ads=[ad(2, key="twee")])
        self.run_at(0, old)
        self.assertEqual(set(self.run_at(.01, old, new)), {"een:1", "twee:2"})
        calls = len(new.calls)
        self.run_at(.02, old, new)
        self.assertEqual(len(new.calls), calls)

    def test_adverts_of_a_site_that_becomes_blocked_disappear(self):
        other = Site("twee", ads=[ad(2, key="twee")])
        self.assertEqual(len(self.run_at(0, Site(ads=[ad(1)]), other)), 2)
        self.assertEqual(set(self.run_at(.1, Site(BLOCKED="Nee"), other)), {"twee:2"})

    def test_price_history(self):
        site = Site(ads=[ad(1, price=60000)])
        self.run_at(0, site)
        site.show(ad(1, price=58000))
        out = self.run_at(1, site)["een:1"]
        self.assertEqual((out["price"], out["first_price"], out["previous_price"]), (58000, 60000, 60000))
        self.assertEqual([h["price"] for h in out["price_history"]], [60000, 58000])
        self.assertEqual(out["first_seen"], T0)

    def test_complete_scan_retires_at_once_and_hides_after_30_days(self):
        site = Site(ads=[ad(1), ad(2)])
        self.run_at(0, site)
        site.show(ad(1))
        self.assertEqual(self.run_at(1, site)["een:2"]["active"], 0)
        self.assertNotIn("een:2", self.run_at(31 * 24, site))
        site.show(ad(1), ad(2))
        self.assertEqual(self.run_at(31 * 24 + 1, site)["een:2"]["active"], 1)

    def test_shallow_scans_never_retire(self):
        site = Site(ads=[ad(1), ad(2)], complete=False)
        self.run_at(0, site)
        for hours in range(24, 24 * 6, 24):         # every deep scan fails, the shallow ones in between work
            site.answer = base.FetchError("stuk")
            self.run_at(hours, site)
            site.show(ad(2), complete=False)
            out = self.run_at(hours + 1, site)
        self.assertEqual(out["een:1"]["active"], 1)

    def test_capped_deep_scans_retire_after_two_days_and_two_misses(self):
        site = Site(ads=[ad(1), ad(2)], complete=False)
        self.run_at(0, site)
        site.show(ad(2), complete=False)
        self.assertEqual(self.run_at(24, site)["een:1"]["active"], 1)
        self.assertEqual(self.run_at(47, site)["een:1"]["active"], 1)
        self.assertEqual(self.run_at(49, site)["een:1"]["active"], 0)

    def test_one_miss_after_a_long_outage_is_not_enough(self):
        site = Site(ads=[ad(1), ad(2)], complete=False)
        self.run_at(0, site)
        site.show(ad(2), complete=False)
        self.assertEqual(self.run_at(200, site)["een:1"]["active"], 1)

    def test_failures_and_suspicious_results_keep_adverts(self):
        ads = [ad(n) for n in range(8)]
        for answer, state in ((base.FetchError("stuk"), "broken"), (base.BlockedError("nee"), "blocked"),
                              (KeyError("x"), "broken"), (base.SearchResult([], 0, True), "broken"),
                              (base.SearchResult([ad(1)], 1, True), "ok")):
            with self.subTest(answer), tempfile.TemporaryDirectory() as folder:
                self.data = Path(folder)
                site = Site(ads=ads)
                self.run_at(0, site)
                site.answer = answer
                out = self.run_at(1, site)
                self.assertEqual(sum(x["active"] for x in out.values()), 8)
                self.assertEqual(self.source()["state"], state)

    def test_total_failure_keeps_last_refresh(self):
        site = Site(ads=[ad(1)])
        self.run_at(0, site)
        site.answer = base.FetchError("stuk")
        self.run_at(1, site)
        self.assertEqual(self.state["last_refresh"], T0)
        self.assertEqual(self.source()["message"], "stuk")

    def test_slow_site_does_not_hold_up_the_others(self):
        slow = Site("traag")
        slow.answer = lambda: time.sleep(1)
        with mock.patch.object(collect, "SEARCH_TIME", .2):
            out = self.run_at(0, slow, Site(ads=[ad(1)]))
        self.assertIn("een:1", out)
        self.assertEqual(self.source("traag")["state"], "broken")

    def test_results_are_saved_as_each_site_finishes(self):
        seen = []

        def second():
            end = time.monotonic() + 5
            while not seen and time.monotonic() < end:
                with Store(self.data / "tracker.db") as s:
                    seen.extend(r["id"] for r in s.rows())
                time.sleep(.02)
            return base.SearchResult([], 0, True)
        late = Site("twee")
        late.answer = second
        self.run_at(0, Site(ads=[ad(1)]), late)
        self.assertEqual(seen, ["een:1"])

    def test_invalid_adverts_are_skipped(self):
        wrong = dict(ad(2), url="javascript:alert(1)")
        out = self.run_at(0, Site(ads=[ad(1, image="data:x"), ad(3), wrong]))
        self.assertEqual(set(out), {"een:1", "een:3"})
        self.assertIsNone(out["een:1"]["image"])

    def test_missing_fields_keep_the_known_value(self):
        site = Site(ads=[ad(1, listed_at=5.0)])
        self.run_at(0, site)
        site.show(ad(1, mileage=None, listed_at=9.0, price=None))
        out = self.run_at(1, site)["een:1"]
        self.assertEqual((out["mileage"], out["listed_at"], out["price"]), (41000, 5.0, None))

    def test_old_vans_and_dummy_prices(self):
        site = Site(ads=[ad(1, year=None, price=2500), ad(2, year=None, price=60000), ad(3, price=1),
                         ad(4, year=None, price=None), ad(5, price=9000), ad(6, year=None, price=1), ad(7, year=2026, price=2500)])
        for hours in (0, 1):
            out = self.run_at(hours, site)
            self.assertEqual({k: v["price"] for k, v in out.items()},
                             {"een:2": 60000, "een:3": None, "een:4": None, "een:5": 9000})

    def test_changed_facts_are_applied_to_stored_adverts(self):
        path = self.data / "facts.py"
        path.write_text("1")
        self.facts.__file__ = str(path)
        site = Site(ads=[ad(1)])
        self.run_at(0, site)
        old = self.facts.enrich
        self.facts.enrich = lambda raw: dict(old(raw), name="Nieuw")
        self.assertEqual(self.run_at(.1, site)["een:1"]["name"], "Camper 1")
        path.write_text("2")
        self.assertEqual(self.run_at(.2, site)["een:1"]["name"], "Nieuw")
        self.assertFalse(self.ran)

    def test_first_seen_lies_between_two_exports(self):
        site = Site(ads=[ad(1)])

        def read():
            return json.loads((self.data / "state.json").read_text("utf-8"))
        with contextlib.redirect_stdout(io.StringIO()):
            collect.run(self.data, sources={"een": site}, facts=self.facts)
            before = read()["generated"]
            site.show(ad(1), ad(2))
            collect.run(self.data, sources={"een": site}, facts=self.facts, force=True, now=before - 500)     # clock is behind
        after = read()
        new = next(x for x in after["listings"] if x["id"] == "een:2")
        self.assertLess(before, new["first_seen"])
        self.assertLessEqual(new["first_seen"], after["generated"])

    def test_workflow_is_told_to_squash_once_a_day(self):
        os.environ["GITHUB_OUTPUT"] = str(self.data / "out")
        for hours in (0, 1, 2, 24):
            self.run_at(hours, Site(ads=[ad(1)]))
        self.assertEqual((self.data / "out").read_text(), "squash=true\n" * 2)

    def test_group_moves_on_when_the_oldest_advert_is_hidden(self):
        one, two = Site(ads=[ad(1, mileage=40321)]), Site("twee", ads=[ad(1, "twee", mileage=40321, price=65000)])
        self.run_at(0, one, Site("twee"))
        one.show()
        self.run_at(1, one, Site("twee"))
        self.assertEqual(self.run_at(5, one, two)["twee:1"]["group"], "een:1")
        out = self.run_at(40 * 24, one, two)
        self.assertEqual((set(out), out["twee:1"]["group"], out["twee:1"]["first_seen"]), ({"twee:1"}, "twee:1", T0))


class Details(Case):
    def site(self, *ads, found=None, **kw):
        site = Site(ads=ads, **kw)
        site.read = []

        def details(listing):
            site.read.append(listing["id"])
            answer = found(listing) if callable(found) else found
            if isinstance(answer, Exception):
                raise answer
            return answer or {}
        site.details = details
        return site

    def test_read_once_and_kept(self):
        site = self.site(ad(1, length_cm=None, mileage=None, country=""),
                         found={"length_cm": 599, "mileage": 5, "country": "NL", "description": "Lange tekst met douche", "price": 1})
        self.run_at(0, site)
        out = self.run_at(1, site)["een:1"]
        self.assertEqual(site.read, ["een:1"])
        self.assertEqual((out["length_cm"], out["mileage"], out["price"]), (599, 5, 65000))
        self.assertEqual(out["excerpt"], "Lange tekst met douche")

    def test_details_can_remove_an_advert(self):
        for found in ({"description": "Dit is toch een alkoof camper"}, {"country": "FR"}, {"year": 2011}):
            with self.subTest(found), tempfile.TemporaryDirectory() as folder:
                self.data = Path(folder)
                site = self.site(ad(1, country="", year=None), ad(2), found=lambda x: found if x["id"] == "een:1" else {})
                self.assertEqual(set(self.run_at(0, site)), {"een:2"})
                self.assertEqual(set(self.run_at(1, site)), {"een:2"})

    def test_order_and_maximum(self):
        ads = [ad(1, length_cm=700), ad(2, length_cm=None, year=2020), ad(3), ad(4, mileage=None)]
        site = self.site(*ads)
        with mock.patch.object(collect, "DETAILS_PER_SITE", 3):
            self.run_at(0, site)
            self.assertEqual(site.read, ["een:4", "een:3", "een:2"])
            self.run_at(1, site)
        self.assertEqual(site.read[3:], ["een:1"])

    def test_failures_are_retried_three_times(self):
        site = self.site(ad(1), found=base.FetchError("weg"))
        for hours in range(6):
            self.run_at(hours, site)
        self.assertEqual(len(site.read), 3)

    def test_refusal_stops_this_run_only(self):
        site = self.site(ad(1), ad(2), found=base.BlockedError("nee"))
        for hours in range(4):
            self.run_at(hours, site)
        self.assertEqual(len(site.read), 4)

    def test_time_limit_and_option(self):
        site = self.site(ad(1))
        with mock.patch.object(collect, "DETAILS_TIME", 0):
            self.run_at(0, site)
        self.run_at(1, site, details=False)
        self.assertEqual(site.read, [])

    def test_description_is_never_shortened(self):
        self.assertEqual(merge({"description": "kort"}, {"description": "veel langer"})["description"], "veel langer")
        self.assertEqual(merge({"description": "nu langer dan dat"}, {"description": "kort"})["description"], "nu langer dan dat")


class Privacy(Case):
    def test_phone_numbers(self):
        for number in ("0612345678", "06-12345678", "06 12 34 56 78", "06 - 1234 5678", "0 6 1 2 3 4 5 6 7 8", "(06) 12345678",
                       "+31612345678", "+31 6 12345678", "+31 (0)6 12 34 56 78", "0031 6 12345678", "0031612345678", "31612345678",
                       "0348-123456", "020 123 45 67", "(0348) 12 34 56",
                       "0470 12 34 56", "0470/12.34.56", "+32 470 12 34 56", "+32 (0)2 123 45 67", "02 123 45 67", "0032470123456",
                       "0171 1234567", "0151-12345678", "+49 171 1234567", "+49 (0) 2821 / 123-456", "0049 171 1234567", "02821 12345"):
            for text in ("Bel {} voor info", "{}", "Tel:{}.", "Prijs 54.900, bel {}, 45.000 km", "{} 2022 Fiat Ducato", "Bel {} 45.000 km"):
                with self.subTest(text.format(number)):
                    self.assertEqual(mask(text.format(number)), text.format(PHONE_MASK))

    def test_two_numbers_in_a_row(self):
        for text in ("055 - 123 45 67 - 06 12345678", "0172/123 45 67 / 0 28 21 / 12 34 56"):
            self.assertFalse(any(c.isdigit() for c in mask(text)), mask(text))

    def test_email(self):
        for address in ("jan.de-vries@example.nl", "info@camper-shop.co.uk", "info (at) example.de", "info[at]example[punkt]de"):
            with self.subTest(address):
                self.assertEqual(mask(f"Mail {address} graag"), f"Mail {EMAIL_MASK} graag")

    def test_ordinary_text_is_untouched(self):
        for text in ("Fiat Ducato 2022, 45.000 km, € 54.900,-", "541 x 205 x 265 cm", "5.41 2.05 2.65 m", "5,41 m x 2,05 m",
                     "Bouwjaar 05-2022 75.000 km", "05/2022 45 000 km", "APK 01-06-2027 75000 km", "01.06.2022 45.000 km 140 pk",
                     "06-2022 7.500 km", "01-05-22 75000 km", "2020 2021 2022 2023", "75 000 km 2022 541 cm", "0-100 km/u in 12 sec",
                     "Kenteken XX-123-Y, 140 PS / 103 kW", "3500 kg, 2940 kg leeg", "100 l water 90 l diesel", "WF0XXXTTG7KA12345",
                     "camper @ 54.900", "ma-vr 09.00 - 17.30 2022", "03/2023 3.500 kg 04/2027", "€ 54.900 2022 45.000 km 541 cm 140 pk", "0,9% rente 60 maanden 2022", ""):
            with self.subTest(text):
                self.assertEqual(mask(text), text)
        self.assertIsNone(mask(None))

    def test_nothing_private_is_stored_or_exported(self):
        secret = "Bel 06-12345678 of jan@example.nl"
        site = Site(ads=[ad(1, title="Camper 06 12345678", description=secret)])
        site.details = lambda x: {"description": secret + " of +32 470 12 34 56, " + "tekst " * 20}
        out = self.run_at(0, site)["een:1"]
        self.assertEqual(out["title"], f"Camper {PHONE_MASK}")
        self.assertIn(EMAIL_MASK, out["excerpt"])
        for file in ("state.json", "tracker.db"):
            content = (self.data / file).read_bytes()
            for part in (b"12345678", b"jan@", b"12 34 56"):
                self.assertNotIn(part, content)


if __name__ == "__main__":
    unittest.main()
