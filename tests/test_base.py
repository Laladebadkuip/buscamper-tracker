import datetime
import unittest

from sources import base

NOW = datetime.datetime(2027, 1, 1, 9, tzinfo=datetime.timezone.utc).timestamp()


def day(text):
    ts = base.parse_date(text, NOW)
    return ts and datetime.datetime.fromtimestamp(ts, datetime.timezone.utc).date().isoformat()


class Base(unittest.TestCase):
    def test_dates(self):
        for text, want in (("30 dec", "2026-12-30"), ("1 jan", "2027-01-01"), ("Vandaag", "2027-01-01"),
                           ("Gestern, 14:05", "2026-12-31"), ("02.12.2026", "2026-12-02"), ("2026-12-05T10:00", "2026-12-05"),
                           ("5 dec '26", "2026-12-05"), ("", None), ("nieuw", None), ("31.02.2026", None)):
            self.assertEqual(day(text), want, text)
        self.assertLessEqual(base.parse_date("vandaag", NOW), NOW)

    def test_lengths(self):
        for value in ("5,41 m", "541 cm", "5413 mm", "5.413 mm", "5.41", 541):
            self.assertEqual(base.length_cm(value), 541, value)
        self.assertIsNone(base.length_cm("3"))

    def test_digits(self):
        for value, want in (("€ 12.950,-", 12950), ("12.950,00", 12950), ("54.000 km", 54000), (None, None)):
            self.assertEqual(base.digits(value), want)


if __name__ == "__main__":
    unittest.main()
