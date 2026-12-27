from datetime import date
from decimal import Decimal

import pytest

from app.extraction.values import (
    UnclearValueError,
    detect_decimal_mark,
    parse_amount,
    parse_currency,
    parse_date,
)


@pytest.mark.parametrize(
    ("text", "mark", "expected"),
    [
        ("1,437.50", None, "1437.50"),
        ("1.437,50", None, "1437.50"),
        ("1 437,50", None, "1437.50"),
        ("1'437.50", None, "1437.50"),
        ("12,50,000.00", None, "1250000.00"),
        ("1,250,000", None, "1250000"),
        ("0.125", None, "0.125"),
        ("5,000", None, "5000"),
        ("1.250", ".", "1.250"),
        ("1.250", ",", "1250"),
        ("1,250", ",", "1.250"),
        ("$1,250.00", None, "1250.00"),
        ("Tk. 5,000/-", None, "5000"),
        ("USD 99", None, "99"),
        ("(50.00)", None, "-50.00"),
        ("-50.00", None, "-50.00"),
        ("50.00-", None, "-50.00"),
        ("১,২৫০.০০", None, "1250.00"),
    ],
)
def test_amounts(text, mark, expected):
    assert parse_amount(text, mark) == Decimal(expected)


@pytest.mark.parametrize(
    ("text", "reason"),
    [
        ("1.250", "unclear_number_format"),
        ("1,2345.00", "unclear_number_format"),
        ("15%", "percentage_not_amount"),
        ("10 20", "not_a_single_number"),
        ("10.00 / 20.00", "not_a_single_number"),
        ("1,25O.00", "not_a_single_number"),
        ("50.00 CR", "unexpected_text_in_number"),
        ("n/a", "not_a_single_number"),
    ],
)
def test_unclear_amounts_are_refused(text, reason):
    with pytest.raises(UnclearValueError) as error:
        parse_amount(text, None)
    assert error.value.reason == reason


def test_quantity_may_have_a_unit():
    assert parse_amount("2 pcs", None, allow_unit=True) == 2


@pytest.mark.parametrize(
    ("texts", "expected"),
    [
        (["Total 1,250.00", "Tax 12.50"], "."),
        (["Total 1.250,00", "MwSt 12,50"], ","),
        (["1,250"], None),
        (["1,250.00", "1.250,00"], None),
        (["Date 03.11.2026"], None),
    ],
)
def test_decimal_mark_of_a_document(texts, expected):
    assert detect_decimal_mark(texts) == expected


@pytest.mark.parametrize(
    "text",
    [
        "2026-11-03", "2026/11/3", "03.11.2026", "3 November 2026", "3rd Nov 2026", "03-Nov-26",
        "Nov 3, 2026", "November 3rd 2026", "Tuesday, 3 November 2026", "2026-11-03 14:05",
        "2026-11-03T00:00:00", "3 Nov, 2026",
    ],
)  # fmt: skip
def test_dates(text):
    assert parse_date(text) == date(2026, 11, 3)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("25/11/2026", date(2026, 11, 25)),
        ("11/25/2026", date(2026, 11, 25)),
        ("11/11/2026", date(2026, 11, 11)),
    ],
)
def test_dates_that_can_only_be_read_one_way(text, expected):
    assert parse_date(text) == expected


@pytest.mark.parametrize(
    ("text", "reason"),
    [
        ("03/11/2026", "day_and_month_unclear"),
        ("03-11-26", "day_and_month_unclear"),
        ("31/02/2026", "not_a_valid_date"),
        ("November 2026", "not_a_known_date_format"),
        ("soon", "not_a_known_date_format"),
    ],
)
def test_unclear_dates_are_refused(text, reason):
    with pytest.raises(UnclearValueError) as error:
        parse_date(text)
    assert error.value.reason == reason


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("USD", "USD"),
        ("€", "EUR"),
        ("Tk.", "BDT"),
        ("usd", "USD"),
        ("US$", "USD"),
        ("(EUR)", "EUR"),
    ],
)
def test_currencies(text, expected):
    assert parse_currency(text) == expected


@pytest.mark.parametrize("text", ["$", "kr", "Rs", "USD or EUR", "points"])
def test_unclear_currencies_are_refused(text):
    with pytest.raises(UnclearValueError):
        parse_currency(text)
