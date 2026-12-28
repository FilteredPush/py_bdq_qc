"""Step 6: the day and month Amendments (DwcEventDQTest cases and recorded Java results)."""

import json
from pathlib import Path

import pytest

from bdq_qc.date import amendments, registry
from bdq_qc.ffdq import ResultState
from bdq_qc.ffdq.standard import standard_tests

PARITY = Path(__file__).parent / "data" / "amendment_java_parity.jsonl"
AMENDED = ResultState.AMENDED
NOT_AMENDED = ResultState.NOT_AMENDED
IPNM = ResultState.INTERNAL_PREREQUISITES_NOT_MET

LABELS = {
    "DAY": ("AMENDMENT_DAY_STANDARDIZED", amendments.amendment_day_standardized, "dwc:day"),
    "MONTH": ("AMENDMENT_MONTH_STANDARDIZED", amendments.amendment_month_standardized, "dwc:month"),
}


def test_registered_with_the_standard_metadata():
    standard = {test.label: test for test in standard_tests()}
    for label, _, term in LABELS.values():
        info = registry.info(label)
        assert registry.lookup(info.guid) is registry.lookup(label)
        assert registry.lookup(info.version) is registry.lookup(label)
        assert (info.guid, info.version) == (standard[label].guid, standard[label].version)
        assert info.kind == "Amendment" and info.resource_type == "SingleRecord"
        assert [(a.role, a.term) for a in info.arguments] == [("ActedUpon", term)]
    assert len(registry) == 11


@pytest.mark.parametrize("value", [None, "", " ", "\t\n", "\x00", "\x0e\x0f"])
@pytest.mark.parametrize("function", [f for _, f, _ in LABELS.values()])
def test_empty_values_do_not_meet_prerequisites(function, value):
    response = function(value)
    assert (response.status, response.result) == (IPNM, None)
    assert response.comment


def amended(function, value, term, expected):
    response = function(value)
    assert response.status == AMENDED, value
    assert response.result == {term: expected}
    assert response.comment


def not_amended(function, value):
    response = function(value)
    assert response.status == NOT_AMENDED, value
    assert response.result is None
    assert response.comment


@pytest.mark.parametrize("day", [str(d) for d in range(1, 32)])
def test_day_already_standard(day):
    not_amended(amendments.amendment_day_standardized, day)


@pytest.mark.parametrize(
    ("day", "expected"),
    [
        ("01", "1"),
        ("001", "1"),
        ("010", "10"),
        ("031", "31"),
        (" 5 ", "5"),
        ("+5", "5"),
        ("29.0", "29"),
        ("1E1", "10"),
        ("1st", "1"),
        ("2nd.", "2"),
        ("3rd", "3"),
        ("5th", "5"),
        ("23rd", "23"),
        ("31st", "31"),
        ("12 January", "12"),
        ("5th Fri.", "5"),
        ("5)", "5"),
        ("one", "1"),
        ("One", "1"),
        (" TWENTY one ", "21"),
        ("twentyfirst", "21"),
        ("thirtyfirst", "31"),
        ("twelfth", "12"),
    ],
)
def test_day_amended(day, expected):
    amended(amendments.amendment_day_standardized, day, "dwc:day", expected)


@pytest.mark.parametrize(
    "day",
    [
        "0", "00", "32", "99", "-1", "1.5", "32nd", "0th", "99th", "X", "IV", "?", "x",
        "o1", "O1", "Feb.", "3rd Wednesday", "5th Friday", "23rd Friday",
        "day 5", "(5)", "thirtytwo", "twenteth", "2147483648", "٣", "null",
    ],
)  # fmt: skip
def test_day_not_amended(day):
    not_amended(amendments.amendment_day_standardized, day)


@pytest.mark.parametrize("month", [str(m) for m in range(1, 13)])
def test_month_already_standard(month):
    not_amended(amendments.amendment_month_standardized, month)


@pytest.mark.parametrize(
    ("month", "expected"),
    [
        ("01", "1"),
        ("009", "9"),
        ("012", "12"),
        (" 5 ", "5"),
        ("4.0", "4"),
        ("I", "1"),
        ("i", "1"),
        ("II", "2"),
        ("III", "3"),
        ("IV", "4"),
        ("V", "5"),
        ("VI", "6"),
        ("VII", "7"),
        ("VIII", "8"),
        ("IX", "9"),
        ("X", "10"),
        ("XI", "11"),
        ("XII", "12"),
        ("iv.", "4"),
        (" X ", "10"),
        ("one", "1"),
        ("Ten", "10"),
        ("二", "2"),
        ("十", "10"),
        ("十一", "11"),
        ("十二", "12"),
        ("5月", "5"),
        ("十二月", "12"),
    ],
)
def test_month_amended(month, expected):
    amended(amendments.amendment_month_standardized, month, "dwc:month", expected)


@pytest.mark.parametrize(
    "month",
    [
        "0", "13", "34", "1414", "-1", "XIII", "XIV", "IIII", "randomtext", "?", "Ma",
        "Jan", "Jan.", "January", "JAn.", "Feb.", "Février", "Fevrier", "fevrier",
        "Febbraio", "Febrero", "Februar", "eleven", "twelve", "十三", "13月", "0月",
        "1.5", "4,5", "٣", "null",
    ],
)  # fmt: skip
def test_month_not_amended(month):
    not_amended(amendments.amendment_month_standardized, month)


def test_only_the_acted_upon_term_is_changed():
    # An Amendment proposes only its own term; unrelated terms are never in the result.
    assert amendments.amendment_day_standardized("5th").result == {"dwc:day": "5"}
    assert amendments.amendment_month_standardized("V").result == {"dwc:month": "5"}
    assert registry.run_test("AMENDMENT_DAY_STANDARDIZED", {"dwc:day": "05"}).result == {
        "dwc:day": "5"
    }


def test_independent_of_the_other_date_terms():
    # Neither Test consults year or the other of day and month, so a day of 31 stays
    # as it is for any month and 29 February is not examined here.
    for value in ("31", "30", "29"):
        not_amended(amendments.amendment_day_standardized, value)


def _parity_rows():
    return [json.loads(line) for line in PARITY.read_text().splitlines()]


def _outcome(response):
    return response.status.value + (
        " " + json.dumps(response.result, sort_keys=True, ensure_ascii=False)
        if response.result
        else ""
    )


@pytest.mark.parametrize("row", _parity_rows(), ids=lambda row: f"{row['test']}:{row['arg']!r}")
def test_recorded_java_results(row):
    """Java 3.2.1 (DwCEventDQ) outcomes; ``python`` marks a documented discrepancy."""
    response = LABELS[row["test"]][1](row["arg"])
    assert _outcome(response) == row.get("python", row["java"])
    assert ("note" in row) == ("python" in row)
