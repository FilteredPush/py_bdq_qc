"""Step 5: strict integers and calendar dates, with cases from NumberUtilsTest."""

import pytest

from bdq_qc.date.civil import CivilDate, days_in_month, is_leap_year
from bdq_qc.date.integers import is_day_in_range, is_month_in_range, parse_int32


@pytest.mark.parametrize(
    ("text", "number"),
    [
        ("29", 29),
        ("29.0", 29),
        ("-1.0", -1),
        ("1E2", 100),
        ("1.0E3", 1000),
        (" 29.0 ", 29),
        ("\t10.0\n", 10),
        ("+5", 5),
        ("2147483647", 2**31 - 1),
        ("-2147483648", -(2**31)),
    ],
)
def test_parse_int32_accepts(text, number):
    assert parse_int32(text) == number


@pytest.mark.parametrize(
    "text",
    [
        None,
        "",
        "   ",
        "abc",
        "29abc",
        "29.5",
        "5.99",
        "1st",
        "Jan",
        "1.0d",
        "0x10",
        "1_0",
        "٣",
        "２９",
        "2147483648",
        "-2147483649",
        "nan",
        "inf",
    ],
)
def test_parse_int32_rejects(text):
    with pytest.raises(ValueError):
        parse_int32(text)


def test_day_and_month_ranges():
    assert [d for d in range(-2, 36) if is_day_in_range(d)] == list(range(1, 32))
    assert [m for m in range(-2, 20) if is_month_in_range(m)] == list(range(1, 13))


@pytest.mark.parametrize(
    ("year", "leap"),
    [(1900, False), (2000, True), (2004, True), (2001, False), (0, True), (-4, True), (-1, False)],
)
def test_leap_years(year, leap):
    assert is_leap_year(year) is leap


def test_days_in_month():
    assert days_in_month(1880, 2) == 29
    assert days_in_month(1881, 2) == 28
    assert [days_in_month(2001, m) for m in range(1, 13)] == [
        31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31,
    ]  # fmt: skip
    with pytest.raises(ValueError):
        days_in_month(2001, 13)


def test_civil_date_validates_and_orders():
    assert CivilDate(2000, 2, 29) < CivilDate(2000, 3, 1)
    for bad in [(2001, 2, 29), (2001, 4, 31), (2001, 0, 1), (2001, 1, 0), (10**9, 1, 1)]:
        with pytest.raises(ValueError):
            CivilDate(*bad)


def test_ordinals_round_trip_the_whole_year():
    for year in (1900, 1932, 2000, 2001, 0, -4):
        last = 366 if is_leap_year(year) else 365
        for ordinal in range(1, last + 1):
            assert CivilDate.from_year_day(year, ordinal).day_of_year == ordinal
        with pytest.raises(ValueError):
            CivilDate.from_year_day(year, last + 1)
    assert CivilDate.from_year_day(2020, 60) == CivilDate(2020, 2, 29)
    assert CivilDate.from_year_day(2019, 60) == CivilDate(2019, 3, 1)


def test_epoch_ordinal():
    assert CivilDate(1970, 1, 1).to_ordinal() == 0
    assert CivilDate(1969, 12, 31).to_ordinal() == -1
    assert CivilDate(2000, 3, 1).to_ordinal() - CivilDate(2000, 2, 28).to_ordinal() == 2


def test_iso_forms():
    assert CivilDate(5, 1, 2).iso() == "0005-01-02"
    assert CivilDate(-4, 1, 2).iso() == "-0004-01-02"
    assert CivilDate(12020, 1, 2).iso() == "+12020-01-02"
