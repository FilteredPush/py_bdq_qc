"""The coordinate Amendments of the SPACE domain (Step 16b).

Java reference: ``DwCGeoRefDQ.amendmentCountrycodeFromCoordinates`` and
``amendmentCoordinatesTransposed`` over ``GEOUtil.getCountryForPoint``, ``isHighSeas`` and
``isPointNearCountryPlusEEZ``, all of which query the merged countries-and-EEZ dataset of
``geodata`` (downloaded, not shipped). Where the Java code differs from the Tests' text, see the
discrepancies recorded in ``IMPLEMENTATION_PLAN.md`` (Step 16b).
"""

import re
from typing import Annotated

from bdq_qc.ffdq import (
    ActedUpon,
    AmendmentValue,
    Consulted,
    DQResponse,
    Parameter,
    ResultState,
    ServiceUnavailable,
    amendment,
    is_empty,
)
from bdq_qc.georef import countrylookup, geodata
from bdq_qc.georef.countrylookup import escape_like
from bdq_qc.georef.geodata import CqlError
from bdq_qc.georef.javanum import parse_double
from bdq_qc.georef.source_authority import Authority, parse_authority

_VERSION = "https://rs.tdwg.org/bdqtest/terms/version/{guid}-{date}"
_AUTHORITY = "10m-admin-1 boundaries UNION with Exclusive Economic Zones"
_AUTHORITY_TEXT = (
    'bdqval:sourceAuthority default = "10m-admin-1 boundaries UNION with Exclusive Economic '
    'Zones" {[https://www.naturalearthdata.com/downloads/10m-cultural-vectors/'
    "10m-admin-1-states-provinces/] "
    "spatial UNION [https://www.marineregions.org/downloads.php#marbound]}"
)
_BUFFER_KM = 3.0
_JAVA_BLANKS = "".join(map(chr, range(0x21)))
_SINGLE_CAPITAL = re.compile(r"[A-Z]")


def _comment(*parts: str) -> str:
    """Java's ``addComment`` joins the comments with a vertical bar."""
    return "|".join(parts)


def _no_amendment(state: ResultState, *parts: str) -> DQResponse[AmendmentValue]:
    return DQResponse(state, None, _comment(*parts))


def _unavailable(error: ServiceUnavailable) -> DQResponse[AmendmentValue]:
    return _no_amendment(
        ResultState.EXTERNAL_PREREQUISITES_NOT_MET, f"Spatial data not available: {error}"
    )


def _authority(text: str | None) -> Authority | None:
    return parse_authority(_AUTHORITY if text is None or is_empty(text) else text)


def country_for_point(
    layer: geodata.Layer, latitude: str | None, longitude: str | None
) -> str | None:
    """``GEOUtil.getCountryForPoint``: the one sovereign (alpha-3) of the point, else None.

    Java writes the two texts, unparsed, into an ECQL ``POINT``; a text ECQL cannot read finds
    nothing. A point on several features finds a country only if they all name the same
    sovereign and none is a joint area (``ISO_SOV2`` is set).
    """
    try:
        found = layer.containing(*geodata.ecql_point(longitude, latitude))
    except CqlError:
        return None
    records = [layer.records[index] for index in found]
    if not records:
        return None
    if any(not _is_blank(record.get("ISO_SOV2")) for record in records):
        return None
    first = records[0]["ISO_SOV1"]
    if len(records) > 1:
        return first if all(record["ISO_SOV1"] == first for record in records) else None
    if first == "-99":
        # A sovereign without an ISO code in the dataset: name it from the sovereignty text
        matched = countrylookup.lookup_code3(records[0].get("SOVEREIGNT"))
        return matched if matched is not None else first
    return str(first)


def _is_blank(value: str | None) -> bool:
    return value is None or value.strip(_JAVA_BLANKS) == ""


def is_high_seas(layer: geodata.Layer, latitude: str | None, longitude: str | None) -> bool:
    """``GEOUtil.isHighSeas``: valid coordinates that no country or EEZ contains."""
    if latitude is None or longitude is None or is_empty(latitude) or is_empty(longitude):
        return False
    try:
        lat = parse_double(latitude)
        lon = parse_double(longitude)
    except ValueError:
        return False
    if lat < -90 or lat > 90 or lon < -180 or lon > 180:
        return False
    try:
        return not layer.containing(*geodata.ecql_point(longitude, latitude))
    except CqlError:
        return False


