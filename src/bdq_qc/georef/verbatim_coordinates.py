"""The verbatim coordinate Amendment of the SPACE domain (Step 14).

Java reference: ``DwCGeoRefDQ.amendmentCoordinatesFromVerbatim`` over
``GEOUtil.simplifyVerbatimCoordinate`` and ``GEOUtil.parseVerbatimLatLongToDecimalDegree``.
The parsing is ported pattern for pattern, including its quirks (see the Step 14 discrepancies
in ``IMPLEMENTATION_PLAN.md``). Where the Java code throws, the Test reports NOT_AMENDED.
"""

import re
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
from bdq_qc.georef.javanum import java_double_string

_VERSION = "https://rs.tdwg.org/bdqtest/terms/version/{guid}-{date}"
_STRIPPED = "".join(map(chr, range(0x21)))
# A regular expression ``.`` in Java does not match any line terminator.
_DOT = "[^\\n\\r\\u0085\\u2028\\u2029]"


class Unreadable(Exception):
    """Where the Java code would throw while reading a value."""


def _empty(value: str | None) -> bool:
    return value is None or is_empty(value)


def java_split(text: str, separator: str) -> list[str]:
    """``String.split`` with a literal separator: trailing empty strings are dropped."""
    if separator not in text:
        return [text]
    parts = text.split(separator)
    while parts and parts[-1] == "":
        parts.pop()
    return parts


_DEGREES_DECIMAL_POSITIVE = re.compile(r"[0-9]{1,3}([.][0-9]+){0,1}[NnEe °d]*")
_DEGREES_DECIMAL_NEGATIVE = re.compile(r"[-]{0,1}[0-9]{1,3}([.][0-9]+){0,1}[SsWw °d]*")
_MINUTES_POSITIVE = re.compile(r"[0-9]{1,3}[ °d]+[0-9]{1,2}([.][0-9]+){0,1}['NnEe ]*")
_MINUTES_NEGATIVE = re.compile(r"[-]{0,1}[0-9]{1,3}[ °d]+[0-9]{1,2}([.][0-9]+){0,1}['SsWw ]*")
# Java tests the shape with one character class and then extracts the parts with a narrower
# one; a value such as 10 20' 30''N passes the first and throws at the second.
_SECONDS_POSITIVE_SHAPE = re.compile(
    r"([0-9]{1,3})[ °d]+([0-9]{1,2})[' ]+([0-9]{1,2}([.][0-9]+){0,1})[\"+ 'NnEe]*"
)
_SECONDS_POSITIVE_PARTS = re.compile(
    r"([0-9]{1,3})[ °d]+([0-9]{1,2})[' ]+([0-9]{1,2}([.][0-9]+){0,1})[\"NnEe ]*"
)
_SECONDS_NEGATIVE_SHAPE = re.compile(
    r"[-]{0,1}([0-9]{1,3})[ °d]+([0-9]{1,2})[' ]+([0-9]{1,2}([.][0-9]+){0,1})[\"+ 'SsWw]*"
)
_SECONDS_NEGATIVE_PARTS = re.compile(
    r"[-]{0,1}([0-9]{1,3})[ °d]+([0-9]{1,2})[' ]+([0-9]{1,2}([.][0-9]+){0,1})[\"SsWw ]*"
)
_DEGREE_SEPARATOR = re.compile("[ °d]")
_DEGREE_PREFIX = re.compile("^[0-9]{1,3}[ °d]+")
_REMOVE_POSITIVE = re.compile("[NnEe °d]")
_REMOVE_NEGATIVE = re.compile("[-SsWw °d]")
_REMOVE_POSITIVE_MINUTES = re.compile("[NnEe °d']")
_REMOVE_NEGATIVE_MINUTES = re.compile("[-SsWw °d']")


def _checked(
    value: float, limit: float, hemisphere: str, hemisphere_limit: float, text: str, up: bool
) -> float | None:
    """The limit checks of the Java branches; a null followed by a dereference is Unreadable."""
    over = value > limit if up else value < limit
    result: float | None = None if over else value
    if any(letter in text for letter in hemisphere):
        if result is None:
            raise Unreadable
        beyond = result > hemisphere_limit if up else result < hemisphere_limit
        if beyond:
            result = None
    return result


