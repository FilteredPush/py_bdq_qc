"""Step 5: the TIME Validations, with cases from DwcEventDQTest and recorded Java results."""

import json
from datetime import date
from pathlib import Path

import pytest

from bdq_qc.date import registry, temporal
from bdq_qc.ffdq import ComplianceValue, ResultState
from bdq_qc.ffdq.standard import standard_tests

PARITY = Path(__file__).parent / "data" / "time_java_parity.jsonl"
RHR = ResultState.RUN_HAS_RESULT
IPNM = ResultState.INTERNAL_PREREQUISITES_NOT_MET
COMPLIANT = ComplianceValue.COMPLIANT
NOT_COMPLIANT = ComplianceValue.NOT_COMPLIANT

STEP_5 = {
    "VALIDATION_EVENTDATE_NOTEMPTY": temporal.validation_eventdate_notempty,
    "VALIDATION_YEAR_NOTEMPTY": temporal.validation_year_notempty,
    "VALIDATION_EVENTTEMPORAL_NOTEMPTY": temporal.validation_eventtemporal_notempty,
    "VALIDATION_DAY_INRANGE": temporal.validation_day_inrange,
    "VALIDATION_DAY_STANDARD": temporal.validation_day_standard,
    "VALIDATION_MONTH_STANDARD": temporal.validation_month_standard,
    "VALIDATION_YEAR_INRANGE": temporal.validation_year_inrange,
    "VALIDATION_STARTDAYOFYEAR_INRANGE": temporal.validation_startdayofyear_inrange,
    "VALIDATION_ENDDAYOFYEAR_INRANGE": temporal.validation_enddayofyear_inrange,
}


def outcome(response):
    return response.status, response.result


def test_registered_with_the_standard_metadata():
    standard = {test.label: test for test in standard_tests()}
    for label in STEP_5:
        info = registry.info(label)
        assert registry.lookup(info.guid) is registry.lookup(label)
        assert registry.lookup(info.version) is registry.lookup(label)
        assert (info.guid, info.version) == (standard[label].guid, standard[label].version)
        assert info.kind == "Validation" and info.resource_type == "SingleRecord"
    assert len(registry) == 19  # with the Step 6 Amendments and the Step 7 Tests


def test_arguments_by_term():
    def terms(label):
        return [(a.role, a.term) for a in registry.info(label).arguments]

    assert terms("VALIDATION_DAY_INRANGE") == [
        ("ActedUpon", "dwc:day"),
        ("ActedUpon", "dwc:month"),
        ("ActedUpon", "dwc:year"),
    ]
    assert terms("VALIDATION_YEAR_INRANGE") == [
        ("ActedUpon", "dwc:year"),
        ("Parameter", "bdqval:earliestValidDate"),
        ("Parameter", "bdqval:latestValidDate"),
    ]
    assert terms("VALIDATION_STARTDAYOFYEAR_INRANGE") == [
        ("ActedUpon", "dwc:startDayOfYear"),
        ("Consulted", "dwc:eventDate"),
    ]
    assert len(terms("VALIDATION_EVENTTEMPORAL_NOTEMPTY")) == 7


@pytest.mark.parametrize("value", [None, "", " ", "\n", "\t", "\x00", "\x0e\x0f"])
def test_notempty_empty(value):
    for function in (temporal.validation_eventdate_notempty, temporal.validation_year_notempty):
        assert outcome(function(value)) == (RHR, NOT_COMPLIANT)


@pytest.mark.parametrize("value", ["-1", "foo", "null", "NULL", "none", "0", "1980-01-01"])
def test_notempty_not_empty(value):
    for function in (temporal.validation_eventdate_notempty, temporal.validation_year_notempty):
        assert outcome(function(value)) == (RHR, COMPLIANT)


