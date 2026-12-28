"""Numeric range, zero and ordering Tests of the SPACE domain (Step 13a).

Java reference: ``DwCGeoRefDQ`` (``validationDecimallatitudeInrange`` and the others of the
same name pattern). Numbers are read by :func:`bdq_qc.georef.number.read_number`. Where the
Java code differs from the Tests' text, see the discrepancies recorded in
``IMPLEMENTATION_PLAN.md`` (Step 13a).
"""

from typing import Annotated

from bdq_qc.ffdq import (
    ActedUpon,
    ComplianceValue,
    DQResponse,
    Parameter,
    ResultState,
    is_empty,
    validation,
)
from bdq_qc.georef.number import read_number, read_parameter

_VERSION = "https://rs.tdwg.org/bdqtest/terms/version/{guid}-{date}"
_IPNM = ResultState.INTERNAL_PREREQUISITES_NOT_MET
_RESULT = ResultState.RUN_HAS_RESULT
_COMPLIANT = ComplianceValue.COMPLIANT
_NOT_COMPLIANT = ComplianceValue.NOT_COMPLIANT

_MAX_UNCERTAINTY = 20037509


def _text(number: float) -> str:
    return str(int(number)) if number == int(number) else str(number)


def _empty(term: str) -> DQResponse[ComplianceValue]:
    return DQResponse(_IPNM, None, f"No value provided for {term}.")


def _outcome(compliant: bool, message: str) -> DQResponse[ComplianceValue]:
    return DQResponse(_RESULT, _COMPLIANT if compliant else _NOT_COMPLIANT, message)


def _bounds(
    minimum: str | None, maximum: str | None, defaults: tuple[float, float], names: tuple[str, str]
) -> tuple[float, float] | DQResponse[ComplianceValue]:
    try:
        return (
            read_parameter(minimum, defaults[0]),
            read_parameter(maximum, defaults[1]),
        )
    except ValueError:
        return DQResponse(_IPNM, None, f"{names[0]} and {names[1]} must be empty or numbers.")


def _in_fixed_range(
    value: str | None, term: str, low: float, high: float
) -> DQResponse[ComplianceValue]:
    if is_empty(value):
        return _empty(term)
    assert value is not None
    try:
        number = read_number(value, term)
    except ValueError as error:
        return DQResponse(_IPNM, None, str(error))
    inside = low <= number <= high
    return _outcome(
        inside,
        f"The value of {term} is a number {'between' if inside else 'outside'} "
        f"{_text(low)} and {_text(high)} inclusive.",
    )


def _in_parameter_range(
    value: str | None,
    term: str,
    bounds: tuple[float, float] | DQResponse[ComplianceValue],
    *,
    non_negative: bool,
) -> DQResponse[ComplianceValue]:
    if isinstance(bounds, DQResponse):
        return bounds
    if is_empty(value):
        return _empty(term)
    assert value is not None
    try:
        number = read_number(value, term)
    except ValueError as error:
        return DQResponse(_IPNM, None, str(error))
    if non_negative and number < 0:
        return DQResponse(_IPNM, None, f"The value of {term} is negative; it must not be.")
    low, high = bounds
    inside = low <= number <= high
    where = "within" if inside else "outside"
    return _outcome(
        inside, f"The value of {term} is {where} the range {_text(low)} to {_text(high)}."
    )


@validation(
    label="VALIDATION_DECIMALLATITUDE_INRANGE",
    guid="b6ecda2a-ce36-437a-b515-3ae94948fe83",
    version=_VERSION.format(guid="b6ecda2a-ce36-437a-b515-3ae94948fe83", date="2026-11-20"),
    specification="INTERNAL_PREREQUISITES_NOT_MET if dwc:decimalLatitude is bdqval:Empty or the "
    "value is not interpretable as a number; COMPLIANT if the value of dwc:decimalLatitude is "
    "between -90 and 90, inclusive; otherwise NOT_COMPLIANT",
)
def validation_decimallatitude_inrange(
    decimal_latitude: Annotated[str | None, ActedUpon("dwc:decimalLatitude")],
) -> DQResponse[ComplianceValue]:
    return _in_fixed_range(decimal_latitude, "dwc:decimalLatitude", -90, 90)


@validation(
    label="VALIDATION_DECIMALLONGITUDE_INRANGE",
    guid="0949110d-c06b-450e-9649-7c1374d940d1",
    version=_VERSION.format(guid="0949110d-c06b-450e-9649-7c1374d940d1", date="2026-11-20"),
    specification="INTERNAL_PREREQUISITES_NOT_MET if dwc:decimalLongitude is bdqval:Empty or "
    "the value is not a number; COMPLIANT if the value of dwc:decimalLongitude is between -180 "
    "and 180 degrees, inclusive; otherwise NOT_COMPLIANT",
)
def validation_decimallongitude_inrange(
    decimal_longitude: Annotated[str | None, ActedUpon("dwc:decimalLongitude")],
) -> DQResponse[ComplianceValue]:
    return _in_fixed_range(decimal_longitude, "dwc:decimalLongitude", -180, 180)