def parse_verbatim_lat_long(text: str | None) -> float | None:
    """``GEOUtil.parseVerbatimLatLongToDecimalDegree``: decimal degrees, or None if the text is
    not a recognized pattern. ``Unreadable`` where Java would throw."""
    if text is None or _empty(text):
        return None
    text = text.strip(_STRIPPED)
    if _DEGREES_DECIMAL_POSITIVE.fullmatch(text):
        value = float(_REMOVE_POSITIVE.sub("", text))
        return _checked(value, 360.0, "Nn", 90.0, text, True)
    if _DEGREES_DECIMAL_NEGATIVE.fullmatch(text):
        value = -float(_REMOVE_NEGATIVE.sub("", text))
        return _checked(value, -180.0, "Ss", -90.0, text, False)
    if _MINUTES_POSITIVE.fullmatch(text):
        degrees = float(_REMOVE_POSITIVE_MINUTES.sub("", _DEGREE_SEPARATOR.split(text)[0]))
        minutes = float(_REMOVE_POSITIVE_MINUTES.sub("", _DEGREE_PREFIX.sub("", text, count=1)))
        value = degrees + (minutes / 60.0)
        return _checked(value, 180.0, "Nn", 90.0, text, True)
    if _MINUTES_NEGATIVE.fullmatch(text):
        # A leading minus stops the prefix pattern matching, so the minutes part still holds the
        # degrees (-10 20 reads as 10 + 1020/60).
        degrees = float(_REMOVE_NEGATIVE_MINUTES.sub("", _DEGREE_SEPARATOR.split(text)[0]))
        minutes = float(_REMOVE_NEGATIVE_MINUTES.sub("", _DEGREE_PREFIX.sub("", text, count=1)))
        value = -(degrees + (minutes / 60.0))
        # Java tests for N here, which this class of input cannot contain.
        return _checked(value, -180.0, "Nn", -90.0, text, False)
    if _SECONDS_POSITIVE_SHAPE.fullmatch(text):
        found = _SECONDS_POSITIVE_PARTS.fullmatch(text)
        if found is None:
            raise Unreadable
        degrees, minutes, seconds = (float(found.group(index)) for index in (1, 2, 3))
        value = degrees + (minutes / 60.0) + ((seconds / 60.0) / 60.0)
        return _checked(value, 180.0, "Nn", 90.0, text, True)
    if _SECONDS_NEGATIVE_SHAPE.fullmatch(text):
        found = _SECONDS_NEGATIVE_PARTS.fullmatch(text)
        if found is None:
            raise Unreadable
        degrees, minutes, seconds = (float(found.group(index)) for index in (1, 2, 3))
        value = -(degrees + (minutes / 60.0) + ((seconds / 60.0) / 60.0))
        return _checked(value, -180.0, "Ss", -90.0, text, False)
    return None


def simplify_verbatim_coordinate(coordinate: str) -> str:
    """``GEOUtil.simplifyVerbatimCoordinate``: the words degrees, minutes, seconds, north, south,
    east and west become one character each, and a separator is added between the two halves of
    a coordinate pair that has none."""
    result = coordinate.replace("degrees", "\u00b0").replace("minutes", "'")
    result = result.replace("seconds", '"')
    for word, letter in (("north", "N"), ("south", "S"), ("east", "E"), ("west", "W")):
        result = re.sub(word, letter, result, flags=re.IGNORECASE | re.ASCII)
    if "," not in result:
        for letter in "NSEW":
            if re.fullmatch(f"{_DOT}+{letter} [0-9]{_DOT}*", result):
                result = result.replace(f"{letter} ", f"{letter}, ")
    return result


_MGRS = re.compile("[0-9]{2}[A-Z] [A-Z]{2} [0-9]{3,5} [0-9]{3,5}")
_UTM = re.compile("[0-9]{2}[A-Z] [0-9]{7} [0-9]{7}")
_NORTH_SOUTH = re.compile(f"{_DOT}*[NnSs]{_DOT}*")
_EAST_WEST = re.compile(f"{_DOT}*[EeWw]{_DOT}*")


def _filled(
    latitude: float, longitude: float, datum: str | None
) -> tuple[AmendmentValue, str, str]:
    new_latitude = java_double_string(latitude)
    new_longitude = java_double_string(longitude)
    values = {"dwc:decimalLatitude": new_latitude, "dwc:decimalLongitude": new_longitude}
    if not _empty(datum):
        assert datum is not None
        values["dwc:geodeticDatum"] = datum
    return values, new_latitude, new_longitude


def _in_range(latitude: float | None, longitude: float | None) -> bool:
    return (
        latitude is not None
        and -90.0 <= latitude <= 90.0
        and longitude is not None
        and -180.0 <= longitude <= 180.0
    )


def _from_coordinates(coordinates: str) -> tuple[float | None, float | None]:
    coordinates = coordinates.replace(";", ",")
    simplified = simplify_verbatim_coordinate(coordinates)
    if "," not in simplified:
        return None, None
    bits = java_split(simplified, ",")
    if len(bits) != 2:
        return None, None
    if _NORTH_SOUTH.fullmatch(bits[0]):
        return parse_verbatim_lat_long(bits[0]), parse_verbatim_lat_long(bits[1])
    if _EAST_WEST.fullmatch(bits[0]):
        longitude = parse_verbatim_lat_long(bits[0])
        return parse_verbatim_lat_long(bits[1]), longitude
    latitude = parse_verbatim_lat_long(bits[1])
    longitude = parse_verbatim_lat_long(bits[0])
    if latitude is None and longitude is not None and longitude <= 90.0:
        latitude = parse_verbatim_lat_long(bits[0])
        longitude = parse_verbatim_lat_long(bits[1])
    return latitude, longitude