def test_eventtemporal_notempty():
    function = temporal.validation_eventtemporal_notempty
    assert outcome(function(*[None] * 7)) == (RHR, NOT_COMPLIANT)
    assert outcome(function("", " ", "\t", "\x00", None, "\n", "")) == (RHR, NOT_COMPLIANT)
    for position in range(7):
        values = [None] * 7
        values[position] = "x"
        assert outcome(function(*values)) == (RHR, COMPLIANT)


@pytest.mark.parametrize("value", [None, "", "  ", "\x00"])
def test_day_and_month_standard_empty(value):
    assert outcome(temporal.validation_day_standard(value)) == (IPNM, None)
    assert outcome(temporal.validation_month_standard(value)) == (IPNM, None)


@pytest.mark.parametrize("value", [str(n) for n in range(1, 32)] + ["01", " 1 ", "29.0", "1E1"])
def test_day_standard_compliant(value):
    assert outcome(temporal.validation_day_standard(value)) == (RHR, COMPLIANT)


@pytest.mark.parametrize(
    "value",
    [*map(str, [0, -1, 32, 33, 40, 2147483647, -2147483648]), "1.5", "A", "1st", "Jan", "**"],
)
def test_day_standard_not_compliant(value):
    assert outcome(temporal.validation_day_standard(value)) == (RHR, NOT_COMPLIANT)


@pytest.mark.parametrize("value", [str(n) for n in range(1, 13)] + ["01", " 7 ", "12.0"])
def test_month_standard_compliant(value):
    assert outcome(temporal.validation_month_standard(value)) == (RHR, COMPLIANT)


@pytest.mark.parametrize(
    "value",
    [*map(str, [0, -1, 13, 30, 2147483648]), "1st", "Jan", "January", "v", "VII", "5.5"],
)
def test_month_standard_not_compliant(value):
    assert outcome(temporal.validation_month_standard(value)) == (RHR, NOT_COMPLIANT)


def day_in_range(year, month, day):
    return outcome(temporal.validation_day_inrange(day, month, year))


@pytest.mark.parametrize("year", range(1900, 1904))
@pytest.mark.parametrize("month", range(1, 13))
def test_day_possible_for_every_month_1_to_27(year, month):
    for day in range(1, 28):
        assert day_in_range(str(year), str(month), str(day)) == (RHR, COMPLIANT)


def test_day_in_range_month_lengths():
    lengths = (31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)
    for month, length in enumerate(lengths, start=1):
        for day in (29, 30, 31):
            if month != 2 or day != 29:
                expected = COMPLIANT if day <= length else NOT_COMPLIANT
                assert day_in_range("2001", str(month), str(day)) == (RHR, expected)


@pytest.mark.parametrize(
    ("year", "day", "expected"),
    [
        ("2001", "28", COMPLIANT),
        ("2001", "29", NOT_COMPLIANT),
        ("2001", "30", NOT_COMPLIANT),
        ("2000", "29", COMPLIANT),
        ("2000", "30", NOT_COMPLIANT),
        ("2000", "31", NOT_COMPLIANT),
        ("1900", "29", NOT_COMPLIANT),
        ("2004", "29", COMPLIANT),
        ("0", "29", COMPLIANT),
        ("-4", "29", COMPLIANT),
    ],
)
def test_february(year, day, expected):
    assert day_in_range(year, "2", day) == (RHR, expected)


@pytest.mark.parametrize("day", ["0", "-1", "32", "33", "100"])
def test_day_outside_1_to_31_is_not_compliant_without_other_terms(day):
    assert day_in_range(None, None, day) == (RHR, NOT_COMPLIANT)


@pytest.mark.parametrize("day", [None, "", " ", "x", "1.5", "1st", "29a", "2147483648"])
def test_day_in_range_unusable_day(day):
    assert day_in_range("2000", "1", day) == (IPNM, None)


@pytest.mark.parametrize("month", [None, "", "x", "Jan", "0", "13", "-1", "1.5"])
@pytest.mark.parametrize("day", ["29", "30", "31"])
def test_day_in_range_month_needed_from_29(month, day):
    assert day_in_range("2000", month, day) == (IPNM, None)


