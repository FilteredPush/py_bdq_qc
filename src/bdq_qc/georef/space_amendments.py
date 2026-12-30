"""The coordinate Amendments of the SPACE domain (Step 16b).

Java reference: ``DwCGeoRefDQ.amendmentCountrycodeFromCoordinates`` and
``amendmentCoordinatesTransposed`` over ``GEOUtil.getCountryForPoint``, ``isHighSeas`` and
``isPointNearCountryPlusEEZ``, all of which query the merged countries-and-EEZ dataset of
``geodata`` (downloaded, not shipped). Where the Java code differs from the Tests' text, see the
discrepancies recorded in ``IMPLEMENTATION_PLAN.md`` (Step 16b).
"""

import dataclasses
import math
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


HIGH_SEAS_DISTANCE_M = 370400.0


@dataclasses.dataclass(frozen=True)
class CountryForPoint:
    """The country a point is attributed to: ``code3``, or high seas, or why neither."""

    code3: str | None = None
    high_seas: bool = False
    comment: str | None = None


def country_for_point(layer: geodata.Layer, latitude: float, longitude: float) -> CountryForPoint:
    """``GEOUtil.getCountryForPoint``: the single sovereign (alpha-3) the point is attributable to.

    Each containing polygon has the code of ``ISO_SOV1``, or, where that is -99, the code looked
    up from ``SOVEREIGNT``; a polygon whose code cannot be found makes the point unattributable.
    Land wins: if any containing polygon is land (``SOVEREIGNT`` is set) only the land polygons
    count, sea polygons (shared or not) are ignored. Among sea polygons only, one with an
    ``ISO_SOV2`` makes the point unattributable. The codes must then all agree. A point in no
    polygon is in the high seas only if it is 200 nautical miles or more from the land of
    ``ne_10m_land`` and ``ne_10m_minor_islands``.
    """
    records = [layer.records[index] for index in layer.containing(longitude, latitude)]
    if not records:
        if _farther_from_land(latitude, longitude, HIGH_SEAS_DISTANCE_M):
            return CountryForPoint(high_seas=True)
        return CountryForPoint(
            comment="The coordinate lies in no boundary, but within 200 nautical miles of land."
        )
    land = [record for record in records if not _is_blank(record.get("SOVEREIGNT"))]
    chosen = land or records
    code: str | None = None
    for record in chosen:
        if not land and not _is_blank(record.get("ISO_SOV2")):
            return CountryForPoint(
                comment="The coordinate lies in a boundary shared by more than one country."
            )
        record_code = record.get("ISO_SOV1")
        if record_code == "-99":
            record_code = countrylookup.lookup_code3(record.get("SOVEREIGNT"))
        if record_code is None:
            return CountryForPoint(
                comment="No country code could be found for the sovereign "
                f"[{record.get('SOVEREIGNT')}] of the boundary containing the coordinate."
            )
        if code is None:
            code = str(record_code)
        elif code != record_code:
            return CountryForPoint(
                comment="The coordinate lies in the boundaries of more than one country."
            )
    return CountryForPoint(code3=code)


def _farther_from_land(latitude: float, longitude: float, distance_m: float) -> bool:
    """Is the point off land and at least ``distance_m`` (geodesic) from all of it?"""
    land: list[object] = []
    for name in (geodata.LAND, geodata.MINOR_ISLANDS):
        land.extend(geometry for geometry in geodata.layer(name).geometries if geometry is not None)
    return not geodata.within_geodesic(land, longitude, latitude, math.nextafter(distance_m, 0.0))


def _is_blank(value: str | None) -> bool:
    return value is None or value.strip(_JAVA_BLANKS) == ""


def near_country_plus_eez(
    layer: geodata.Layer, country_code3: str, latitude: float, longitude: float, distance_km: float
) -> bool:
    """``GEOUtil.isPointNearCountryPlusEEZ``: ``ISO_SOV1 ILIKE`` the code, geodesic distance."""
    try:
        among = layer.matching([("ISO_SOV1", escape_like(country_code3))])
        return layer.near_geodesic(longitude, latitude, distance_km * 1000.0, among)
    except (CqlError, ValueError):
        return False


