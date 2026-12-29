"""Step 14: the three Amendments from verbatim values, against recorded Java results."""

import json
from pathlib import Path

import pytest

from bdq_qc.georef import registry
from bdq_qc.georef import verbatim_coordinates as vc
from bdq_qc.georef import verbatim_range as vr
from bdq_qc.georef.javanum import java_double_string, java_number_format, parse_double, parse_float

_DATA = Path(__file__).parent / "data" / "verbatim_amendment_java_parity.jsonl"
_COORDINATES = "AMENDMENT_COORDINATES_FROM_VERBATIM"
_DEPTH = "AMENDMENT_MINDEPTHMAXDEPTH_FROM_VERBATIM"
_ELEVATION = "AMENDMENT_MINELEVATIONMAXELEVATION_FROM_VERBATIM"
_NOT_AMENDED = ["NOT_AMENDED", None]


def _outcome(response):
    result = response.result
    value = result.value if hasattr(result, "value") else result
    return [response.status.value, value or None]


def _depth(verbatim, minimum=None, maximum=None):
    return _outcome(vr.amendment_mindepthmaxdepth_from_verbatim(minimum, maximum, verbatim))


def _elevation(verbatim, minimum=None, maximum=None):
    return _outcome(vr.amendment_minelevationmaxelevation_from_verbatim(minimum, maximum, verbatim))


def _run(row):
    op, a = row["op"], row["args"]
    if op == _COORDINATES:
        return _outcome(vc.amendment_coordinates_from_verbatim(*a))
    # The Java signatures take (verbatim, maximum, minimum).
    if op == _DEPTH:
        return _depth(a[0], a[2], a[1])
    return _elevation(a[0], a[2], a[1])


def _ungrouped(value):
    """Java's NumberFormat inserts thousands separators; the port does not."""
    if isinstance(value, dict):
        return {key: text.replace(",", "") for key, text in value.items()}
    return value


def test_recorded_java_results():
    rows = [json.loads(line) for line in _DATA.open(encoding="utf-8")]
    assert len(rows) > 30000
    assert {row["op"] for row in rows} == {_COORDINATES, _DEPTH, _ELEVATION, "PARSE", "SIMPLIFY"}
    kinds = set()
    for row in rows:
        op, args, java = row["op"], row["args"], row["java"]
        if op == "PARSE":
            if java[0] == "EXCEPTION":
                # A null result dereferenced after a range check, or a failed group().
                assert java[1] in ("NullPointerException", "IllegalStateException")
                with pytest.raises(vc.Unreadable):
                    vc.parse_verbatim_lat_long(args[0])
                kinds.add("parse-exception")
            else:
                parsed = vc.parse_verbatim_lat_long(args[0])
                assert [java[0], None if parsed is None else java_double_string(parsed)] == java, (
                    args
                )
            continue
        if op == "SIMPLIFY":
            assert ["RUN_HAS_RESULT", vc.simplify_verbatim_coordinate(args[0])] == java, args
            continue
        actual = _run(row)
        if java[0] == "EXCEPTION":
            assert java[1] in (
                "NumberFormatException",
                "NullPointerException",
                "IllegalStateException",
            )
            assert actual == _NOT_AMENDED, row
            kinds.add("exception")
        elif actual != java:
            assert actual[0] == java[0] == "FILLED_IN", row
            assert actual[1] == _ungrouped(java[1]), row
            assert actual[1] != java[1]
            kinds.add("grouping")
    assert kinds == {"parse-exception", "exception", "grouping"}


def test_registered_with_the_published_metadata():
    for label in (_COORDINATES, _DEPTH, _ELEVATION):
        assert label in registry