@pytest.mark.parametrize("month", [None, "", "x", "Jan", "0", "13", "-1", "1.5"])
def test_day_in_range_month_not_needed_up_to_28(month):
    assert day_in_range(None, month, "28") == (RHR, COMPLIANT)


@pytest.mark.parametrize("year", [None, "", " ", "abc", "194x", "2147483648", "1.5"])
def test_february_29_needs_a_year(year):
    assert day_in_range(year, "2", "29") == (IPNM, None)
    assert day_in_range(year, "2", "28") == (RHR, COMPLIANT)
    assert day_in_range(year, "2", "30") == (RHR, NOT_COMPLIANT)
    assert day_in_range(year, "1", "29") == (RHR, COMPLIANT)


def test_day_in_range_decimals_and_whitespace():
    assert day_in_range("2000.0", "2.0", "29.0") == (RHR, COMPLIANT)
    assert day_in_range(" 1900 ", " 2 ", " 29 ") == (RHR, NOT_COMPLIANT)


def year_in_range(year, lower="1582", upper=None):
    return outcome(temporal.validation_year_inrange(year, lower, upper))


@pytest.fixture
def clock_2026(monkeypatch):
    monkeypatch.setattr(temporal, "_clock", lambda: date(2026, 12, 14))


@pytest.mark.parametrize(
    ("year", "lower", "upper", "expected"),
    [
        ("1599", "1582", "2100", COMPLIANT),
        ("1582", "1582", "2100", COMPLIANT),
        ("1581", "1582", "2100", NOT_COMPLIANT),
        ("1600", "1700", "1900", NOT_COMPLIANT),
        ("1900", "1700", "1900", COMPLIANT),
        ("1901", "1700", "1900", NOT_COMPLIANT),
        ("0", "1582", "2100", NOT_COMPLIANT),
        ("9999", "1582", "2100", NOT_COMPLIANT),
        ("-5", "-10", "5", COMPLIANT),
        (" 1900.0 ", "1582", "2100", COMPLIANT),
    ],
)
def test_year_in_range(year, lower, upper, expected):
    assert year_in_range(year, lower, upper) == (RHR, expected)


@pytest.mark.parametrize("year", [None, "", " ", "194x", "XXXX", "null", "667x", "2147483648"])
def test_year_in_range_unusable_year(year):
    assert year_in_range(year, "1582", "2100") == (IPNM, None)


@pytest.mark.parametrize(("lower", "upper"), [("x", "2000"), ("1582", "y"), ("", "2000")])
def test_year_in_range_unusable_bounds(lower, upper):
    assert year_in_range("1900", lower, upper) == (IPNM, None)


def test_year_in_range_defaults(clock_2026):
    assert outcome(temporal.validation_year_inrange("1582")) == (RHR, COMPLIANT)
    assert outcome(temporal.validation_year_inrange("1581")) == (RHR, NOT_COMPLIANT)
    assert outcome(temporal.validation_year_inrange("2026")) == (RHR, COMPLIANT)
    assert outcome(temporal.validation_year_inrange("2027")) == (RHR, NOT_COMPLIANT)
    assert year_in_range("2027", "1582", None) == (RHR, NOT_COMPLIANT)
    assert year_in_range("1500", None, None) == (RHR, NOT_COMPLIANT)
    assert year_in_range("1582", None, None) == (RHR, COMPLIANT)


def test_year_in_range_uses_the_current_year():
    this_year = date.today().year
    assert year_in_range(str(this_year)) == (RHR, COMPLIANT)
    assert year_in_range(str(this_year + 1)) == (RHR, NOT_COMPLIANT)


DAY_OF_YEAR = {
    "start": temporal.validation_startdayofyear_inrange,
    "end": temporal.validation_enddayofyear_inrange,
}