@amendment(
    label="AMENDMENT_COORDINATES_FROM_VERBATIM",
    guid="3c2590c7-af8a-4eb4-af57-5f73ba9d1f8e",
    version=_VERSION.format(guid="3c2590c7-af8a-4eb4-af57-5f73ba9d1f8e", date="2026-11-20"),
    specification="INTERNAL_PREREQUISITES_NOT_MET if 1) either dwc:decimalLatitude or "
    "dwc:decimalLongitude are bdqval:NotEmpty, or 2) dwc:verbatimCoordinates and one of "
    "dwc:verbatimLatitude and dwc:verbatimLongitude are bdqval:Empty; FILLED_IN the values of "
    "dwc:decimalLatitude, dwc:decimalLongitude and dwc:geodeticDatum (provided that the "
    "dwc:verbatimCoordinates can be unambiguously interpreted as geographic coordinates) from "
    "1) dwc:verbatimLatitude, dwc:verbatimLongitude and dwc:verbatimSRS or 2) "
    "dwc:verbatimCoordinates and dwc:verbatimSRS; otherwise NOT_AMENDED.",
)
def amendment_coordinates_from_verbatim(
    decimal_latitude: Annotated[str | None, ActedUpon("dwc:decimalLatitude")],
    decimal_longitude: Annotated[str | None, ActedUpon("dwc:decimalLongitude")],
    geodetic_datum: Annotated[str | None, ActedUpon("dwc:geodeticDatum")],
    verbatim_coordinates: Annotated[str | None, Consulted("dwc:verbatimCoordinates")],
    verbatim_latitude: Annotated[str | None, Consulted("dwc:verbatimLatitude")],
    verbatim_longitude: Annotated[str | None, Consulted("dwc:verbatimLongitude")],
    verbatim_srs: Annotated[str | None, Consulted("dwc:verbatimSRS")],
    verbatim_coordinate_system: Annotated[str | None, Consulted("dwc:verbatimCoordinateSystem")],
) -> DQResponse[AmendmentValue]:
    if not _empty(decimal_latitude) or not _empty(decimal_longitude):
        return DQResponse(
            ResultState.INTERNAL_PREREQUISITES_NOT_MET,
            None,
            "At least one of dwc:decimalLatitude and dwc:decimalLongitude contains a value.",
        )
    if _empty(verbatim_coordinates) and (_empty(verbatim_latitude) or _empty(verbatim_longitude)):
        missing = [
            f"No value provided for {term}."
            for term, value in (
                ("dwc:verbatimCoordinates", verbatim_coordinates),
                ("dwc:verbatimLatitude", verbatim_latitude),
                ("dwc:verbatimLongitude", verbatim_longitude),
            )
            if _empty(value)
        ]
        return DQResponse(ResultState.INTERNAL_PREREQUISITES_NOT_MET, None, " ".join(missing))
    not_amended = DQResponse[AmendmentValue](
        ResultState.NOT_AMENDED,
        None,
        f"Unable to interpret provided verbatim coordinate values: verbatimCoordinates "
        f"[{verbatim_coordinates}], verbatimLatitude [{verbatim_latitude}], verbatimLongitude "
        f"[{verbatim_longitude}].",
    )
    try:
        if not _empty(verbatim_coordinates):
            assert verbatim_coordinates is not None
            if _MGRS.fullmatch(verbatim_coordinates):
                return DQResponse(
                    ResultState.NOT_AMENDED,
                    None,
                    f"Provided value for verbatimCoordinates [{verbatim_coordinates}] appears "
                    "to be a MGRS or USNG coordinate, not converting.",
                )
            if _UTM.fullmatch(verbatim_coordinates):
                return DQResponse(
                    ResultState.NOT_AMENDED,
                    None,
                    f"Provided value for verbatimCoordinates [{verbatim_coordinates}] appears "
                    "to be a UTM or UPS coordinate, not converting.",
                )
            latitude, longitude = _from_coordinates(verbatim_coordinates)
            source = f"verbatimCoordinates [{verbatim_coordinates.replace(';', ',')}]"
        else:
            assert verbatim_latitude is not None and verbatim_longitude is not None
            latitude = parse_verbatim_lat_long(simplify_verbatim_coordinate(verbatim_latitude))
            longitude = parse_verbatim_lat_long(simplify_verbatim_coordinate(verbatim_longitude))
            source = (
                f"verbatimLatitude [{verbatim_latitude}] and verbatimLongitude "
                f"[{verbatim_longitude}]"
            )
    except Unreadable:
        return not_amended
    if latitude is None or longitude is None or not _in_range(latitude, longitude):
        return not_amended
    values, new_latitude, new_longitude = _filled(latitude, longitude, verbatim_srs)
    return DQResponse(
        ResultState.FILLED_IN,
        values,
        f"Interpreted decimalLatitude [{new_latitude}] and decimalLongitude [{new_longitude}] "
        f"from provided {source}.",
    )
