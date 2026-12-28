"""The verbatim depth and elevation Amendments of the SPACE domain (Step 14).

Java reference: ``DwCGeoRefDQ.amendmentMindepthMaxdepthFromVerbatim`` and
``amendmentMinelevationMaxelevationFromVerbatim``. The patterns, the clean-up of the matched text
and the number writing (``Double.toString`` for single values, a ``NumberFormat`` of at most eight
fraction digits for ranges, single-precision reading for metre ranges and centimetres) are ported
branch by branch, including their quirks; see the Step 14 discrepancies in
``IMPLEMENTATION_PLAN.md``. Where the Java code throws, the Test reports NOT_AMENDED.
"""

import re
from collections.abc import Callable
from typing import Annotated

from bdq_qc.ffdq import (
    ActedUpon,
    AmendmentValue,
    Consulted,
    DQResponse,
    ResultState,
    amendment,
    is_empty,
)
from bdq_qc.georef.javanum import (
    java_double_string,
    java_number_format,
    parse_double,
    parse_float,
)
from bdq_qc.georef.verbatim_coordinates import java_split

_VERSION = "https://rs.tdwg.org/bdqtest/terms/version/{guid}-{date}"
_STRIPPED = "".join(map(chr, range(0x21)))
_DOT = "[^\\n\\r\\u0085\\u2028\\u2029]"
_FATHOMS_TO_METERS = 1.8288
_FEET_TO_METERS = 0.3048
_YARDS_TO_METERS = 0.9144
_MILES_TO_METERS = 1609.344

_NUMBER = r"[0-9]+([.]{0,1}[0-9]*){0,1}"
_METERS = r"(m|m[.]|[mM](eter(s){0,1}))"
_FATHOMS = r"([fF]tm|[fF]ms|[fF]ms" + _DOT + r"|[fF]ath(om){0,1}s{0,1}){1}"
_FEET = r"([fF]eet|[Ff]oot|[fF]t[.]{0,1}){1}"
_YARDS = r"([yY]ards|[Yy]ard|[yY]d[.]{0,1}}[yY]ds[.]{0,1}){1}"
_MILES_SINGLE = r"([mM]iles|[Mm]ile|[Mm]i[.]{0,1}}){1}"
_MILES_RANGE = r"([mM]iles|[Mm]ile|[Mm]i[.]{0,1}){1}"

_DEPTH_MIN_WORD = re.compile(f"{_DOT}*[mM](in)(imum){{0,1}}[ ]*[dD]epth{_DOT}*")
_DEPTH_MAX_WORD = re.compile(f"{_DOT}*[mM](ax)(imum){{0,1}}[ ]*[dD]epth{_DOT}*")
_DEPTH_ANY_WORD = re.compile(f"{_DOT}*[mM](in|ax)(imum){{0,1}}[ ]*[dD]epth{_DOT}*")
_DEPTH_WORD = re.compile("[mM](in|ax)(imum){0,1}[ ]*[dD]epth")
_ELEVATION_ANY_WORD = re.compile(f"{_DOT}*[mM](in|ax)(imum){{0,1}}[ ]*[eE]levation{_DOT}*")
_ELEVATION_WORD = re.compile("[mM](in|ax)(imum){0,1}[ ]*[eE]levation")
_TWO_NUMBERS = re.compile(f"{_DOT}*[0-9]{_DOT}*[ ,;:-]{_DOT}*[0-9]")
_TRAILING_POINT = re.compile("[.]$")


def _empty(value: str | None) -> bool:
    return value is None or is_empty(value)


def _java_trim(text: str) -> str:
    return text.strip(_STRIPPED)


def _simplify(text: str, word: re.Pattern[str], any_word: re.Pattern[str]) -> str:
    simplified = text
    if any_word.fullmatch(text):
        simplified = _java_trim(word.sub("", text))
    simplified = simplified.replace("=", " ")
    return simplified.replace("  ", " ")


def _strip_point(text: str) -> str:
    return _TRAILING_POINT.sub("", text)


def _pair(minimum: str, maximum: str, minimum_term: str, maximum_term: str) -> AmendmentValue:
    return {minimum_term: minimum, maximum_term: maximum}


