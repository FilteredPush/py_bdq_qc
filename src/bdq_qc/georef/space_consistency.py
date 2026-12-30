"""The spatial consistency Tests of the SPACE domain (Step 16a).

Java reference: ``DwCGeoRefDQ`` (``validationCoordinatesCountrycodeConsistent``,
``validationCoordinatesStateprovinceConsistent``, ``validationCoordinatesTerrestrialmarine``,
``issueCoordinatesCenterofcountry``) over ``util/GEOUtil`` and ``util/GISDataLoader``. The
datasets and their queries are in ``geodata``; they are downloaded, not shipped. Where the Java
code differs from the Tests' text, see the discrepancies recorded in ``IMPLEMENTATION_PLAN.md``
(Step 16a).
"""

import math
import re
from collections.abc import Callable
from typing import Annotated, Any

from bdq_qc.ffdq import (
    ActedUpon,
    ComplianceValue,
    Consulted,
    Context,
    DQResponse,
    IssueValue,
    Parameter,
    ResultState,
    ServiceUnavailable,
    is_empty,
    issue,
    validation,
)
from bdq_qc.georef import countrylookup, geodata
from bdq_qc.georef.countrylookup import escape_like
from bdq_qc.georef.geodata import CqlError
from bdq_qc.georef.javanum import parse_double
from bdq_qc.georef.source_authority import Authority, parse_authority
from bdq_qc.georef.worms_habitat import habitat_of
from bdq_qc.sciname.authority import Kind, UnsupportedAuthority, parse_source
from bdq_qc.sciname.resolution import split_name_authorship

_VERSION = "https://rs.tdwg.org/bdqtest/terms/version/{guid}-{date}"
_EXTERNAL = ResultState.EXTERNAL_PREREQUISITES_NOT_MET
_INTERNAL = ResultState.INTERNAL_PREREQUISITES_NOT_MET
_RESULT = ResultState.RUN_HAS_RESULT
_COUNTRY_AUTHORITY = "10m-admin-1 boundaries UNION with Exclusive Economic Zones"
_STATE_AUTHORITY = "10m-admin-1 boundaries"
_CENTROID_AUTHORITY = "GBIF Catalogue of Country Centroides"
_DEFAULT_BUFFER = "3000"
_CENTROID_BUFFER = "5000"
_STATE_FIELDS = ("name", "name_alt", "name_local", "gn_name", "gns_name")
_STATE_LABEL_FIELDS = ("woe_label", "woe_name")


def _external(comment: str) -> DQResponse[Any]:
    return DQResponse(_EXTERNAL, None, comment)


def _internal(comment: str) -> DQResponse[Any]:
    return DQResponse(_INTERNAL, None, comment)


def _compliant(compliant: bool, comment: str) -> DQResponse[ComplianceValue]:
    value = ComplianceValue.COMPLIANT if compliant else ComplianceValue.NOT_COMPLIANT
    return DQResponse(_RESULT, value, comment)


def _authority(text: str | None, default: str) -> Authority | None:
    return parse_authority(default if text is None or is_empty(text) else text)


def _buffer_km(text: str | None, default: str = _DEFAULT_BUFFER) -> float:
    """The buffer in kilometres: the parsed metres / 1000; the default where empty, and the
    default's value where unreadable."""
    try:
        return parse_double(default if text is None or is_empty(text) else text) / 1000.0
    except ValueError:
        return float(default) / 1000.0


def _checked_buffer_km(text: str | None, default: str = _DEFAULT_BUFFER) -> float:
    """As ``_buffer_km``, but a negative or non-finite buffer also falls back to the default."""
    buffer_km = _buffer_km(text, default)
    return buffer_km if 0.0 <= buffer_km < math.inf else _buffer_km(None, default)


def _unavailable(error: ServiceUnavailable) -> DQResponse[Any]:
    return _external(f"Spatial data not available: {error}")


