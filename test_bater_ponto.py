import argparse
import datetime as dt
import unittest
from decimal import Decimal

from bater_ponto import (
    normalizar,
    parse_date,
    registrar_data,
    titulo_data_pt,
    ultimo_dia_util,
    validar_horas,
)


class DateAndInputTests(unittest.TestCase):
    def test_previous_workday_skips_weekend(self):
        monday = dt.date(2026, 11, 23)

        self.assertEqual(ultimo_dia_util(monday), dt.date(2026, 11, 20))

    def test_previous_workday_on_sunday_is_friday(self):
        sunday = dt.date(2026, 11, 22)

        self.assertEqual(ultimo_dia_util(sunday), dt.date(2026, 11, 20))

    def test_portuguese_date_title_matches_calendar_example(self):
        date = dt.date(2026, 11, 19)

        self.assertEqual(
            titulo_data_pt(date),
            "quinta-feira, 19 de novembro de 2026",
        )
        self.assertEqual(
            normalizar(titulo_data_pt(date)),
            "quinta-feira, 19 de novembro de 2026",
        )

    def test_hours_must_be_positive_and_not_exceed_one_day(self):
        self.assertEqual(validar_horas("8"), Decimal("8"))
        self.assertEqual(validar_horas("7,5"), Decimal("7.5"))
        for invalid in ("0", "-1", "24.1", "NaN", "oito"):
            with self.subTest(invalid=invalid):
                with self.assertRaises(ValueError):
                    validar_horas(invalid)

    def test_date_parser_rejects_non_iso_format(self):
        self.assertEqual(parse_date("2026-11-19"), dt.date(2026, 11, 19))
        with self.assertRaises(argparse.ArgumentTypeError):
            parse_date("19/11/2026")

    def test_future_date_is_rejected_before_browser_startup(self):
        with self.assertRaisesRegex(ValueError, "Data futura"):
            registrar_data(dt.date.today() + dt.timedelta(days=1))


if __name__ == "__main__":
    unittest.main()