@pytest.fixture(params=DAY_OF_YEAR)
def day_of_year(request):
    function = DAY_OF_YEAR[request.param]
    return lambda value, event_date=None: outcome(function(value, event_date))


@pytest.mark.parametrize("year", range(1900, 1904))
def test_days_1_to_365_without_a_date(day_of_year, year):
    for day in range(1, 366):
        assert day_of_year(str(day), str(year)) == (RHR, COMPLIANT)
    assert day_of_year("1") == (RHR, COMPLIANT)


@pytest.mark.parametrize("value", [None, "", " ", "\x00"])
def test_day_of_year_empty(day_of_year, value):
    assert day_of_year(value, "2020") == (IPNM, None)


@pytest.mark.parametrize(
    "value", ["0", "-1", "367", "400", "x", "1.5", "366.5", "1st", "2147483648"]
)
def test_day_of_year_not_compliant(day_of_year, value):
    assert day_of_year(value, "2020") == (RHR, NOT_COMPLIANT)


@pytest.mark.parametrize("value", ["60.0", " 60 ", "3.65E2", "366.0"])
def test_day_of_year_decimals(day_of_year, value):
    expected = COMPLIANT
    assert day_of_year(value, "2020-03-01") == (RHR, expected)


@pytest.mark.parametrize(
    ("event_date", "expected"),
    [
        ("1932", COMPLIANT),
        ("1932-12-01", COMPLIANT),
        ("2000", COMPLIANT),
        ("1900", NOT_COMPLIANT),
        ("2001", NOT_COMPLIANT),
        ("2001-05-06", NOT_COMPLIANT),
        ("0800", COMPLIANT),
        ("-0004", COMPLIANT),
        ("0004 BCE", COMPLIANT),
        ("1900-366", IPNM),
    ],
)
def test_366_needs_a_leap_year(day_of_year, event_date, expected):
    if expected is IPNM:
        assert day_of_year("366", event_date) == (IPNM, None)
    else:
        assert day_of_year("366", event_date) == (RHR, expected)


@pytest.mark.parametrize("event_date", [None, "", "  ", "foo", "2019-02-29", "2020/2019", "1/2"])
def test_366_needs_an_interpretable_date(day_of_year, event_date):
    assert day_of_year("366", event_date) == (IPNM, None)
    assert day_of_year("365", event_date) == (RHR, COMPLIANT)


def test_366_uses_the_start_or_end_year_of_a_range():
    start = temporal.validation_startdayofyear_inrange
    end = temporal.validation_enddayofyear_inrange
    assert outcome(start("366", "2019-12-31/2020-01-05")) == (RHR, NOT_COMPLIANT)
    assert outcome(end("366", "2019-12-31/2020-01-05")) == (RHR, COMPLIANT)
    assert outcome(start("366", "2020-01-01/2021-01-05")) == (RHR, COMPLIANT)
    assert outcome(end("366", "2020-01-01/2021-01-05")) == (RHR, NOT_COMPLIANT)
    assert outcome(start("366", "1949-01-15T12:34/1949-01-20T17:00")) == (RHR, NOT_COMPLIANT)
    assert outcome(end("366", "1980-12-01")) == (RHR, COMPLIANT)


def _parity_rows():
    return [json.loads(line) for line in PARITY.read_text().splitlines()]


def _run(test, args):
    if test == "DAY_INRANGE":
        year, month, day = args
        return temporal.validation_day_inrange(day, month, year)
    function = STEP_5["VALIDATION_" + test]
    return function(*args)


def _label(row):
    return f"{row['test']}:{row['args']}"


@pytest.mark.parametrize("row", _parity_rows(), ids=_label)
def test_recorded_java_results(row):
    """Java 3.2.1 (DwCEventDQ) outcomes; ``python`` marks a documented discrepancy."""
    response = _run(row["test"], row["args"])
    actual = response.status.value + (f"/{response.result.value}" if response.result else "")
    assert actual == row.get("python", row["java"])
    assert ("note" in row) == ("python" in row)