@validation(
    label="VALIDATION_COORDINATESCOUNTRYCODE_CONSISTENT",
    guid="adb27d29-9f0d-4d52-b760-a77ba57a69c9",
    version=_VERSION.format(guid="adb27d29-9f0d-4d52-b760-a77ba57a69c9", date="2026-11-20"),
    datasets=(geodata.COUNTRIES_AND_EEZ,),
    specification="EXTERNAL_PREREQUISITES_NOT_MET if the bdqval:sourceAuthority is not "
    "available; INTERNAL_PREREQUISITES_NOT_MET if one or more of "
    "dwc:decimalLatitude, dwc:decimalLongitude, or dwc:countryCode are "
    "bdqval:Empty or invalid; COMPLIANT if the geographic coordinates fall on "
    "or within the boundary defined by the union of the boundary of the "
    "country from dwc:countryCode plus it's Exclusive Economic Zone as found "
    "in the bdqval:sourceAuthority, if any, plus an exterior buffer given by "
    "bdqval:spatialBufferInMeters; otherwise NOT_COMPLIANT",
)
def validation_coordinatescountrycode_consistent(
    decimal_latitude: Annotated[str | None, ActedUpon("dwc:decimalLatitude")],
    decimal_longitude: Annotated[str | None, ActedUpon("dwc:decimalLongitude")],
    country_code: Annotated[str | None, ActedUpon("dwc:countryCode")],
    spatial_buffer_in_meters: Annotated[
        str | None, Parameter("bdqval:spatialBufferInMeters")
    ] = "3000",
    source_authority: Annotated[
        str | None, Parameter("bdqval:sourceAuthority")
    ] = "10m-admin-1 boundaries UNION with Exclusive Economic Zones",
) -> DQResponse[ComplianceValue]:
    authority = _authority(source_authority, _COUNTRY_AUTHORITY)
    if authority is None:
        return _external("Invalid bdqval:sourceAuthority.")
    # an uninterpretable, negative or non-finite buffer falls back to the default
    buffer_km = _checked_buffer_km(spatial_buffer_in_meters)
    if is_empty(decimal_latitude):
        return _internal("dwc:decimalLatitude is empty.")
    if is_empty(decimal_longitude):
        return _internal("dwc:decimalLongitude is empty.")
    if country_code is None or is_empty(country_code):
        return _internal("dwc:countryCode is empty.")
    if authority is not Authority.ADM1_UNION_EEZ:
        return _external(f"Unsupported bdqval:sourceAuthority [{source_authority}].")
    # anything other than a two letter country code is invalid
    code3 = (
        countrylookup.lookup_code3(country_code) if re.fullmatch(r"[A-Z]{2}", country_code) else None
    )
    if code3 is None:
        return _internal(
            f"The value provided for dwc:countryCode [{country_code}] is not a valid two letter "
            "country code."
        )
    try:
        latitude = parse_double((decimal_latitude or "").strip())
        longitude = parse_double((decimal_longitude or "").strip())
    except ValueError:
        return _internal("Unable to read dwc:decimalLatitude or dwc:decimalLongitude as numbers.")
    if not (abs(latitude) <= 90.0 and abs(longitude) <= 180.0):
        return _internal("dwc:decimalLatitude or dwc:decimalLongitude is out of range.")
    try:
        layer = geodata.layer(geodata.COUNTRIES_AND_EEZ)
    except ServiceUnavailable as error:
        return _unavailable(error)
    try:
        among = layer.matching([("ISO_SOV1", escape_like(code3))])
        near = layer.near_geodesic(longitude, latitude, buffer_km * 1000.0, among)
    except CqlError:
        near = False
    except ValueError as error:
        return _external(f"The spatial query failed: {error}")
    if near:
        return _compliant(
            True, "The coordinates lie within the country plus its exclusive economic zone."
        )
    return _compliant(
        False,
        f"The coordinates [{decimal_latitude}, {decimal_longitude}] lie outside the country "
        f"[{country_code}] plus its exclusive economic zone.",
    )