@validation(
    label="VALIDATION_COORDINATEUNCERTAINTY_INRANGE",
    guid="c6adf2ea-3051-4498-97f4-4b2f8a105f57",
    version=_VERSION.format(guid="c6adf2ea-3051-4498-97f4-4b2f8a105f57", date="2026-11-20"),
    specification="INTERNAL_PREREQUISITES_NOT_MET if dwc:coordinateUncertaintyInMeters is "
    "bdqval:Empty; COMPLIANT if the value of dwc:coordinateUncertaintyInMeters is interpreted "
    "as a number between 1 and 20037509 inclusive; otherwise NOT_COMPLIANT",
)
def validation_coordinateuncertainty_inrange(
    coordinate_uncertainty_in_meters: Annotated[
        str | None, ActedUpon("dwc:coordinateUncertaintyInMeters")
    ],
) -> DQResponse[ComplianceValue]:
    return _in_fixed_range(
        coordinate_uncertainty_in_meters,
        "dwc:coordinateUncertaintyInMeters",
        1,
        _MAX_UNCERTAINTY,
    )


@validation(
    label="VALIDATION_COORDINATES_NOTZERO",
    guid="1bf0e210-6792-4128-b8cc-ab6828aa4871",
    version=_VERSION.format(guid="1bf0e210-6792-4128-b8cc-ab6828aa4871", date="2026-11-20"),
    specification="INTERNAL_PREREQUISITES_NOT_MET if dwc:decimalLatitude is bdqval:Empty or is "
    "not interpretable as a number, or dwc:decimalLongitude is bdqval:Empty or is not "
    "interpretable as a number; COMPLIANT if either the value of dwc:decimalLatitude is not = 0 "
    "or the value of dwc:decimalLongitude is not = 0; otherwise NOT_COMPLIANT",
)
def validation_coordinates_notzero(
    decimal_latitude: Annotated[str | None, ActedUpon("dwc:decimalLatitude")],
    decimal_longitude: Annotated[str | None, ActedUpon("dwc:decimalLongitude")],
) -> DQResponse[ComplianceValue]:
    if is_empty(decimal_latitude):
        return _empty("dwc:decimalLatitude")
    if is_empty(decimal_longitude):
        return _empty("dwc:decimalLongitude")
    assert decimal_latitude is not None
    assert decimal_longitude is not None
    try:
        latitude = read_number(decimal_latitude, "dwc:decimalLatitude")
        longitude = read_number(decimal_longitude, "dwc:decimalLongitude")
    except ValueError as error:
        return DQResponse(_IPNM, None, str(error))
    if latitude == 0 and longitude == 0:
        return _outcome(False, "Both dwc:decimalLatitude and dwc:decimalLongitude are zero.")
    return _outcome(True, "dwc:decimalLatitude and dwc:decimalLongitude are not both zero.")


_DEPTH_RANGE = (0.0, 11000.0)
_ELEVATION_RANGE = (-430.0, 8850.0)
_DEPTH_PARAMETERS = ("bdqval:minimumValidDepthInMeters", "bdqval:maximumValidDepthInMeters")
_ELEVATION_PARAMETERS = (
    "bdqval:minimumValidElevationInMeters",
    "bdqval:maximumValidElevationInMeters",
)


@validation(
    label="VALIDATION_MINDEPTH_INRANGE",
    guid="04b2c8f3-c71b-4e95-8e43-f70374c5fb92",
    version=_VERSION.format(guid="04b2c8f3-c71b-4e95-8e43-f70374c5fb92", date="2026-11-21"),
    specification="INTERNAL_PREREQUISITES_NOT_MET if dwc:minimumDepthInMeters is bdqval:Empty, "
    "or the value is not interpretable as number greater than or equal to zero; COMPLIANT if "
    "the value of dwc:minimumDepthInMeters is within the range of "
    "bdqval:minimumValidDepthInMeters to bdqval:maximumValidDepthInMeters inclusive; otherwise "
    'NOT_COMPLIANT. bdqval:minimumValidDepthInMeters default = "0",'
    'bdqval:maximumValidDepthInMeters default = "11000"',
)
def validation_mindepth_inrange(
    minimum_depth_in_meters: Annotated[str | None, ActedUpon("dwc:minimumDepthInMeters")],
    minimum_valid_depth_in_meters: Annotated[
        str | None, Parameter("bdqval:minimumValidDepthInMeters")
    ] = None,
    maximum_valid_depth_in_meters: Annotated[
        str | None, Parameter("bdqval:maximumValidDepthInMeters")
    ] = None,
) -> DQResponse[ComplianceValue]:
    bounds = _bounds(
        minimum_valid_depth_in_meters,
        maximum_valid_depth_in_meters,
        _DEPTH_RANGE,
        _DEPTH_PARAMETERS,
    )
    return _in_parameter_range(
        minimum_depth_in_meters, "dwc:minimumDepthInMeters", bounds, non_negative=True
    )


