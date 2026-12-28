"""Step 5: event date intervals, with cases from LocalDateIntervalTest and recorded Java results."""

import json
from pathlib import Path

import pytest

from bdq_qc.date.civil import CivilDate
from bdq_qc.date.interval import (
    DateInterval,
    DateOrderError,
    DateParseError,
    EmptyDateError,
    EventDateError,
)

PARITY = Path(__file__).parent / "data" / "event_date_java_parity.jsonl"


def parse(text):
    interval = DateInterval.parse(text)
    return interval.start.iso(), interval.end.iso()


@pytest.mark.parametrize(
    ("text", "span", "rendered"),
    [
        ("1950-02-03", ("1950-02-03",) * 2, "1950-02-03"),
        ("1880-02", ("1880-02-01", "1880-02-29"), "1880-02"),
        ("1881-02", ("1881-02-01", "1881-02-28"), "1881-02"),
        ("1932", ("1932-01-01", "1932-12-31"), "1932"),
        ("0063", ("0063-01-01", "0063-12-31"), "0063"),
        ("0000", ("0000-01-01", "0000-12-31"), "0000"),
        ("1900-003", ("1900-01-03",) * 2, "1900-01-03"),
        ("2020-366", ("2020-12-31",) * 2, "2020-12-31"),
        ("2000 BCE", ("-2000-01-01", "-2000-12-31"), "-2000"),
        ("-100", ("-0100-01-01", "-0100-12-31"), "-0100"),
        ("19000101", ("1900-01-01",) * 2, "1900-01-01"),
        ("1963-03-08T04", ("1963-03-08",) * 2, "1963-03-08"),
        ("1949-01-15T12:34/1949-01-20T17:00", ("1949-01-15", "1949-01-20"), None),
        ("1949-12-31T02/1951-05-06", ("1949-12-31", "1951-05-06"), None),
        ("1881-02-03/05", ("1881-02-03", "1881-02-05"), "1881-02-03/1881-02-05"),
        ("2020-01-01/01-05", ("2020-01-01", "2020-01-05"), None),
        ("2020-01/03", ("2020-01-01", "2020-03-31"), None),
        ("1900/1901", ("1900-01-01", "1901-12-31"), "1900-01-01/1901-12-31"),
        ("2000 BCE/1000 BCE", ("-2000-01-01", "-1000-12-31"), None),
        ("2020-01-01/2020-01", ("2020-01-01", "2020-01-31"), "2020-01"),
        ("+12020-01-01", ("+12020-01-01",) * 2, None),
        ("2020-01-01T10:30:15.123+01:00", ("2020-01-01",) * 2, None),
        ("2020-01-01T24:00", ("2020-01-01",) * 2, None),
    ],
)
def test_valid_dates(text, span, rendered):
    assert parse(text) == span
    if rendered is not None:
        assert DateInterval.parse(text).to_string() == rendered


@pytest.mark.parametrize("text", [None, "", "   ", "\t", "\x00", "/1900-01-05", "1900/ "])
def test_empty(text):
    with pytest.raises(EmptyDateError):
        DateInterval.parse(text)


@pytest.mark.parametrize(
    "text",
    [
        "foo",
        "1942-12-34",
        "1942-15-01",
        "1942-5-1",
        "1942-5",
        "1",
        "63",
        "063",
        "2019-02-29",
        "2019-366",
        "2020-000",
        "2020-367",
        "-0",
        "0 BCE",
        "1000 bce",
        "12345 BCE",
        "2020-W01-1",
        " 2020-01-01",
        "2020-01-01 ",
        "2020-01-01\n",
        "２０２０-01-01",
        "2020/2021/",
        "2020//2021",
        "2020/",
        "2020-01T10:00",
        "1900-003T10:00",
        "2020-01-01T",
        "2020-01-01T4",
        "2020-01-01T04:2",
        "2020-01-01T25",
        "2020-01-01T10:60",
        "2020-01-01T10:30:60",
        "2020-01-01T10:30+19:00",
        "2020-01-01T10:30UTC",
        "2020-01-01T10:30:15.",
        "2020-01-01T24:30",
        "+2020-01-01",
        "+1000000000-01-01",
        "2020-01-01Z ",
    ],
)
def test_invalid_dates(text):
    with pytest.raises(EventDateError):
        DateInterval.parse(text)


@pytest.mark.parametrize("text", ["2021/2020", "2020-01-05/2020-01-01", "1000 BCE/2000 BCE"])
def test_range_order(text):
    with pytest.raises(DateOrderError):
        DateInterval.parse(text)


def test_error_hierarchy():
    assert issubclass(DateOrderError, DateParseError)
    assert issubclass(EmptyDateError, EventDateError)
    assert not issubclass(EmptyDateError, DateParseError)


def test_interval_relations():
    year = DateInterval.parse("2020")
    spring = DateInterval.parse("2020-03/05")
    later = DateInterval.parse("2021-01-01")
    assert year.contains(spring) and not spring.contains(year)
    assert year.overlaps(spring) and not year.overlaps(later)
    assert later.is_single_day and not year.is_single_day
    assert year.duration_days == 366 and later.duration_days == 1
    assert year.start_year_is_leap() and year.end_year_is_leap()
    with pytest.raises(DateOrderError):
        DateInterval(CivilDate(2020, 1, 2), CivilDate(2020, 1, 1))


def _parity_rows():
    return [json.loads(line) for line in PARITY.read_text().splitlines()]


@pytest.mark.parametrize("row", _parity_rows(), ids=lambda r: repr(r["text"]))
def test_recorded_java_results(row):
    """Java 3.2.1 (LocalDateInterval) outcomes; ``python`` marks documented stricter forms."""
    expected = row.get("python", row["java"])
    assert ("note" in row) == ("python" in row)
    try:
        interval = DateInterval.parse(row["text"])
        actual = ["OK", interval.start.iso(), interval.end.iso()]
    except EventDateError:
        actual = ["ERROR"]
    assert actual == expected