@validation(
    label="VALIDATION_COORDINATESSTATEPROVINCE_CONSISTENT",
    guid="f18a470b-3fe1-4aae-9c65-a6d3db6b550c",
    version=_VERSION.format(guid="f18a470b-3fe1-4aae-9c65-a6d3db6b550c", date="2026-11-20"),
    datasets=(geodata.ADMIN_1,),
    specification="EXTERNAL_PREREQUISITES_NOT_MET if the bdqval:sourceAuthority is not "
    "available; INTERNAL_PREREQUISITES_NOT_MET if the values of "
    "dwc:decimalLatitude or dwc:decimalLongitude are bdqval:Empty or invalid, "
    "or dwc:stateProvince is bdqval:Empty or not found in the "
    "bdqval:sourceAuthority; COMPLIANT if the geographic coordinates fall on "
    "or within the boundary in the bdqval:sourceAuthority for the given "
    "dwc:stateProvince (after coordinate reference system transformations, if "
    "any, have been accounted for), or within the distance given by "
    "bdqval:spatialBufferInMeters outside that boundary; otherwise "
    "NOT_COMPLIANT.",
)
def validation_coordinatesstateprovince_consistent(
    decimal_latitude: Annotated[str | None, ActedUpon("dwc:decimalLatitude")],
    decimal_longitude: Annotated[str | None, ActedUpon("dwc:decimalLongitude")],
    state_province: Annotated[str | None, ActedUpon("dwc:stateProvince")],
    source_authority: Annotated[
        str | None, Parameter("bdqval:sourceAuthority")
    ] = "10m-admin-1 boundaries",
    spatial_buffer_in_meters: Annotated[
        str | None, Parameter("bdqval:spatialBufferInMeters")
    ] = "3000",
) -> DQResponse[ComplianceValue]:
    authority = _authority(source_authority, _STATE_AUTHORITY)
    if authority is None:
        return _external("Invalid bdqval:sourceAuthority.")
    if authority is not Authority.NE_ADMIN_1:
        return _external(f"Unsupported bdqval:sourceAuthority [{source_authority}].")
    # an uninterpretable, negative or non-finite buffer falls back to the default
    buffer_km = _checked_buffer_km(spatial_buffer_in_meters)
    if is_empty(decimal_latitude):
        return _internal("dwc:decimalLatitude is empty.")
    if is_empty(decimal_longitude):
        return _internal("dwc:decimalLongitude is empty.")
    if state_province is None or is_empty(state_province):
        return _internal("dwc:stateProvince is empty.")
    try:
        latitude = parse_double((decimal_latitude or "").strip())
        longitude = parse_double((decimal_longitude or "").strip())
    except ValueError:
        return _internal("Unable to read dwc:decimalLatitude or dwc:decimalLongitude as numbers.")
    if not (abs(latitude) <= 90.0 and abs(longitude) <= 180.0):
        return _internal("dwc:decimalLatitude or dwc:decimalLongitude is out of range.")
    try:
        layer = geodata.layer(geodata.ADMIN_1)
        among = _states_named(layer, state_province)
    except ServiceUnavailable as error:
        return _unavailable(error)
    except ValueError as error:
        return _external(f"The spatial query failed: {error}")
    if not among:
        return _internal(
            f"dwc:stateProvince [{state_province}] is not a primary division in the "
            "bdqval:sourceAuthority."
        )
    try:
        near = layer.near(longitude, latitude, geodata.degrees(buffer_km), among)
    except CqlError:
        near = False
    return _compliant(
        near,
        f"The coordinates [{decimal_latitude}, {decimal_longitude}] lie "
        f"{'within' if near else 'outside'} the bounds of dwc:stateProvince "
        f"[{state_province}] plus the spatial buffer.",
    )