@validation(
    label="VALIDATION_MAXDEPTH_INRANGE",
    guid="3f1db29a-bfa5-40db-9fd1-fde020d81939",
    version=_VERSION.format(guid="3f1db29a-bfa5-40db-9fd1-fde020d81939", date="2026-11-21"),
    specification="INTERNAL_PREREQUISITES_NOT_MET if dwc:maximumDepthInMeters is bdqval:Empty or "
    "is not interpretable as a number greater than or equal to zero; COMPLIANT if the value of "
    "dwc:maximumDepthInMeters is within the range of bdqval:minimumValidDepthInMeters to "
    "bdqval:maximumValidDepthInMeters inclusive; otherwise NOT_COMPLIANT. "
    'bdqval:minimumValidDepthInMeters default = "0",'
    'bdqval:maximumValidDepthInMeters default = "11000"',
)
def validation_maxdepth_inrange(
    maximum_depth_in_meters: Annotated[str | None, ActedUpon("dwc:maximumDepthInMeters")],
    minimum_valid_depth_in_meters: Annotated[
        str | None, Parameter("bdqval:minimumValidDepthInMeters")
    ] = None,
    maximum_valid_depth_in_meters: Annotated[
        str | None, Parameter("bdqval:maximumValidDepthInMeters")
    ] = None,
) -> DQResponse[ComplianceValue]:
    bounds = _bounds(
        minimum_valid_depth_in_meters,
        maximum_valid_depth_in_meters,
        _DEPTH_RANGE,
        _DEPTH_PARAMETERS,
    )
    return _in_parameter_range(
        maximum_depth_in_meters, "dwc:maximumDepthInMeters", bounds, non_negative=True
    )


@validation(
    label="VALIDATION_MINELEVATION_INRANGE",
    guid="0bb8297d-8f8a-42d2-80c1-558f29efe798",
    version=_VERSION.format(guid="0bb8297d-8f8a-42d2-80c1-558f29efe798", date="2026-11-20"),
    specification="INTERNAL_PREREQUISITES_NOT_MET if dwc:minimumElevationInMeters is "
    "bdqval:Empty or the value is not a number; COMPLIANT if the value of "
    "dwc:minimumElevationInMeters is within the range of "
    "bdqval:minimumValidElevationInMeters to bdqval:maximumValidElevationInMeters inclusive; "
    'otherwise NOT_COMPLIANT. bdqval:minimumValidElevationInMeters default = "-430",'
    'bdqval:maximumValidElevationInMeters default = "8850"',
)
def validation_minelevation_inrange(
    minimum_elevation_in_meters: Annotated[str | None, ActedUpon("dwc:minimumElevationInMeters")],
    minimum_valid_elevation_in_meters: Annotated[
        str | None, Parameter("bdqval:minimumValidElevationInMeters")
    ] = None,
    maximum_valid_elevation_in_meters: Annotated[
        str | None, Parameter("bdqval:maximumValidElevationInMeters")
    ] = None,
) -> DQResponse[ComplianceValue]:
    bounds = _bounds(
        minimum_valid_elevation_in_meters,
        maximum_valid_elevation_in_meters,
        _ELEVATION_RANGE,
        _ELEVATION_PARAMETERS,
    )
    return _in_parameter_range(
        minimum_elevation_in_meters, "dwc:minimumElevationInMeters", bounds, non_negative=False
    )


