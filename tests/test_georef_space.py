"""Step 13a: the SPACE presence, numeric and ordering Tests, against recorded Java results."""

import json
from pathlib import Path

import pytest

from bdq_qc.georef import number, presence, ranges, registry

_DATA = Path(__file__).parent / "data" / "space_java_parity.jsonl"
_FUNCTIONS = {
    name.upper(): function
    for module in (presence, ranges)
    for name, function in vars(module).items()
    if name.startswith("validation_")
}
# The Java signature order of VALIDATION_LOCATION_NOTEMPTY; the standard's order differs.
_LOCATION_JAVA = [
    "higherGeography",
    "higherGeographyID",
    "continent",
    "waterBody",
    "islandGroup",
    "island",
    "country",
    "countryCode",
    "stateProvince",
    "county",
    "municipality",
    "locality",
    "locationID",
    "verbatimLocality",
    "verbatimCoordinates",
    "verbatimLatitude",
    "verbatimLongitude",
    "decimalLatitude",
    "decimalLongitude",
    "footprintWKT",
]
_LESS_THAN = (
    "VALIDATION_MINDEPTH_LESSTHAN_MAXDEPTH",
    "VALIDATION_MINELEVATION_LESSTHAN_MAXELEVATION",
)
_IPNM = ["INTERNAL_PREREQUISITES_NOT_MET", None]


def _outcome(response):
    result = response.result
    value = result.value if hasattr(result, "value") else result
    return [response.status.value, value or None]


def _python_args(row):
    if row["op"] != "VALIDATION_LOCATION_NOTEMPTY":
        return row["args"]
    java = dict(zip(_LOCATION_JAVA, row["args"], strict=True))
    standard = [term.removeprefix("dwc:") for term in registry.info(row["op"]).terms("ActedUpon")]
    return [java[name] for name in standard]


def _rows():
    with _DATA.open(encoding="utf-8") as handle:
        return [json.loads(line) for line in handle]


def test_recorded_java_results():
    rows = _rows()
    assert len(rows) > 3000
    assert {row["op"] for row in rows} == set(_FUNCTIONS)
    different = []
    for row in rows:
        actual = _outcome(_FUNCTIONS[row["op"]](*_python_args(row)))
        if actual != [row["java"][0], row["java"][1]]:
            different.append((row, actual))
    # Discrepancy: Java reads the maximum of the ordered pair with Double.parseDouble alone, so
    # 1e2, +5, NaN, Infinity or 5d pass there; here both values use the same strict reading.
    for row, actual in different:
        assert row["op"] in _LESS_THAN
        maximum = row["args"][1]
        with pytest.raises(ValueError):
            number.read_number(maximum, "dwc:maximum")
        assert actual == _IPNM
    assert different


def test_parameters_default_and_reject_unreadable_values():
    f = ranges.validation_maxdepth_inrange
    assert _outcome(f("11000", None, None)) == ["RUN_HAS_RESULT", "COMPLIANT"]
    assert _outcome(f("11001", "", " ")) == ["RUN_HAS_RESULT", "NOT_COMPLIANT"]
    assert _outcome(f("50", "0", "100")) == ["RUN_HAS_RESULT", "COMPLIANT"]
    assert _outcome(f("50", "0", "10")) == ["RUN_HAS_RESULT", "NOT_COMPLIANT"]
    assert _outcome(f("50", "0", "x")) == _IPNM
    g = ranges.validation_minelevation_inrange
    assert _outcome(g("-430", None, None)) == ["RUN_HAS_RESULT", "COMPLIANT"]
    assert _outcome(g("-431", None, None)) == ["RUN_HAS_RESULT", "NOT_COMPLIANT"]
    assert _outcome(g("8850.0", None, None)) == ["RUN_HAS_RESULT", "COMPLIANT"]


def test_number_reading():
    for text in ("12.5", " -0 ", "5.", ".5", "-.5", "\t7\t", "1" * 310):
        assert isinstance(number.read_number(text, "t"), float)
    assert number.read_number("1" * 310, "t") == float("inf")
    for text in (
        "12,5",
        "1e2",
        "+5",
        "NaN",
        "Infinity",
        "-",
        ".",
        "1.2.3",
        "--5",
        "\n5",
        "٣",
        "5d",
    ):
        with pytest.raises(ValueError):
            number.read_number(text, "t")


def test_signed_zero_and_decimal_comma():
    f = ranges.validation_coordinates_notzero
    assert _outcome(f("-0", "0.0")) == ["RUN_HAS_RESULT", "NOT_COMPLIANT"]
    assert _outcome(f("0", "0.0001")) == ["RUN_HAS_RESULT", "COMPLIANT"]
    assert _outcome(f("0", "0,5")) == _IPNM
    assert _outcome(f("", "0")) == _IPNM


def test_country_notempty_high_seas():
    f = presence.validation_country_notempty
    assert _outcome(f("", "XZ")) == ["RUN_HAS_RESULT", "COMPLIANT"]
    assert _outcome(f("", " XZ")) == ["RUN_HAS_RESULT", "NOT_COMPLIANT"]
    assert _outcome(f("High seas", "")) == ["RUN_HAS_RESULT", "COMPLIANT"]


def test_registered():
    assert len(_FUNCTIONS) == 16
    assert len(registry) == 16