@issue(
    label="ISSUE_COORDINATES_CENTEROFCOUNTRY",
    guid="256e51b3-1e08-4349-bb7e-5186631c3f8e",
    version=_VERSION.format(guid="256e51b3-1e08-4349-bb7e-5186631c3f8e", date="2026-11-20"),
    datasets=(geodata.CENTROIDS,),
    specification="EXTERNAL_PREREQUISITES_NOT_MET if the bdqval:sourceAuthority is not "
    "available; INTERNAL_PREREQUISITES_NOT_MET if any of dwc:countryCode, "
    "dwc:decimalLatitude, dwc:decimalLongitude are bdqval:Empty; "
    "POTENTIAL_ISSUE if (1) the geographic coordinates are within the "
    "distance given by bdqval:spatialBufferInMeters from the center of the "
    "supplied dwc:countryCode as represented in the bdqval:sourceAuthority "
    "(or one of the centers, if the bdqval:sourceAuthority provides more than "
    "one per country code) and (2) the dwc:coordinateUncertaintyInMeters is "
    "bdqval:Empty or less than half the square root of the area of the "
    "country; otherwise NOT_ISSUE.",
)
def issue_coordinates_centerofcountry(
    decimal_latitude: Annotated[str | None, ActedUpon("dwc:decimalLatitude")],
    decimal_longitude: Annotated[str | None, ActedUpon("dwc:decimalLongitude")],
    country_code: Annotated[str | None, ActedUpon("dwc:countryCode")],
    coordinate_uncertainty_in_meters: Annotated[
        str | None, Consulted("dwc:coordinateUncertaintyInMeters")
    ],
    spatial_buffer_in_meters: Annotated[
        str | None, Parameter("bdqval:spatialBufferInMeters")
    ] = "5000",
    source_authority: Annotated[
        str | None, Parameter("bdqval:sourceAuthority")
    ] = "GBIF Catalogue of Country Centroides",
) -> DQResponse[IssueValue]:
    authority = _authority(source_authority, _CENTROID_AUTHORITY)
    if authority is None:
        return _external("Invalid bdqval:sourceAuthority.")
    if authority is not Authority.GBIF_CENTROIDS:
        return _external(f"Unsupported bdqval:sourceAuthority [{source_authority}].")
    # an uninterpretable, negative or non-finite buffer falls back to the default
    buffer_km = _checked_buffer_km(spatial_buffer_in_meters, _CENTROID_BUFFER)
    if is_empty(decimal_latitude):
        return _internal("dwc:decimalLatitude is empty.")
    if is_empty(decimal_longitude):
        return _internal("dwc:decimalLongitude is empty.")
    if country_code is None or is_empty(country_code):
        return _internal("dwc:countryCode is empty.")
    if not re.fullmatch(r"[A-Z]{2}", country_code):
        return _internal(
            f"The value provided for dwc:countryCode [{country_code}] is not a two letter "
            "country code."
        )
    try:
        latitude = parse_double((decimal_latitude or "").strip())
        longitude = parse_double((decimal_longitude or "").strip())
    except ValueError:
        return _internal("Unable to read dwc:decimalLatitude or dwc:decimalLongitude as numbers.")
    if not (math.isfinite(latitude) and math.isfinite(longitude)):
        return _internal("Unable to read dwc:decimalLatitude or dwc:decimalLongitude as numbers.")
    try:
        layer = geodata.layer(geodata.CENTROIDS)
    except ServiceUnavailable as error:
        return _unavailable(error)
    try:
        return _center_of_country(
            layer,
            latitude,
            longitude,
            country_code,
            coordinate_uncertainty_in_meters,
            buffer_km,
        )
    except CqlError as error:
        return _external(f"Error querying the country centroids: {error}")
    except ValueError as error:
        return _external(f"The spatial query failed: {error}")


def _center_of_country(
    layer: geodata.Layer,
    latitude: float,
    longitude: float,
    country_code: str,
    uncertainty_text: str | None,
    buffer_km: float,
) -> DQResponse[IssueValue]:
    comment = ""
    if uncertainty_text is not None and not is_empty(uncertainty_text):
        try:
            uncertainty = parse_double(uncertainty_text)
        except ValueError:
            comment = f"Unable to read dwc:coordinateUncertaintyInMeters [{uncertainty_text}]. "
        else:
            area = _area_of_country(layer, country_code)
            if area is not None and (area**0.5 / 2.0) * 1000.0 <= uncertainty:
                return DQResponse(
                    _RESULT,
                    IssueValue.NOT_ISSUE,
                    "The coordinate uncertainty is large relative to the size of the country.",
                )
    pattern = escape_like(country_code)
    among = layer.matching([("iso2", pattern)])
    degrees = geodata.degrees(buffer_km)
    if layer.near(longitude, latitude, degrees, among, negative_fails=True):
        return DQResponse(
            _RESULT,
            IssueValue.POTENTIAL_ISSUE,
            comment + "The coordinates are within the buffer of the centroid of the country, "
            "and may reflect a georeference for the entire country.",
        )
    return DQResponse(
        _RESULT,
        IssueValue.NOT_ISSUE,
        comment + "The coordinates are not near the centroid of the country.",
    )