@validation(
    label="VALIDATION_MAXELEVATION_INRANGE",
    guid="c971fe3f-84c1-4636-9f44-b1ec31fd63c7",
    version=_VERSION.format(guid="c971fe3f-84c1-4636-9f44-b1ec31fd63c7", date="2026-11-21"),
    specification="INTERNAL_PREREQUISITES_NOT_MET if dwc:maximumElevationInMeters is "
    "bdqval:Empty or the value cannot be interpreted as a number; COMPLIANT if the value of "
    "dwc:maximumElevationInMeters is within the range of "
    "bdqval:minimumValidElevationInMeters to bdqval:maximumValidElevationInMeters inclusive; "
    'otherwise NOT_COMPLIANT. bdqval:minimumValidElevationInMeters default = "-430",'
    'bdqval:maximumValidElevationInMeters default = "8850"',
)
def validation_maxelevation_inrange(
    maximum_elevation_in_meters: Annotated[str | None, ActedUpon("dwc:maximumElevationInMeters")],
    minimum_valid_elevation_in_meters: Annotated[
        str | None, Parameter("bdqval:minimumValidElevationInMeters")
    ] = None,
    maximum_valid_elevation_in_meters: Annotated[
        str | None, Parameter("bdqval:maximumValidElevationInMeters")
    ] = None,
) -> DQResponse[ComplianceValue]:
    bounds = _bounds(
        minimum_valid_elevation_in_meters,
        maximum_valid_elevation_in_meters,
        _ELEVATION_RANGE,
        _ELEVATION_PARAMETERS,
    )
    return _in_parameter_range(
        maximum_elevation_in_meters, "dwc:maximumElevationInMeters", bounds, non_negative=False
    )


def _less_than(
    minimum: str | None,
    maximum: str | None,
    minimum_term: str,
    maximum_term: str,
    *,
    non_negative: bool,
) -> DQResponse[ComplianceValue]:
    if is_empty(maximum):
        return _empty(maximum_term)
    if is_empty(minimum):
        return _empty(minimum_term)
    assert minimum is not None
    assert maximum is not None
    try:
        smaller = read_number(minimum, minimum_term)
        larger = read_number(maximum, maximum_term)
    except ValueError as error:
        return DQResponse(_IPNM, None, str(error))
    if non_negative and larger < 0:
        return DQResponse(_IPNM, None, f"The value of {maximum_term} is less than zero.")
    if non_negative and smaller < 0:
        return DQResponse(_IPNM, None, f"The value of {minimum_term} is less than zero.")
    if smaller <= larger:
        return _outcome(
            True, f"The value of {minimum_term} is less than or equal to that of {maximum_term}."
        )
    return _outcome(False, f"The value of {minimum_term} is greater than that of {maximum_term}.")


@validation(
    label="VALIDATION_MINDEPTH_LESSTHAN_MAXDEPTH",
    guid="8f1e6e58-544b-4365-a569-fb781341644e",
    version=_VERSION.format(guid="8f1e6e58-544b-4365-a569-fb781341644e", date="2026-11-20"),
    specification="INTERNAL_PREREQUISITES_NOT_MET if dwc:minimumDepthInMeters or "
    "dwc:maximumDepthInMeters is bdqval:Empty, or if either are interpretable as not zero or a "
    "positive number; COMPLIANT if the value of dwc:minimumDepthInMeters is less than or equal "
    "to the value of dwc:maximumDepthInMeters; otherwise NOT_COMPLIANT",
)
def validation_mindepth_lessthan_maxdepth(
    minimum_depth_in_meters: Annotated[str | None, ActedUpon("dwc:minimumDepthInMeters")],
    maximum_depth_in_meters: Annotated[str | None, ActedUpon("dwc:maximumDepthInMeters")],
) -> DQResponse[ComplianceValue]:
    return _less_than(
        minimum_depth_in_meters,
        maximum_depth_in_meters,
        "dwc:minimumDepthInMeters",
        "dwc:maximumDepthInMeters",
        non_negative=True,
    )


@validation(
    label="VALIDATION_MINELEVATION_LESSTHAN_MAXELEVATION",
    guid="d708526b-6561-438e-aa1a-82cd80b06396",
    version=_VERSION.format(guid="d708526b-6561-438e-aa1a-82cd80b06396", date="2026-11-21"),
    specification="INTERNAL_PREREQUISITES_NOT_MET if dwc:maximumElevationInMeters or "
    "dwc:minimumElevationInMeters is bdqval:Empty, or if either is not a number; COMPLIANT if "
    "the value of dwc:minimumElevationInMeters is a number less than or equal to the value of "
    "the number dwc:maximumElevationInMeters, otherwise NOT_COMPLIANT",
)
def validation_minelevation_lessthan_maxelevation(
    minimum_elevation_in_meters: Annotated[str | None, ActedUpon("dwc:minimumElevationInMeters")],
    maximum_elevation_in_meters: Annotated[str | None, ActedUpon("dwc:maximumElevationInMeters")],
) -> DQResponse[ComplianceValue]:
    return _less_than(
        minimum_elevation_in_meters,
        maximum_elevation_in_meters,
        "dwc:minimumElevationInMeters",
        "dwc:maximumElevationInMeters",
        non_negative=False,
    )
