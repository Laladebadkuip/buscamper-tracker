"""Invented adverts and the vans their engine data leaves."""
import unittest

from facts_vans import candidates, fitting

FC, FP, FF = ["Fiat", "Citroën"], ["Fiat", "Peugeot"], ["Fiat", "Ford"]

# title, description, year, hp, gear, length, maybe, expected
CASES = [
    # power and gearbox
    ("Camper 600", "", 2023, 160, "automaat", 599, FC, ["Fiat"]),
    ("Camper 600", "", 2023, 165, "handgeschakeld", 599, FC, ["Citroën"]),
    ("Camper 600", "", 2023, 164, "Schaltgetriebe", 599, FC, ["Citroën"]),
    ("Camper 600", "", 2025, 170, "automaat", 598, FF, ["Ford"]),
    ("Camper 600", "", 2025, 131, "handgeschakeld", 598, FF, ["Ford"]),
    ("Camper 600", "", 2026, 140, "handgeschakeld", 598, FF, ["Fiat"]),
    ("Camper 600", "", 2026, 163, "automaat", 599, ["Fiat", "Volkswagen"], ["Volkswagen"]),
    ("Camper 600", "", 2026, 160, "automaat", 599, ["Fiat", "Volkswagen"], ["Fiat", "Volkswagen"]),
    # no Jumper or Boxer camper with an automatic before 2025
    ("Camper 600", "", 2023, 140, "Automatic", 599, FC, ["Fiat"]),
    ("Camper 600", "", 2022, None, "automaat", 599, FC, ["Fiat"]),
    ("Camper 600", "", 2026, 140, "automaat", 599, FC, FC),
    ("Camper 600", "", None, 140, "automaat", 599, FC, FC),
    ("Camper 600", "", 2023, 140, "handgeschakeld", 599, FC, FC),
    ("Camper", "", 2022, None, "automaat", 495, FC, FC),                   # a Jumpy did have one
    # power from the text; the title beats the field
    ("Camper 600 165 PS", "", 2024, None, "handgeschakeld", 599, FC, ["Citroën"]),
    ("Camper 600 | 160pk", "", 2024, 140, "automaat", 599, FC, ["Fiat"]),
    ("Camper 600", "Motor: 118 kW / 160 PS", 2026, None, "automaat", 599, FC, ["Fiat"]),
    ("Camper 600", "Ook leverbaar met 140 pk of 160 pk", 2026, None, "automaat", 599, FC, FC),
    ("Camper 600", "Kachel 6 kW, lader 160 kWh", 2026, None, "automaat", 599, FC, FC),
    # words, displacement and gears
    ("Camper 600 2.2 BlueHDi", "", 2026, 140, "automaat", 599, FC, ["Citroën"]),
    ("Camper 600 2.0 EcoBlue", "", 2026, None, "", 598, FF, ["Ford"]),
    ("Camper 600", "2.3 MultiJet", 2021, 140, "handgeschakeld", 599, FC, ["Fiat"]),
    ("Camper 600", "2,2 l Multijet 140, 8-traps", 2026, 140, "automaat", 599, FP, FP),
    ("Camper 600", "9-Gang-Automatik", 2026, 140, "Automatik", 599, FC, ["Fiat"]),
    ("Camper 600 2.3 140", "", None, 140, "handgeschakeld", 599, FC, ["Fiat"]),
    ("Camper 600", "Hoogte 2.3 m, 2,0 l waterkoker", 2023, 140, "handgeschakeld", 599, FC, FC),
    # the twin is put beside a Peugeot or MAN that is left over
    ("Camper 600", "", 2024, 165, "handgeschakeld", 599, FP, ["Peugeot", "Citroën"]),
    ("Camper", "", 2024, 165, "handgeschakeld", 599, ["Citroën", "Peugeot"], ["Citroën", "Peugeot"]),
    # no conclusion
    ("Camper 600", "", 2023, 165, "handgeschakeld", 599, FF, FF),           # fits neither
    ("Camper 590 4x4", "", 2024, 165, "handgeschakeld", 598, FC, FC),       # may be a Transit
    ("Camper 600 BlueHDi", "", 2023, 160, "handgeschakeld", 599, FC, FC),   # contradicts itself
    ("Camper 500", "", 2024, 150, "handgeschakeld", 508, FF, FF),
    ("Camper 600", "", None, None, "", None, FC, FC),
    ("Camper 600", "", 2023, 190, "automaat", 593, FC, FC),
    # no list: only an engine name is enough
    ("Camper 600", "", 2023, 160, "automaat", 599, [], []),
    ("Camper 600 TDCi", "", 2023, 130, "handgeschakeld", 599, [], ["Ford"]),
]


class Candidates(unittest.TestCase):
    def test_cases(self):
        for title, text, year, hp, gear, length, maybe, expected in CASES:
            with self.subTest(title=title, text=text, year=year, hp=hp, gear=gear):
                before = list(maybe)
                self.assertEqual(candidates(title, text, year, hp, gear, "diesel", length, maybe), expected)
                self.assertEqual(maybe, before)

    def test_other_fuel(self):
        self.assertEqual(candidates("Camper", "", 2023, 160, "automaat", "elektrisch", 599, FC), FC)
        self.assertEqual(candidates("Camper", "", 2023, 160, "automaat", "", 599, FC), ["Fiat"])

    def test_empty_values(self):
        self.assertEqual(candidates(None, None, None, None, None, None, None, []), [])

    def test_fitting_shows_a_wrong_list(self):
        fits = fitting("Camper 600", "", 2023, 165, "handgeschakeld", "diesel", 599)
        self.assertNotIn("Fiat", fits)
        self.assertLessEqual({"Citroën", "Peugeot"}, fits)


if __name__ == "__main__":
    unittest.main()