def _area_of_country(layer: geodata.Layer, country_code: str) -> float | None:
    """The ``area_sqkm`` of the first centroid of the country; None where Java's query fails."""
    try:
        found = layer.matching([("iso2", escape_like(country_code))])
    except (CqlError, ValueError):
        return None
    if not found:
        return None
    area = layer.records[found[0]].get("area_sqkm")
    return float(area) if isinstance(area, float) else None


def coordinates_terrestrialmarine_consistent(context: Context) -> Callable[..., Any]:
    @validation(
        label="VALIDATION_COORDINATESTERRESTRIALMARINE_CONSISTENT",
        guid="b9c184ce-a859-410c-9d12-71a338200380",
        version=_VERSION.format(guid="b9c184ce-a859-410c-9d12-71a338200380", date="2026-11-21"),
        datasets=(geodata.LAND, geodata.MINOR_ISLANDS),
        specification="EXTERNAL_PREREQUISITES_NOT_MET if either bdqval:taxonIsMarine or "
        "bdqval:geospatialLand are not available; INTERNAL_PREREQUISITES_NOT_MET "
        "if (1) dwc:scientificName is bdqval:Empty or (2) the values of "
        "dwc:decimalLatitude or dwc:decimalLongitude are bdqval:Empty or (3) if "
        "bdqval:assumptionOnUnknownBiome is noassumption and the marine/nonmarine "
        "status of the taxon is not interpretable from bdqval:taxonIsMarine; "
        "COMPLIANT if (1) the taxon marine/nonmarine status from "
        "bdqval:taxonIsMarine matches the marine/nonmarine status of "
        "dwc:decimalLatitude and dwc:decimalLongitude on the boundaries given by "
        "bdqval:geospatialLand plus an exterior buffer given by "
        "bdqval:spatialBufferInMeters or (2) if the marine/nonmarine status of "
        "the taxon is not interpretable from bdqval:taxonIsMarine and "
        "bdqval:assumptionOnUnknownBiome matches the marine/nonmarine status of "
        "dwc:decimalLatitude and dwc:decimalLongitude on the boundaries given by "
        "bdqval:geospatialLand plus an exterior buffer given by "
        "bdqval:spatialBufferInMeters; otherwise NOT_COMPLIANT",
    )
    def validation_coordinatesterrestrialmarine_consistent(
        decimal_latitude: Annotated[str | None, ActedUpon("dwc:decimalLatitude")],
        decimal_longitude: Annotated[str | None, ActedUpon("dwc:decimalLongitude")],
        scientific_name: Annotated[str | None, Consulted("dwc:scientificName")],
        taxon_is_marine: Annotated[
            str | None, Parameter("bdqval:taxonIsMarine")
        ] = "World Register of Marine Species (WoRMS)",
        geospatial_land: Annotated[
            str | None, Parameter("bdqval:geospatialLand")
        ] = "Union of NaturalEarth 10m-physical-vectors for Land and NaturalEarth Minor Islands",
        assumption_on_unknown_biome: Annotated[
            str | None, Parameter("bdqval:assumptionOnUnknownBiome")
        ] = "noassumption",
        spatial_buffer_in_meters: Annotated[
            str | None, Parameter("bdqval:spatialBufferInMeters")
        ] = "3000",
    ) -> DQResponse[ComplianceValue]:
        land = parse_authority(
            "Union of NaturalEarth 10m-physical-vectors for Land and NaturalEarth Minor Islands"
            if geospatial_land is None or is_empty(geospatial_land)
            else geospatial_land
        )
        if land is not Authority.NE_LAND_UNION_ISLANDS:
            return _external(f"Unsupported bdqval:geospatialLand [{geospatial_land}].")
        try:
            marine_source = parse_source(taxon_is_marine, "worms")
        except UnsupportedAuthority as error:
            return _external(f"Invalid bdqval:taxonIsMarine: {error}")
        if marine_source.kind is not Kind.WORMS:
            return _external(f"Unsupported bdqval:taxonIsMarine [{taxon_is_marine}].")
        if scientific_name is None or is_empty(scientific_name):
            return _internal("dwc:scientificName is empty.")
        if is_empty(decimal_latitude):
            return _internal("dwc:decimalLatitude is empty.")
        if is_empty(decimal_longitude):
            return _internal("dwc:decimalLongitude is empty.")
        latitude = _coordinate(decimal_latitude, 90.0)
        longitude = _coordinate(decimal_longitude, 180.0)
        if latitude is None or longitude is None:
            return _internal("Unable to read the coordinates as numbers in range.")
        name, authorship = split_name_authorship(scientific_name)
        try:
            habitat = habitat_of(context, name, authorship)
        except ServiceUnavailable as error:
            return _external(f"Error accessing WoRMS: {error}")
        marine, non_marine = habitat.marine, habitat.non_marine
        if marine is None and non_marine is None:
            assumption = (
                "noassumption"
                if assumption_on_unknown_biome is None or is_empty(assumption_on_unknown_biome)
                else assumption_on_unknown_biome
            ).lower()
            if assumption == "marine":
                marine, non_marine = True, False
            elif assumption == "nonmarine":
                marine, non_marine = False, True
        if marine is None and non_marine is None:
            return _internal(
                f"Unable to tell if dwc:scientificName [{scientific_name}] is a marine or "
                "non-marine taxon."
            )
        if marine and non_marine:
            return _compliant(
                True,
                "The taxon is known from marine and non-marine habitats; any location is consistent.",
            )
        marine = bool(marine)
        buffer_m = _checked_buffer_km(spatial_buffer_in_meters, _DEFAULT_BUFFER) * 1000.0
        try:
            near_land = any(
                _near_land(geodata.layer(name), longitude, latitude, buffer_m)
                for name in (geodata.LAND, geodata.MINOR_ISLANDS)
            )
        except ServiceUnavailable as error:
            return _unavailable(error)
        except CqlError as error:
            return _external(f"Error querying the land data: {error}")
        if marine:
            return _compliant(
                not near_land,
                "The taxon is marine and the coordinate is "
                f"{'not marine' if near_land else 'marine'}.",
            )
        return _compliant(
            near_land,
            "The taxon is non-marine and the coordinate is "
            f"{'non-marine' if near_land else 'marine'}.",
        )

    return validation_coordinatesterrestrialmarine_consistent


