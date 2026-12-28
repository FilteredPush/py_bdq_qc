"""The Step 8 Amendments and the verbatim parity data."""

import json
from pathlib import Path

import pytest

from bdq_qc.date import construct
from bdq_qc.date.verbatim import extract_date_from_verbatim

_DATA = Path(__file__).parent / "data"
_FUNCTIONS = {
    "AM_VERB": construct.amendment_eventdate_from_verbatim,
    "AM_YMD": construct.amendment_eventdate_from_yearmonthday,
    "AM_YSE": construct.amendment_eventdate_from_yearstartdayofyearenddayofyear,
    "AM_EFE": construct.amendment_event_from_eventdate,
}


def _rows(name):
    with (_DATA / name).open(encoding="utf-8") as handle:
        return [json.loads(line) for line in handle]


@pytest.mark.parametrize("row", _rows("construct_java_parity.jsonl"), ids=lambda r: r["op"])
def test_recorded_java_results(row):
    """Java 3.2.1 outcomes; none of these differs."""
    response = _FUNCTIONS[row["op"]](*row["args"])
    expected_state, expected_value = row["java"]
    assert response.status.value == expected_state
    assert (response.result or None) == (expected_value or None)


@pytest.mark.parametrize("row", _rows("verbatim_java_parity.jsonl"), ids=lambda r: r["text"][:40])
def test_verbatim_matches_java(row):
    """``python`` marks a documented discrepancy with the Java reader."""
    state, result = row.get("python", row["java"])
    extracted = extract_date_from_verbatim(row["text"])
    assert [extracted.state.value, extracted.result] == [state, result]
    assert ("note" in row) == ("python" in row)


def test_from_yearmonthday_cases():
    f = construct.amendment_eventdate_from_yearmonthday
    assert f("", "2000", "II", "3").result == {"dwc:eventDate": "2000-02-03"}
    assert f("", "2000", "2", "30").status.value == "NOT_AMENDED"
    assert f("", "-2000", "", "").status.value == "NOT_AMENDED"
    assert f("x", "2000", "", "").status.value == "INTERNAL_PREREQUISITES_NOT_MET"


def test_from_yearstartend_cases():
    f = construct.amendment_eventdate_from_yearstartdayofyearenddayofyear
    assert f("", "2021", "10", "20").result == {"dwc:eventDate": "2021-01-10/2021-01-20"}
    assert f("", "2021", "20", "10").status.value == "NOT_AMENDED"
    assert f("", "2021", "0", "10").status.value == "INTERNAL_PREREQUISITES_NOT_MET"


def test_event_from_eventdate_cases():
    f = construct.amendment_event_from_eventdate
    response = f("2021-01-15/2021-02-02", "", "", "", "", "")
    assert response.result == {
        "dwc:year": "2021",
        "dwc:startDayOfYear": "15",
        "dwc:endDayOfYear": "33",
    }