def near_country_plus_eez(
    layer: geodata.Layer, country_code3: str, latitude: float, longitude: float, distance_km: float
) -> bool:
    """``GEOUtil.isPointNearCountryPlusEEZ``: ``ISO_SOV1 ILIKE`` the code and ``DWITHIN``."""
    try:
        among = layer.matching([("ISO_SOV1", escape_like(country_code3))])
        return layer.near(longitude, latitude, geodata.degrees(distance_km), among)
    except (CqlError, ValueError):
        return False


@amendment(
    label="AMENDMENT_COUNTRYCODE_FROM_COORDINATES",
    guid="8c5fe9c9-4ba9-49ef-b15a-9ccd0424e6ae",
    version=_VERSION.format(guid="8c5fe9c9-4ba9-49ef-b15a-9ccd0424e6ae", date="2026-11-21"),
    datasets=(geodata.COUNTRIES_AND_EEZ,),
    specification="EXTERNAL_PREREQUISITES_NOT_MET if the bdqval:sourceAuthority is not "
    "available; INTERNAL_PREREQUISITES_NOT_MET if either dwc:decimalLatitude "
    "or dwc:decimalLongitude is bdqval:Empty, or if dwc:countryCode is "
    "bdqval:NotEmpty; FILLED_IN dwc:countryCode if dwc:decimalLatitude and "
    "dwc:decimalLongitude fall within a boundary in the "
    "bdqval:sourceAuthority that is attributable to a single valid country "
    "code; otherwise NOT_AMENDED.",
)
def amendment_countrycode_from_coordinates(
    decimal_latitude: Annotated[str | None, Consulted("dwc:decimalLatitude")],
    decimal_longitude: Annotated[str | None, Consulted("dwc:decimalLongitude")],
    country_code: Annotated[str | None, ActedUpon("dwc:countryCode")],
    source_authority: Annotated[
        str | None, Parameter("bdqval:sourceAuthority")
    ] = "10m-admin-1 boundaries UNION with Exclusive Economic Zones",
) -> DQResponse[AmendmentValue]:
    internal = ResultState.INTERNAL_PREREQUISITES_NOT_MET
    if _authority(source_authority) is None:
        return _no_amendment(
            ResultState.EXTERNAL_PREREQUISITES_NOT_MET,
            "Error with specified Source Authority: Invalid Source Authority",
        )
    if not is_empty(country_code):
        return _no_amendment(internal, "Not altering existing countryCode value.")
    if decimal_latitude is None or is_empty(decimal_latitude):
        return _no_amendment(
            internal,
            "No value supplied for dwc:decimalLatitude, unable to propose a dwc:countryCode .",
        )
    if decimal_longitude is None or is_empty(decimal_longitude):
        return _no_amendment(
            internal,
            "No value supplied for dwc:decimalLongitude, unable to propose a dwc:countryCode .",
        )
    try:
        layer = geodata.layer(geodata.COUNTRIES_AND_EEZ)
    except ServiceUnavailable as error:
        return _unavailable(error)
    where = (
        f"the coordinate specified by dwc:decimalLatitude [{decimal_latitude}], "
        f"dwc:decimalLongitude [{decimal_longitude}]."
    )
    code3 = country_for_point(layer, decimal_latitude, decimal_longitude)
    if code3 is None:
        if is_high_seas(layer, decimal_latitude, decimal_longitude):
            return DQResponse(
                ResultState.FILLED_IN,
                {"dwc:countryCode": "XZ"},
                "Propose filling in empty countryCode with value XZ for high seas, which "
                f"contains {where}",
            )
        return _no_amendment(
            ResultState.NOT_AMENDED, f"No unique dwc:contryCode found containing {where}"
        )
    code2 = countrylookup.lookup_code2(code3)
    if code2 is None:
        return _no_amendment(
            ResultState.NOT_AMENDED,
            "Error finding dwc:contryCode in ISO 2 letter form from 3 letter form "
            f"[{code3}] found containing {where}",
        )
    return DQResponse(
        ResultState.FILLED_IN,
        {"dwc:countryCode": code2},
        f"Propose filling in empty countryCode with value [{code2}] which contains {where}",
    )


def _flip(text: str) -> str:
    """Java's sign reversal: every ``-`` removed, or ``-`` put in front of the trimmed text."""
    if "-" in text:
        return text.replace("-", "")
    return "-" + text.strip(_JAVA_BLANKS)