def _coordinate(text: str | None, limit: float) -> float | None:
    """``GEOUtil.parseLatitude/parseLongitude`` of the trimmed text: None if unreadable or out of range."""
    try:
        value = parse_double((text or "").strip())
    except ValueError:
        return None
    return None if abs(value) > limit else value


def _states_named(layer: geodata.Layer, name: str) -> list[int]:
    """The admin-1 records the value names (``GEOUtil.primaryDivisionNameFilter`` in Java).

    The trimmed value matches the whole of the name fields, the whole of ``name_alt`` or any one
    entry of that ``|``-separated list (not for a value that contains ``|``), and the whole or
    the leading name of the ``woe_`` labels (``Name, CC, Country``).
    """
    value = name.strip()
    literal = escape_like(value)
    tests = [(field, literal) for field in _STATE_FIELDS]
    if "|" not in value:
        tests += [("name_alt", f"{literal}|%"), ("name_alt", f"%|{literal}")]
        tests.append(("name_alt", f"%|{literal}|%"))
    for field in _STATE_LABEL_FIELDS:
        tests += [(field, literal), (field, f"{literal},%")]
    return layer.matching(tests)


def _near_land(layer: geodata.Layer, longitude: float, latitude: float, buffer_m: float) -> bool:
    return layer.near(
        longitude,
        latitude,
        geodata.degrees(buffer_m / 1000.0),
        layer.everything(),
        negative_fails=True,
    )