class _Parser:
    """The branches shared by depth and elevation, which differ in their patterns, the
    characters they clean away and the way they write numbers."""

    def __init__(self, minimum_term: str, maximum_term: str) -> None:
        self.minimum_term = minimum_term
        self.maximum_term = maximum_term

    def equal(self, value: str) -> AmendmentValue:
        return {self.minimum_term: value, self.maximum_term: value}

    def ordered_text(
        self, bits: list[str], minimum: float, maximum: float, convert: Callable[[str], str]
    ) -> AmendmentValue:
        if len(bits) == 1:
            return self.equal(convert(bits[0]))
        if minimum < maximum:
            return {self.minimum_term: convert(bits[0]), self.maximum_term: convert(bits[1])}
        return {self.minimum_term: convert(bits[1]), self.maximum_term: convert(bits[0])}

    def meters_single(self, simplified: str) -> AmendmentValue:
        cleaned = _strip_point(_java_trim(re.sub("[ Mmetrs]+", "", simplified)))
        return self.equal(cleaned)

    def float_range(self, cleaned: str) -> AmendmentValue:
        """A range read with single precision whose digits are written back unchanged."""
        bits = java_split(cleaned, "-")
        minimum = parse_float(bits[0])
        maximum = parse_float(bits[1]) if len(bits) > 1 else minimum
        return self.ordered_text(bits, minimum, maximum, str)

    def converted_single(self, simplified: str, remove: str, factor: float) -> AmendmentValue:
        cleaned = _strip_point(_java_trim(re.sub(remove, "", simplified)))
        cleaned = re.sub("[^0-9.]", "", cleaned)
        meters = java_double_string(parse_double(cleaned) * factor)
        return self.equal(meters)

    def converted_range(
        self, cleaned: str, factor: float, write: Callable[[float], str]
    ) -> AmendmentValue:
        bits = java_split(cleaned, "-")
        minimum = parse_double(bits[0])
        maximum = parse_double(bits[1]) if len(bits) > 1 else minimum
        return self.ordered_text(
            bits,
            minimum,
            maximum,
            lambda bit: write(parse_double(bit) * factor),
        )


def _range_text(simplified: str, units: str, with_comma: bool) -> str:
    cleaned = simplified.replace(" ", "").replace("to", "-")
    if with_comma:
        cleaned = cleaned.replace(",", "-")
    return _strip_point(re.sub(units, "", cleaned))


_DEPTH_PATTERNS = {
    "meters": re.compile(f"{_NUMBER} *{_METERS}"),
    "to_meters": re.compile(f"to {_NUMBER} *{_METERS}"),
    "meters_range": re.compile(f"{_NUMBER}{_METERS}{{0,1}}[ to,-]{{0,4}}{_NUMBER} *{_METERS}"),
    "centimeters": re.compile(f"{_NUMBER} *cm"),
    "fathoms": re.compile(f"{_NUMBER} *{_FATHOMS}"),
    "fathoms_range": re.compile(f"{_NUMBER}[ to,-]{{0,4}}{_NUMBER} *{_FATHOMS}"),
    "feet": re.compile(f"{_NUMBER} *{_FEET}"),
    "feet_range": re.compile(f"{_NUMBER}[ to,-]{{0,4}}{_NUMBER} *{_FEET}"),
}


