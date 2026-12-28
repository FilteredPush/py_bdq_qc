"""Step 7: the dwc:eventDate Tests, with the TG2 validation rows and recorded Java results."""

import json
from datetime import date
from pathlib import Path

import pytest

from bdq_qc.date import eventdate, registry, temporal
from bdq_qc.ffdq import ComplianceValue, ResultState
from bdq_qc.ffdq.standard import standard_tests

PARITY = Path(__file__).parent / "data" / "eventdate_java_parity.jsonl"
RHR = ResultState.RUN_HAS_RESULT
IPNM = ResultState.INTERNAL_PREREQUISITES_NOT_MET
COMPLIANT = ComplianceValue.COMPLIANT
NOT_COMPLIANT = ComplianceValue.NOT_COMPLIANT

LABELS = [
    "VALIDATION_EVENTDATE_STANDARD",
    "VALIDATION_EVENTDATE_INRANGE",
    "AMENDMENT_EVENTDATE_STANDARDIZED",
    "MEASURE_EVENTDATE_DURATIONINSECONDS",
]
standard = eventdate.validation_eventdate_standard
inrange = eventdate.validation_eventdate_inrange
amend = eventdate.amendment_eventdate_standardized
measure = eventdate.measure_eventdate_durationinseconds


@pytest.fixture(autouse=True)
def clock_2026(monkeypatch):
    monkeypatch.setattr(temporal, "_clock", lambda: date(2026, 12, 28))


def outcome(response):
    return response.status, response.result


def test_registered_with_the_standard_metadata():
    published = {test.label: test for test in standard_tests()}
    for label in LABELS:
        info = registry.info(label)
        assert registry.lookup(info.guid) is registry.lookup(label)
        assert registry.lookup(info.version) is registry.lookup(label)
        assert (info.guid, info.version) == (published[label].guid, published[label].version)
        assert info.resource_type == "SingleRecord"
    assert len(registry) == 15


def test_standard():
    assert outcome(standard("")) == (IPNM, None)
    assert outcome(standard(None)) == (IPNM, None)
    assert outcome(standard("\x00")) == (IPNM, None)
    for good in ("1880-05-08", "1880-05", "1880", "1880-05-08/10", "2007-03-01T13:00Z/2008-05-11"):
        assert outcome(standard(good)) == (RHR, COMPLIANT), good
    for bad in ("1880-5-8", "2021/10/28", "X", "95", "2021-28-10"):
        assert outcome(standard(bad)) == (RHR, NOT_COMPLIANT), bad


def test_leap_seconds_are_rejected_everywhere():
    text = "2016-12-31T23:59:60Z"
    assert outcome(standard(text)) == (RHR, NOT_COMPLIANT)
    assert outcome(inrange(text)) == (IPNM, None)
    assert outcome(measure(text)) == (IPNM, None)
    assert outcome(measure("2016-12-31T23:59:59Z/2017-01-01T00:00:00Z")) == (RHR, 1)


def test_inrange_defaults_and_bounds():
    assert outcome(inrange("1880-05-08")) == (RHR, COMPLIANT)
    assert outcome(inrange("1582-11-14")) == (RHR, NOT_COMPLIANT)
    assert outcome(inrange("2026-12-31")) == (RHR, COMPLIANT)
    assert outcome(inrange("2027-01-01")) == (RHR, NOT_COMPLIANT)
    assert outcome(inrange("1880-05-08/2027-01-01")) == (RHR, NOT_COMPLIANT)
    assert outcome(inrange("1900-06", "1900-01-01", "1900-12-31")) == (RHR, COMPLIANT)
    assert outcome(inrange("1899-12-31", "1900-01-01", "1900-12-31")) == (RHR, NOT_COMPLIANT)
    assert outcome(inrange("1900", "1900-06", "1900-12-31")) == (RHR, NOT_COMPLIANT)
    assert outcome(inrange("", "1900", "1901")) == (IPNM, None)
    assert outcome(inrange("1880-5-8")) == (IPNM, None)
    assert outcome(inrange("1900", "garbage", "1901")) == (IPNM, None)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("2021-28-10", "2021-10-28"),
        ("2021/10/28", "2021-10-28"),
        ("28 Oct 2021", "2021-10-28"),
        ("Oct 2021", "2021-10"),
        ("1990s", "1990-01-01/1999-12-31"),
    ],
)
def test_amended(text, expected):
    response = amend(text)
    assert response.status == ResultState.AMENDED, text
    assert response.result == {"dwc:eventDate": expected}


@pytest.mark.parametrize("text", ["1880-05-08", "10-28", "21-10-28", "null", "X", "10/11/2021"])
def test_not_amended(text):
    response = amend(text)
    assert outcome(response) == (ResultState.NOT_AMENDED, None), text


def test_amendment_empty():
    assert outcome(amend("")) == (IPNM, None)
    assert outcome(amend("\x0e\x0f")) == (IPNM, None)


@pytest.mark.parametrize(
    ("text", "seconds"),
    [
        ("1880-05-08", 86400),
        ("1880-05-08/10", 259200),
        ("2007", 31536000),
        ("1980", 31622400),
        ("2007-03-01T13:00:00Z/2008-05-11T15:30:00Z", 37765800),
        ("1949-01-15T12:34:56", 0),
        ("1949-01-15T00:00/1949-01-15T24:00", 86400),
        ("1949-01-15T12/1949-01-15T12.5", 1800),
    ],
)
def test_measure(text, seconds):
    assert outcome(measure(text)) == (RHR, seconds)


@pytest.mark.parametrize(
    "text",
    ["", "95", "X", "1949-01-15T12:00/1949-01-16", "1949-01-15T12:00/1949-01-15T10:00"],
)
def test_measure_prerequisites_not_met(text):
    assert outcome(measure(text)) == (IPNM, None)


def _parity_rows():
    return [json.loads(line) for line in PARITY.read_text(encoding="utf-8").splitlines()]


def _label(row):
    return f"{row['text']}|{row.get('earliest')}|{row.get('latest')}"


def _flat(state, value):
    if value is None:
        return [state.value, None]
    return [state.value, value.value if isinstance(value, ComplianceValue) else str(value)]


@pytest.mark.parametrize("row", _parity_rows(), ids=_label)
def test_recorded_java_results(row):
    """Java 3.2.1 outcomes; ``python`` marks a documented discrepancy."""
    text = row["text"]
    expected = {**row["java"], **row.get("python", {})}
    if expected["amend"][0] == "NOT_RUN":
        expected["amend"] = ["NOT_AMENDED", None]
    standard_response = standard(text)
    inrange_response = inrange(text, row.get("earliest"), row.get("latest"))
    amend_response = amend(text)
    measure_response = measure(text)
    actual = {
        "standard": _flat(standard_response.status, standard_response.result),
        "inrange": _flat(inrange_response.status, inrange_response.result),
        "amend": [
            amend_response.status.value,
            amend_response.result["dwc:eventDate"] if amend_response.result else None,
        ],
        "measure": _flat(measure_response.status, measure_response.result),
    }
    assert actual == expected
    assert ("note" in row) == ("python" in row)