@amendment(
    label="AMENDMENT_COORDINATES_TRANSPOSED",
    guid="f2b4a50a-6b2f-4930-b9df-da87b6a21082",
    version=_VERSION.format(guid="f2b4a50a-6b2f-4930-b9df-da87b6a21082", date="2026-11-23"),
    datasets=(geodata.COUNTRIES_AND_EEZ,),
    specification="INTERNAL_PREREQUISITES_NOT_MET if any of dwc:decimalLatitude or "
    "dwc:decimalLongitude or dwc:countryCode are bdqval:Empty; AMENDED "
    "dwc:decimalLatitude and dwc:decimalLongitude if the coordinates were "
    "transposed or one or more of the signs of the coordinates were reversed "
    "to align the location with dwc:countryCode according to the "
    "bdqval:sourceAuthority; otherwise NOT_AMENDED",
)
def amendment_coordinates_transposed(
    decimal_latitude: Annotated[str | None, ActedUpon("dwc:decimalLatitude")],
    decimal_longitude: Annotated[str | None, ActedUpon("dwc:decimalLongitude")],
    country_code: Annotated[str | None, Consulted("dwc:countryCode")],
    source_authority: Annotated[
        str | None, Parameter("bdqval:sourceAuthority")
    ] = "10m-admin-1 boundaries UNION with Exclusive Economic Zones",
) -> DQResponse[AmendmentValue]:
    internal = ResultState.INTERNAL_PREREQUISITES_NOT_MET
    authority = _authority(source_authority)
    if authority is None:
        return _no_amendment(
            ResultState.EXTERNAL_PREREQUISITES_NOT_MET,
            "Error with specified Source Authority: Invalid Source Authority",
        )
    if decimal_latitude is None or is_empty(decimal_latitude):
        return _no_amendment(internal, "The value provided for dwc:decimalLatitude is empty")
    if decimal_longitude is None or is_empty(decimal_longitude):
        return _no_amendment(internal, "The value provided for dwc:decimalLongitude is empty")
    if country_code is None or is_empty(country_code):
        return _no_amendment(internal, "The value provided for dwc:countryCode is empty")
    if authority is not Authority.ADM1_UNION_EEZ:
        return _no_amendment(
            ResultState.EXTERNAL_PREREQUISITES_NOT_MET,
            "Unsupported or unrecognized source authority.",
        )
    # Java skips the lookup for a single capital letter (its "^[A-Z]$" was meant to be the
    # reverse) and then finds no country by that letter
    if _SINGLE_CAPITAL.fullmatch(country_code):
        code3: str | None = country_code
    else:
        code3 = countrylookup.lookup_code3(country_code)
    if code3 is None:
        return _no_amendment(
            ResultState.NOT_AMENDED,
            f"Unable to look up country from provided country code [{country_code}].",
        )
    try:
        lat = parse_double(decimal_latitude)
        lng = parse_double(decimal_longitude)
    except ValueError:
        return _no_amendment(
            ResultState.NOT_AMENDED,
            "Error parsing numeric latitude/longitude from provided dwc:decimalLatitude "
            f"[{decimal_latitude}] or dwc:decimalLongitude [{decimal_longitude}].",
        )
    try:
        layer = geodata.layer(geodata.COUNTRIES_AND_EEZ)
    except ServiceUnavailable as error:
        return _unavailable(error)

    def near(latitude: float, longitude: float) -> bool:
        return near_country_plus_eez(layer, code3, latitude, longitude, _BUFFER_KM)

    if near(lat, lng):
        return _no_amendment(
            ResultState.NOT_AMENDED,
            "Provided coordinate lies within the bounds of the country specified by the "
            "country code.",
        )
    outside = (
        "Provided decimalLatitude and decimalLongitude fall outside the bounds of the country "
        "specified by the countryCode"
    )
    moved = (
        "Coordinate with dwc:decimalLatitude and dwc:decimalLongitude transposed lies within "
        "the bounds of the country specified by the country code."
    )
    # Java's order: swapped, latitude sign, longitude sign, both signs
    if lng <= 90 and near(lng, lat):
        values = {
            "dwc:decimalLatitude": decimal_longitude,
            "dwc:decimalLongitude": decimal_latitude,
        }
    elif near(-lat, lng):
        values = {
            "dwc:decimalLatitude": _flip(decimal_latitude),
            "dwc:decimalLongitude": decimal_longitude,
        }
    elif near(lat, -lng):
        values = {
            "dwc:decimalLatitude": decimal_latitude,
            "dwc:decimalLongitude": _flip(decimal_longitude),
        }
    elif near(-lat, -lng):
        values = {
            "dwc:decimalLatitude": _flip(decimal_latitude),
            "dwc:decimalLongitude": _flip(decimal_longitude),
        }
    else:
        return _no_amendment(
            ResultState.NOT_AMENDED,
            outside,
            "Transformations of provided decimalLatitude and decimalLongitude do not place the "
            "coordinate inside the boundary for the countryCode.",
        )
    return DQResponse(ResultState.AMENDED, values, _comment(outside, moved))