def test_coordinates_exact_strings():
    f = vc.amendment_coordinates_from_verbatim
    result = _outcome(
        f(
            None,
            None,
            None,
            "23 degrees 42.72 minutes south 140 degrees 30 minutes east",
            None,
            None,
            None,
            None,
        )
    )
    assert result == [
        "FILLED_IN",
        {"dwc:decimalLatitude": "-23.712", "dwc:decimalLongitude": "140.5"},
    ]
    result = _outcome(f(None, None, None, None, "10 20 30N", "10 20 30W", "EPSG:4326", None))
    assert result[0] == "FILLED_IN"
    assert result[1] == {
        "dwc:decimalLatitude": "10.341666666666667",
        "dwc:decimalLongitude": "-10.341666666666667",
        "dwc:geodeticDatum": "EPSG:4326",
    }
    assert (
        _outcome(f("1", None, None, "10, 20", None, None, None, None))[0]
        == "INTERNAL_PREREQUISITES_NOT_MET"
    )
    assert (
        _outcome(f(None, None, None, "54K 0390210 7377243", None, None, None, None)) == _NOT_AMENDED
    )
    assert _outcome(f(None, None, None, "10, 200", None, None, None, None)) == _NOT_AMENDED


def test_leading_minus_degrees_minutes_is_read_as_java_does():
    assert vc.parse_verbatim_lat_long("-10 20") == -27.0
    assert vc.parse_verbatim_lat_long("10 20") == pytest.approx(10 + 20 / 60)


def test_depth_exact_strings():
    assert _depth("1-10 m") == [
        "FILLED_IN",
        {"dwc:minimumDepthInMeters": "1", "dwc:maximumDepthInMeters": "10"},
    ]
    assert _depth("10 m") == [
        "FILLED_IN",
        {"dwc:minimumDepthInMeters": "10", "dwc:maximumDepthInMeters": "10"},
    ]
    assert _depth("1.1 cm")[1]["dwc:minimumDepthInMeters"] == "0.01100000023841858"
    assert _depth("5000-6000 ft")[1] == {
        "dwc:minimumDepthInMeters": "1524",
        "dwc:maximumDepthInMeters": "1828.8",
    }
    assert _depth("300 ft")[1]["dwc:maximumDepthInMeters"] == "91.44"
    assert _depth("10 m", minimum="1")[0] == "INTERNAL_PREREQUISITES_NOT_MET"
    assert _depth("x") == _NOT_AMENDED
    assert _depth("1--2m") == _NOT_AMENDED
    assert _depth("")[0] == "INTERNAL_PREREQUISITES_NOT_MET"


def test_elevation_exact_strings():
    assert _elevation("1000-1500yard")[1] == {
        "dwc:minimumElevationInMeters": "914.4",
        "dwc:maximumElevationInMeters": "1371.6",
    }
    assert _elevation("5000-6000 ft")[1]["dwc:minimumElevationInMeters"] == "1524"
    # The stray braces of the Java 2.2.1-SNAPSHOT yard and mile patterns are removed
    # (FilteredPush/geo_ref_qc#12), so the abbreviated units are read.
    single = {"dwc:minimumElevationInMeters": "13.716", "dwc:maximumElevationInMeters": "13.716"}
    for verbatim in ("15 yd", "15 yd.", "15 yds", "15 yds.", "15 yards"):
        assert _elevation(verbatim) == ["FILLED_IN", single], verbatim
    assert _elevation("100-200 yd")[1] == {
        "dwc:minimumElevationInMeters": "91.44",
        "dwc:maximumElevationInMeters": "182.88",
    }
    miles = {"dwc:minimumElevationInMeters": "24140.16", "dwc:maximumElevationInMeters": "24140.16"}
    for verbatim in ("15 mi", "15 mi.", "15 miles"):
        assert _elevation(verbatim) == ["FILLED_IN", miles], verbatim
    assert _elevation("15 yd}yds") == _NOT_AMENDED
    assert _elevation("15 mi}") == _NOT_AMENDED


def test_number_helpers():
    assert java_double_string(0.1 + 0.2) == "0.30000000000000004"
    assert java_double_string(1e7) == "1.0E7"
    assert java_double_string(1e-3) == "0.001"
    assert java_double_string(1e-4) == "1.0E-4"
    assert java_number_format(1524.0) == "1524"
    assert java_number_format(2.5e-9) == "0"
    assert parse_double(" 1.5d ") == 1.5
    assert parse_float("1.1") != 1.1
    with pytest.raises(ValueError):
        parse_double("1,5")
