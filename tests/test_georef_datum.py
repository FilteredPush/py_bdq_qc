"""Step 13b: the country code and geodetic datum Tests, against recorded Java results."""

import json
from pathlib import Path

from bdq_qc.georef import country, datum, registry

_DATA = Path(__file__).parent / "data" / "datum_java_parity.jsonl"
_FUNCTIONS = {
    "VALIDATION_COUNTRYCODE_STANDARD": country.validation_countrycode_standard,
    "VALIDATION_GEODETICDATUM_STANDARD": datum.validation_geodeticdatum_standard,
    "AMENDMENT_GEODETICDATUM_STANDARDIZED": datum.amendment_geodeticdatum_standardized,
    "AMENDMENT_GEODETICDATUM_ASSUMEDDEFAULT": datum.amendment_geodeticdatum_assumeddefault,
}
_COMPLIANT = ["RUN_HAS_RESULT", "COMPLIANT"]
_NOT_COMPLIANT = ["RUN_HAS_RESULT", "NOT_COMPLIANT"]
_IPNM = ["INTERNAL_PREREQUISITES_NOT_MET", None]


def _outcome(response):
    result = response.result
    value = result.value if hasattr(result, "value") else result
    return [response.status.value, value or None]


def _rows():
    with _DATA.open(encoding="utf-8") as handle:
        return [json.loads(line) for line in handle]


def test_recorded_java_results():
    rows = _rows()
    assert len(rows) > 20000
    assert {row["op"] for row in rows} == set(_FUNCTIONS)
    different = []
    for row in rows:
        actual = _outcome(_FUNCTIONS[row["op"]](*row["args"]))
        if actual != row["java"]:
            different.append((row, actual))
    kinds = set()
    for row, actual in different:
        op, java = row["op"], row["java"]
        if op == "VALIDATION_COUNTRYCODE_STANDARD":
            # Java's list has the typo "TLa" for Timor-Leste.
            assert row["args"] == ["TL"] and actual == _COMPLIANT
            kinds.add("TL")
        elif op == "AMENDMENT_GEODETICDATUM_STANDARDIZED":
            # Java's branch for a bare 4326 compares to the literal "^4326$" and is never taken.
            assert row["args"] == ["^4326$"] and actual == ["NOT_AMENDED", None]
            kinds.add("4326")
        else:
            # Java throws on unreadable numbers and out-of-grid positions, and reads NaN as 0.
            assert actual[0] == "FILLED_IN"
            assert actual[1] == {"dwc:geodeticDatum": "EPSG:4326"}
            assert java[0] in ("EXCEPTION", "AMENDED")
            kinds.add("shift")
    assert kinds == {"TL", "4326", "shift"}


def test_country_code():
    f = country.validation_countrycode_standard
    assert _outcome(f("ZZ")) == _COMPLIANT
    assert _outcome(f("XZ")) == _COMPLIANT
    assert _outcome(f("us")) == _NOT_COMPLIANT
    assert _outcome(f(" US")) == _NOT_COMPLIANT
    assert _outcome(f(" ")) == _IPNM
    assert _outcome(f(None)) == _IPNM


def test_datum_standard_codes_and_forms():
    f = datum.validation_geodeticdatum_standard
    for value in ("EPSG:4326", "EPSG:6326", "EPSG:7030", "not recorded"):
        assert _outcome(f(value)) == _COMPLIANT
    for value in ("epsg:4326", "4326", "unknown", "WGS84", "EPSG:99999"):
        assert _outcome(f(value)) == _NOT_COMPLIANT
    assert _outcome(f("")) == _IPNM


def test_standardized_forms():
    f = datum.amendment_geodeticdatum_standardized
    assert _outcome(f("epsg:4326")) == ["AMENDED", {"dwc:geodeticDatum": "EPSG:4326"}]
    assert _outcome(f("epsg4326")) == ["AMENDED", {"dwc:geodeticDatum": "EPSG:4326"}]
    assert _outcome(f("WGS 84")) == ["AMENDED", {"dwc:geodeticDatum": "EPSG:4326"}]
    assert _outcome(f("Not Recorded")) == ["AMENDED", {"dwc:geodeticDatum": "not recorded"}]
    assert _outcome(f("not recorded")) == ["NOT_AMENDED", None]
    assert _outcome(f("EPSG:4326")) == ["NOT_AMENDED", None]
    assert _outcome(f("4326")) == ["NOT_AMENDED", None]
    assert _outcome(f(" ")) == _IPNM


def test_assumed_default():
    f = datum.amendment_geodeticdatum_assumeddefault
    assert _outcome(f("50", "", "-30", "130")) == [
        "AMENDED",
        {"dwc:geodeticDatum": "EPSG:4326", "dwc:coordinateUncertaintyInMeters": "2836"},
    ]
    assert _outcome(f("", "", "-30", "130", "EPSG:4269")) == [
        "FILLED_IN",
        {"dwc:geodeticDatum": "EPSG:4269"},
    ]
    assert _outcome(f("50", "WGS84", "-30", "130")) == ["NOT_AMENDED", None]
    assert _outcome(f("50", "", "-30", "130", " ")) == _outcome(f("50", "", "-30", "130"))
    # Unreadable numbers fill in the datum only, where Java throws.
    assert _outcome(f("x", "", "-30", "130")) == ["FILLED_IN", {"dwc:geodeticDatum": "EPSG:4326"}]
    assert _outcome(f("1", "", "0", "200"))[0] == "FILLED_IN"


def test_registered():
    for label in _FUNCTIONS:
        assert label in registry.labels()