def interpret_depth(verbatim_depth: str) -> tuple[AmendmentValue, str] | None:
    """The minimum and maximum depth in metres from a verbatim depth, with a note of how it was
    read, or None if it cannot be interpreted. ``ValueError`` or ``IndexError`` where Java
    throws."""
    parser = _Parser("dwc:minimumDepthInMeters", "dwc:maximumDepthInMeters")
    contains_min = bool(_DEPTH_MIN_WORD.fullmatch(verbatim_depth))
    contains_max = bool(_DEPTH_MAX_WORD.fullmatch(verbatim_depth))
    if contains_min != contains_max and not _TWO_NUMBERS.fullmatch(verbatim_depth):
        return None
    simplified = _simplify(verbatim_depth, _DEPTH_WORD, _DEPTH_ANY_WORD)
    patterns = _DEPTH_PATTERNS
    if patterns["meters"].fullmatch(simplified):
        return parser.meters_single(simplified), "a depth in meters"
    if patterns["to_meters"].fullmatch(simplified):
        cleaned = _strip_point(_java_trim(re.sub("[ Mmetrs]+", "", re.sub("^to ", "", simplified))))
        return {"dwc:minimumDepthInMeters": "0", "dwc:maximumDepthInMeters": cleaned}, (
            "a depth range in meters with a minimum of 0"
        )
    if patterns["meters_range"].fullmatch(simplified):
        cleaned = _range_text(simplified, "[mMetrs]", True)
        return parser.float_range(cleaned), "a depth range in meters"
    if patterns["centimeters"].fullmatch(simplified):
        cleaned = _strip_point(_java_trim(re.sub("[ cm]+", "", simplified)))
        meters = java_double_string(parse_float(cleaned) / 100.0)
        return parser.equal(meters), "a depth range in cm"
    if patterns["fathoms"].fullmatch(simplified):
        return (
            parser.converted_single(simplified, "[ fFathoms]+", _FATHOMS_TO_METERS),
            "a depth in fathoms",
        )
    if patterns["fathoms_range"].fullmatch(simplified):
        cleaned = _range_text(simplified, "[fFathoms]", True)
        return (
            parser.converted_range(cleaned, _FATHOMS_TO_METERS, java_number_format),
            "a depth range in meters",
        )
    if patterns["feet"].fullmatch(simplified):
        return (
            parser.converted_single(simplified, "[ fFote]+", _FEET_TO_METERS),
            "a depth in feet",
        )
    if patterns["feet_range"].fullmatch(simplified):
        cleaned = _range_text(simplified, "[fFote]", True)
        return (
            parser.converted_range(cleaned, _FEET_TO_METERS, java_number_format),
            "a depth range in feet",
        )
    return None


_ELEVATION_PATTERNS = {
    "meters": re.compile(f"{_NUMBER} *{_METERS}"),
    "meters_range": re.compile(f"{_NUMBER}[ to-]{{0,4}}{_NUMBER} *{_METERS}"),
    "feet": re.compile(f"{_NUMBER} *{_FEET}"),
    "feet_range": re.compile(f"{_NUMBER}[ to-]{{0,4}}{_NUMBER} *{_FEET}"),
    "yards": re.compile(f"{_NUMBER} *{_YARDS}"),
    "yards_range": re.compile(f"{_NUMBER}[ to-]{{0,4}}{_NUMBER} *{_YARDS}"),
    "miles": re.compile(f"{_NUMBER} *{_MILES_SINGLE}"),
    "miles_range": re.compile(f"{_NUMBER}[ to-]{{0,4}}{_NUMBER} *{_MILES_RANGE}"),
}


def interpret_elevation(verbatim_elevation: str) -> tuple[AmendmentValue, str] | None:
    """The minimum and maximum elevation in metres from a verbatim elevation, with a note of
    how it was read, or None. ``ValueError`` or ``IndexError`` where Java throws."""
    parser = _Parser("dwc:minimumElevationInMeters", "dwc:maximumElevationInMeters")
    simplified = _simplify(verbatim_elevation, _ELEVATION_WORD, _ELEVATION_ANY_WORD)
    patterns = _ELEVATION_PATTERNS
    if patterns["meters"].fullmatch(simplified):
        return parser.meters_single(simplified), "an elevation in meters"
    if patterns["meters_range"].fullmatch(simplified):
        cleaned = _range_text(simplified, "[mMetrs]", False)
        return parser.float_range(cleaned), "an elevation range in meters"
    if patterns["feet"].fullmatch(simplified):
        return (
            parser.converted_single(simplified, "[ fFote]+", _FEET_TO_METERS),
            "an elevation in feet",
        )
    if patterns["feet_range"].fullmatch(simplified):
        cleaned = _range_text(simplified, "[fFote]", False)
        return (
            parser.converted_range(cleaned, _FEET_TO_METERS, java_number_format),
            "an elevation range in feet",
        )
    if patterns["yards"].fullmatch(simplified):
        return (
            parser.converted_single(simplified, "[ Yyards]+", _YARDS_TO_METERS),
            "an elevation in yards",
        )
    if patterns["yards_range"].fullmatch(simplified):
        cleaned = _range_text(simplified, "[ Yyards]", False)
        return (
            parser.converted_range(cleaned, _YARDS_TO_METERS, java_number_format),
            "an elevation range in yards",
        )
    if patterns["miles"].fullmatch(simplified):
        return (
            parser.converted_single(simplified, "[ mMiles]+", _MILES_TO_METERS),
            "an elevation in miles",
        )
    if patterns["miles_range"].fullmatch(simplified):
        cleaned = _range_text(simplified, "[ mMiles]", False)
        return (
            parser.converted_range(cleaned, _MILES_TO_METERS, java_double_string),
            "an elevation range in miles",
        )
    return None