@amendment(
    label="AMENDMENT_COUNTRYCODE_FROM_COORDINATES",
    guid="8c5fe9c9-4ba9-49ef-b15a-9ccd0424e6ae",
    version=_VERSION.format(guid="8c5fe9c9-4ba9-49ef-b15a-9ccd0424e6ae", date="2026-11-21"),
    datasets=(geodata.COUNTRIES_AND_EEZ, geodata.LAND, geodata.MINOR_ISLANDS),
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
    authority = _authority(source_authority)
    if authority is None:
        return _no_amendment(
            ResultState.EXTERNAL_PREREQUISITES_NOT_MET,
            "Error with specified Source Authority: Invalid Source Authority",
        )
    if authority != parse_authority(_AUTHORITY):
        return _no_amendment(
            ResultState.EXTERNAL_PREREQUISITES_NOT_MET,
            "Error with specified Source Authority: Unsupported sourceAuthority: "
            f"[{source_authority}]",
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
    where = (
        f"the coordinate specified by dwc:decimalLatitude [{decimal_latitude}], "
        f"dwc:decimalLongitude [{decimal_longitude}]."
    )
    try:
        lat = parse_double(decimal_latitude.strip(_JAVA_BLANKS))
        lon = parse_double(decimal_longitude.strip(_JAVA_BLANKS))
    except ValueError:
        lat = lon = math.nan
    if not (abs(lat) <= 90.0 and abs(lon) <= 180.0):
        return _no_amendment(
            ResultState.NOT_AMENDED,
            f"The values of dwc:decimalLatitude [{decimal_latitude}] and dwc:decimalLongitude "
            f"[{decimal_longitude}] are not a valid coordinate, unable to propose a "
            "dwc:countryCode.",
        )
    try:
        layer = geodata.layer(geodata.COUNTRIES_AND_EEZ)
        found = country_for_point(layer, lat, lon)
    except ServiceUnavailable as error:
        return _unavailable(error)
    if found.code3 is None:
        if found.high_seas:
            return DQResponse(
                ResultState.FILLED_IN,
                {"dwc:countryCode": "XZ"},
                "Propose filling in empty countryCode with value XZ for high seas, which "
                f"contains {where}",
            )
        return _no_amendment(
            ResultState.NOT_AMENDED,
            f"No unique dwc:countryCode found containing {where} {found.comment}",
        )
    code2 = countrylookup.lookup_code2(found.code3)
    if code2 is None:
        return _no_amendment(
            ResultState.NOT_AMENDED,
            "Error finding dwc:countryCode in ISO 2 letter form from 3 letter form "
            f"[{found.code3}] found containing {where}",
        )
    return DQResponse(
        ResultState.FILLED_IN,
        {"dwc:countryCode": code2},
        f"Propose filling in empty countryCode with value [{code2}] which contains {where}",
    )


def _flip(text: str) -> str:
    """Reverse the sign of a number given as text: remove ``-``, replace ``+``, else add ``-``."""
    if text.startswith("-"):
        return text[1:].strip(_JAVA_BLANKS)
    if text.startswith("+"):
        return "-" + text[1:].strip(_JAVA_BLANKS)
    return "-" + text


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
    if authority is not Authority.ADM1_UNION_EEZ:
        return _no_amendment(
            ResultState.EXTERNAL_PREREQUISITES_NOT_MET,
            "Error with specified Source Authority: Unsupported sourceAuthority: "
            f"[{source_authority}]",
        )
    if decimal_latitude is None or is_empty(decimal_latitude):
        return _no_amendment(internal, "The value provided for dwc:decimalLatitude is empty")
    if decimal_longitude is None or is_empty(decimal_longitude):
        return _no_amendment(internal, "The value provided for dwc:decimalLongitude is empty")
    if country_code is None or is_empty(country_code):
        return _no_amendment(internal, "The value provided for dwc:countryCode is empty")
    code3 = countrylookup.lookup_code3(country_code.strip(_JAVA_BLANKS))
    if code3 is None:
        return _no_amendment(
            ResultState.NOT_AMENDED, f"dwc:countryCode [{country_code}] is uninterpretable"
        )
    lat_text = decimal_latitude.strip(_JAVA_BLANKS)
    lng_text = decimal_longitude.strip(_JAVA_BLANKS)
    try:
        lat = parse_double(lat_text)
        lng = parse_double(lng_text)
    except ValueError:
        lat = lng = math.nan
    if not (math.isfinite(lat) and math.isfinite(lng)):
        return _no_amendment(
            ResultState.NOT_AMENDED,
            "Unable to read numeric values from dwc:decimalLatitude "
            f"[{decimal_latitude}] and dwc:decimalLongitude [{decimal_longitude}].",
        )
    try:
        layer = geodata.layer(geodata.COUNTRIES_AND_EEZ)
    except ServiceUnavailable as error:
        return _unavailable(error)

    def near(latitude: float, longitude: float) -> bool:
        # a latitude or longitude out of range is near nothing, so a latitude above 90 can
        # only be amended by transposing it
        return near_country_plus_eez(layer, code3, latitude, longitude, _BUFFER_KM)

    if near(lat, lng):
        return _no_amendment(
            ResultState.NOT_AMENDED,
            "Provided coordinate lies within the bounds of the country specified by the "
            "country code.",
        )
    # swapped, latitude sign, longitude sign, both signs
    if near(lng, lat):
        values = {"dwc:decimalLatitude": lng_text, "dwc:decimalLongitude": lat_text}
        how = "dwc:decimalLatitude and dwc:decimalLongitude transposed"
    elif near(-lat, lng):
        values = {"dwc:decimalLatitude": _flip(lat_text), "dwc:decimalLongitude": lng_text}
        how = "dwc:decimalLatitude sign reversed"
    elif near(lat, -lng):
        values = {"dwc:decimalLatitude": lat_text, "dwc:decimalLongitude": _flip(lng_text)}
        how = "dwc:decimalLongitude sign reversed"
    elif near(-lat, -lng):
        values = {
            "dwc:decimalLatitude": _flip(lat_text),
            "dwc:decimalLongitude": _flip(lng_text),
        }
        how = "dwc:decimalLatitude and dwc:decimalLongitude signs reversed"
    else:
        return _no_amendment(
            ResultState.NOT_AMENDED,
            "Transformations of provided decimalLatitude and decimalLongitude do not place the "
            "coordinate inside the boundary for the countryCode.",
        )
    return DQResponse(
        ResultState.AMENDED,
        values,
        f"{how} to fit dwc:countryCode={country_code.strip(_JAVA_BLANKS)}",
    )
