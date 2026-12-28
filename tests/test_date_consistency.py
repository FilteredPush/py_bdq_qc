"""The Step 9 TIME Tests, replayed against recorded Java 3.2.1 outcomes."""

import json
from datetime import date
from pathlib import Path

import pytest

from bdq_qc.date import consistency, otherdate, temporal

_DATA = Path(__file__).parent / "data"
_FUNCTIONS = {
    "CONS": consistency.validation_event_consistent,
    "STD": otherdate.validation_dateidentified_standard,
    "RNG": otherdate.validation_dateidentified_inrange,
    "AM": otherdate.amendment_dateidentified_standardized,
}


def _rows(name):
    with (_DATA / name).open(encoding="utf-8") as handle:
        return [json.loads(line) for line in handle]


def _value(response):
    result = response.result
    return result.value if hasattr(result, "value") else result


def _check(row):
    """``python`` marks a documented discrepancy with the Java reference."""
    response = _FUNCTIONS[row["op"]](*row["args"])
    state, value = row.get("python", row["java"])
    assert response.status.value == state
    assert (_value(response) or None) == (value or None)
    assert ("note" in row) == ("python" in row)


@pytest.mark.parametrize(
    "name",
    [
        "consistency_java_parity.jsonl",
        "otherdate_standard_java_parity.jsonl",
        "otherdate_inrange_java_parity.jsonl",
        "otherdate_amendment_java_parity.jsonl",
    ],
)
def test_recorded_java_results(name):
    for row in _rows(name):
        _check(row)


def test_inrange_defaults(monkeypatch):
    monkeypatch.setattr(temporal, "_clock", lambda: date(2026, 12, 28))
    f = otherdate.validation_dateidentified_inrange
    assert f("1752-12-31", "", "", "", "").result.value == "NOT_COMPLIANT"
    assert f("1753-01-01", "", "", "", "").result.value == "COMPLIANT"
    assert f("2026-12-28", "", "", "", "").result.value == "COMPLIANT"
    assert f("2026-12-29", "", "", "", "").result.value == "NOT_COMPLIANT"
    assert f("2000", "2001", "", "", "").result.value == "NOT_COMPLIANT"
    assert f("2000", "2001", "", "", "false").result.value == "COMPLIANT"


def test_inrange_requires_inclusive_containment():
    f = otherdate.validation_dateidentified_inrange
    assert f("2000/2001", "", "2000-06-15", "2100", "false").result.value == "NOT_COMPLIANT"


def test_amendment_swaps_day_and_month():
    f = otherdate.amendment_dateidentified_standardized
    assert f("2020-31-05").result == {"dwc:dateIdentified": "2020-05-31"}
    assert f("2020-05-31").status.value == "NOT_AMENDED"
    assert f("").status.value == "INTERNAL_PREREQUISITES_NOT_MET"


def test_consistency_cases():
    f = consistency.validation_event_consistent
    assert f("2020-02-05", "2020", "2", "5", "36", "36").result.value == "COMPLIANT"
    assert f("2020-02-05", "2019", "", "", "", "").result.value == "NOT_COMPLIANT"
    assert f("2020-02-05", "", "", "x", "", "").result.value == "NOT_COMPLIANT"
    assert f("2020-01-01/2020-12-31", "", "", "5", "", "").result.value == "NOT_COMPLIANT"
    assert f("", "2020", "", "", "", "").status.value == "INTERNAL_PREREQUISITES_NOT_MET"
    assert f("2020-02-05", "", "", "", "", "").status.value == "INTERNAL_PREREQUISITES_NOT_MET"