def _amend(
    verbatim: str | None,
    minimum: str | None,
    maximum: str | None,
    term: str,
    output: str,
    interpret: Callable[[str], tuple[AmendmentValue, str] | None],
) -> DQResponse[AmendmentValue]:
    if _empty(verbatim):
        return DQResponse(
            ResultState.INTERNAL_PREREQUISITES_NOT_MET, None, f"No value provided for {term}."
        )
    if not _empty(minimum) or not _empty(maximum):
        return DQResponse(
            ResultState.INTERNAL_PREREQUISITES_NOT_MET,
            None,
            f"At least one of the minimum and maximum {output} in meters contains a value.",
        )
    assert verbatim is not None
    try:
        found = interpret(verbatim)
    except (ValueError, IndexError):
        found = None
    if found is None:
        return DQResponse(
            ResultState.NOT_AMENDED, None, f"Unable to interpret provided {term} [{verbatim}]."
        )
    values, how = found
    return DQResponse(
        ResultState.FILLED_IN,
        values,
        f"Interpreted minimum and maximum {output} in meters from {term} [{verbatim}] "
        f"interpreted as {how}.",
    )


@amendment(
    label="AMENDMENT_MINDEPTHMAXDEPTH_FROM_VERBATIM",
    guid="c5658b83-4471-4f57-9d94-bf7d0a96900c",
    version=_VERSION.format(guid="c5658b83-4471-4f57-9d94-bf7d0a96900c", date="2026-11-20"),
    specification="INTERNAL_PREREQUISITES_NOT_MET if dwc:minimumDepthInMeters or "
    "dwc:maximumDepthInMeters are bdqval:NotEmpty or dwc:verbatimDepth is bdqval:Empty; "
    "FILLED_IN the value of dwc:minimumDepthInMeters and dwc:maximumDepthInMeters if they can be "
    "unambiguously interpreted from dwc:verbatimDepth; otherwise NOT_AMENDED.",
)
def amendment_mindepthmaxdepth_from_verbatim(
    minimum_depth_in_meters: Annotated[str | None, ActedUpon("dwc:minimumDepthInMeters")],
    maximum_depth_in_meters: Annotated[str | None, ActedUpon("dwc:maximumDepthInMeters")],
    verbatim_depth: Annotated[str | None, Consulted("dwc:verbatimDepth")],
) -> DQResponse[AmendmentValue]:
    return _amend(
        verbatim_depth,
        minimum_depth_in_meters,
        maximum_depth_in_meters,
        "dwc:verbatimDepth",
        "depths",
        interpret_depth,
    )


@amendment(
    label="AMENDMENT_MINELEVATIONMAXELEVATION_FROM_VERBATIM",
    guid="2d638c8b-4c62-44a0-a14d-fa147bf9823d",
    version=_VERSION.format(guid="2d638c8b-4c62-44a0-a14d-fa147bf9823d", date="2026-11-20"),
    specification="INTERNAL_PREREQUISITES_NOT_MET if dwc:minimumElevationInMeters or "
    "dwc:maximumElevationInMeters are bdqval:NotEmpty or dwc:verbatimElevation is "
    "bdqval:Empty; FILLED_IN the values of dwc:minimumElevationInMeters and "
    "dwc:maximumElevationInMeters if they can be unambiguously interpreted from "
    "dwc:verbatimElevation; otherwise NOT_AMENDED",
)
def amendment_minelevationmaxelevation_from_verbatim(
    minimum_elevation_in_meters: Annotated[str | None, ActedUpon("dwc:minimumElevationInMeters")],
    maximum_elevation_in_meters: Annotated[str | None, ActedUpon("dwc:maximumElevationInMeters")],
    verbatim_elevation: Annotated[str | None, Consulted("dwc:verbatimElevation")],
) -> DQResponse[AmendmentValue]:
    return _amend(
        verbatim_elevation,
        minimum_elevation_in_meters,
        maximum_elevation_in_meters,
        "dwc:verbatimElevation",
        "elevations",
        interpret_elevation,
    )
