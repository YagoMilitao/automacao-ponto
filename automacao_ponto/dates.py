import argparse
import datetime as dt
import unicodedata
from decimal import Decimal, InvalidOperation


WEEKDAYS_PT = (
    "segunda-feira",
    "terça-feira",
    "quarta-feira",
    "quinta-feira",
    "sexta-feira",
    "sábado",
    "domingo",
)
MONTHS_PT = (
    "janeiro",
    "fevereiro",
    "março",
    "abril",
    "maio",
    "junho",
    "julho",
    "agosto",
    "setembro",
    "outubro",
    "novembro",
    "dezembro",
)


def previous_business_day(reference_date: dt.date) -> dt.date:
    target_date = reference_date - dt.timedelta(days=1)
    while target_date.weekday() >= 5:
        target_date -= dt.timedelta(days=1)
    return target_date


def format_date_pt(target_date: dt.date) -> str:
    weekday = WEEKDAYS_PT[target_date.weekday()]
    month = MONTHS_PT[target_date.month - 1]
    return f"{weekday}, {target_date.day} de {month} de {target_date.year}"


def normalize_text(text: str) -> str:
    decomposed = unicodedata.normalize("NFD", text.casefold())
    return " ".join(
        "".join(char for char in decomposed if not unicodedata.combining(char)).split()
    )


def validate_hours(hours: str) -> Decimal:
    try:
        value = Decimal(hours.strip().replace(",", "."))
    except (InvalidOperation, AttributeError) as exc:
        raise ValueError(
            "Horas inválidas; informe um número, por exemplo 8 ou 7,5."
        ) from exc
    if not value.is_finite() or value <= 0 or value > 24:
        raise ValueError("As horas devem ser maiores que 0 e não podem passar de 24.")
    return value


def parse_date(value: str) -> dt.date:
    try:
        return dt.date.fromisoformat(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("Use o formato YYYY-MM-DD.") from exc
