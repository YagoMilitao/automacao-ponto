import argparse
import datetime as dt
import unittest
from decimal import Decimal

from automacao_ponto.browser import register_date
from automacao_ponto.dates import (
    format_date_pt,
    normalize_text,
    parse_date,
    previous_business_day,
    validate_hours,
)


class DateAndInputTests(unittest.TestCase):
    def test_previous_business_day_skips_weekend(self):
        monday = dt.date(2026, 11, 23)

        self.assertEqual(previous_business_day(monday), dt.date(2026, 11, 20))

    def test_previous_business_day_on_sunday_is_friday(self):
        sunday = dt.date(2026, 11, 22)

        self.assertEqual(previous_business_day(sunday), dt.date(2026, 11, 20))

    def test_portuguese_date_title_matches_calendar_example(self):
        date = dt.date(2026, 11, 19)

        self.assertEqual(
            format_date_pt(date),
            "quinta-feira, 19 de novembro de 2026",
        )
        self.assertEqual(
            normalize_text(format_date_pt(date)),
            "quinta-feira, 19 de novembro de 2026",
        )

    def test_hours_must_be_positive_and_not_exceed_one_day(self):
        self.assertEqual(validate_hours("8"), Decimal("8"))
        self.assertEqual(validate_hours("7,5"), Decimal("7.5"))
        for invalid in ("0", "-1", "24.1", "NaN", "oito"):
            with self.subTest(invalid=invalid):
                with self.assertRaises(ValueError):
                    validate_hours(invalid)

    def test_date_parser_rejects_non_iso_format(self):
        self.assertEqual(parse_date("2026-11-19"), dt.date(2026, 11, 19))
        with self.assertRaises(argparse.ArgumentTypeError):
            parse_date("19/11/2026")

    def test_future_date_is_rejected_before_browser_startup(self):
        with self.assertRaisesRegex(ValueError, "Data futura"):
            register_date(dt.date.today() + dt.timedelta(days=1))


if __name__ == "__main__":
    unittest.main()
