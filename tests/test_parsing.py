"""Tests for Brazilian date/time parsing used by the scrapers."""
from datetime import date

from app.scrapers.base import parse_br_date, parse_br_datetime


def test_parse_numeric_date():
    assert parse_br_date("07/12/2026") == date(2026, 12, 7)
    assert parse_br_date("show em 7/12/2026 às 20h") == date(2026, 12, 7)


def test_parse_full_month_with_year():
    assert parse_br_date("7 de dezembro de 2026") == date(2026, 12, 7)
    assert parse_br_date("13 de Março de 2027") == date(2027, 3, 13)


def test_parse_full_month_without_year_infers_next_occurrence():
    parsed = parse_br_date("20 de dezembro, às 17h")
    today = date.today()
    assert (parsed.month, parsed.day) == (12, 20)
    assert parsed >= today
    assert parsed <= date(today.year + 1, 12, 31)


def test_parse_abbreviated_month_without_year():
    parsed = parse_br_date("dom 13 dez")
    today = date.today()
    assert (parsed.month, parsed.day) == (12, 13)
    assert parsed >= today


def test_parse_abbreviated_month_with_year():
    assert parse_br_date("sáb 30 jan 2027") == date(2027, 1, 30)


def test_parse_invalid():
    assert parse_br_date("sem data aqui") is None


def test_parse_datetime_numeric_with_clock():
    assert parse_br_datetime("07/12/2026 20:00") == "2026-12-07T20:00:00-03:00"


def test_parse_datetime_hour_only():
    assert parse_br_datetime("13/12/2026 às 17h") == "2026-12-13T17:00:00-03:00"
    assert parse_br_datetime("20 de dezembro, às 17h").endswith("T17:00:00-03:00")


def test_parse_datetime_defaults_to_20h():
    assert parse_br_datetime("13 dez").endswith("T20:00:00-03:00")


def test_parse_datetime_h_minutes():
    assert parse_br_datetime("01/02/2027 21h30") == "2027-02-01T21:30:00-03:00"


def test_parse_datetime_nothing_found():
    assert parse_br_datetime("no date") is None
