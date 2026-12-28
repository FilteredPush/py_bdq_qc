"""The NotEmpty Tests of the SPACE domain (Step 13a).

Java reference: ``DwCGeoRefDQ`` over ``GEOUtil.isEmpty`` (U+0000 to U+0020 only is Empty).
"""

from typing import Annotated

from bdq_qc.ffdq import (
    ActedUpon,
    ComplianceValue,
    Consulted,
    DQResponse,
    ResultState,
    is_empty,
    validation,
)
from bdq_qc.metadata.notempty import validate_not_empty

_VERSION = "https://rs.tdwg.org/bdqtest/terms/version/{guid}-{date}"


@validation(
    label="VALIDATION_LOCATION_NOTEMPTY",
    guid="58486cb6-1114-4a8a-ba1e-bd89cfe887e9",
    version=_VERSION.format(guid="58486cb6-1114-4a8a-ba1e-bd89cfe887e9", date="2026-11-21"),
    specification="COMPLIANT if at least one term needed to determine the location of the "
    "entity exists and is bdqval:NotEmpty; otherwise NOT_COMPLIANT",
)
def validation_location_notempty(
    higher_geography_id: Annotated[str | None, ActedUpon("dwc:higherGeographyID")],
    higher_geography: Annotated[str | None, ActedUpon("dwc:higherGeography")],
    continent: Annotated[str | None, ActedUpon("dwc:continent")],
    country: Annotated[str | None, ActedUpon("dwc:country")],
    country_code: Annotated[str | None, ActedUpon("dwc:countryCode")],
    state_province: Annotated[str | None, ActedUpon("dwc:stateProvince")],
    county: Annotated[str | None, ActedUpon("dwc:county")],
    municipality: Annotated[str | None, ActedUpon("dwc:municipality")],
    water_body: Annotated[str | None, ActedUpon("dwc:waterBody")],
    island: Annotated[str | None, ActedUpon("dwc:island")],
    island_group: Annotated[str | None, ActedUpon("dwc:islandGroup")],
    locality: Annotated[str | None, ActedUpon("dwc:locality")],
    location_id: Annotated[str | None, ActedUpon("dwc:locationID")],
    verbatim_locality: Annotated[str | None, ActedUpon("dwc:verbatimLocality")],
    decimal_latitude: Annotated[str | None, ActedUpon("dwc:decimalLatitude")],
    decimal_longitude: Annotated[str | None, ActedUpon("dwc:decimalLongitude")],
    verbatim_coordinates: Annotated[str | None, ActedUpon("dwc:verbatimCoordinates")],
    verbatim_latitude: Annotated[str | None, ActedUpon("dwc:verbatimLatitude")],
    verbatim_longitude: Annotated[str | None, ActedUpon("dwc:verbatimLongitude")],
    footprint_wkt: Annotated[str | None, ActedUpon("dwc:footprintWKT")],
) -> DQResponse[ComplianceValue]:
    values = (
        higher_geography_id,
        higher_geography,
        continent,
        country,
        country_code,
        state_province,
        county,
        municipality,
        water_body,
        island,
        island_group,
        locality,
        location_id,
        verbatim_locality,
        decimal_latitude,
        decimal_longitude,
        verbatim_coordinates,
        verbatim_latitude,
        verbatim_longitude,
        footprint_wkt,
    )
    if all(is_empty(value) for value in values):
        return DQResponse(
            ResultState.RUN_HAS_RESULT,
            ComplianceValue.NOT_COMPLIANT,
            "All terms needed to determine the location are empty.",
        )
    return DQResponse(
        ResultState.RUN_HAS_RESULT,
        ComplianceValue.COMPLIANT,
        "At least one location term contains a value.",
    )


@validation(
    label="VALIDATION_COUNTRY_NOTEMPTY",
    guid="6ce2b2b4-6afe-4d13-82a0-390d31ade01c",
    version=_VERSION.format(guid="6ce2b2b4-6afe-4d13-82a0-390d31ade01c", date="2026-11-20"),
    specification="COMPLIANT if dwc:country is bdqval:NotEmpty or dwc:countryCode has a value of "
    '"XZ" and either dwc:country is bdqval:Empty or has a value of "High seas"; otherwise '
    "NOT_COMPLIANT",
)
def validation_country_notempty(
    country: Annotated[str | None, ActedUpon("dwc:country")],
    country_code: Annotated[str | None, Consulted("dwc:countryCode")],
) -> DQResponse[ComplianceValue]:
    if not is_empty(country):
        return DQResponse(
            ResultState.RUN_HAS_RESULT, ComplianceValue.COMPLIANT, "dwc:country contains a value."
        )
    # Java compares the code with equals("XZ"): not trimmed, case-sensitive.
    if country_code == "XZ":
        return DQResponse(
            ResultState.RUN_HAS_RESULT,
            ComplianceValue.COMPLIANT,
            "dwc:country is empty, but dwc:countryCode contains the high seas code XZ.",
        )
    return DQResponse(
        ResultState.RUN_HAS_RESULT,
        ComplianceValue.NOT_COMPLIANT,
        "No value provided for dwc:country"
        + (
            "."
            if is_empty(country_code)
            else f", and dwc:countryCode [{country_code}] is not the high seas code XZ."
        ),
    )


@validation(
    label="VALIDATION_COUNTRYCODE_NOTEMPTY",
    guid="853b79a2-b314-44a2-ae46-34a1e7ed85e4",
    version=_VERSION.format(guid="853b79a2-b314-44a2-ae46-34a1e7ed85e4", date="2026-11-20"),
    specification="COMPLIANT if dwc:countryCode is bdqval:NotEmpty; otherwise NOT_COMPLIANT",
)
def validation_countrycode_notempty(
    country_code: Annotated[str | None, ActedUpon("dwc:countryCode")],
) -> DQResponse[ComplianceValue]:
    return validate_not_empty(country_code, "dwc:countryCode")


@validation(
    label="VALIDATION_GEODETICDATUM_NOTEMPTY",
    guid="239ec40e-a729-4a8e-ba69-e0bf03ac1c44",
    version=_VERSION.format(guid="239ec40e-a729-4a8e-ba69-e0bf03ac1c44", date="2026-11-20"),
    specification="COMPLIANT if dwc:geodeticDatum is bdqval:NotEmpty; otherwise NOT_COMPLIANT",
)
def validation_geodeticdatum_notempty(
    geodetic_datum: Annotated[str | None, ActedUpon("dwc:geodeticDatum")],
) -> DQResponse[ComplianceValue]:
    return validate_not_empty(geodetic_datum, "dwc:geodeticDatum")


@validation(
    label="VALIDATION_DECIMALLATITUDE_NOTEMPTY",
    guid="7d2485d5-1ba7-4f25-90cb-f4480ff1a275",
    version=_VERSION.format(guid="7d2485d5-1ba7-4f25-90cb-f4480ff1a275", date="2026-11-20"),
    specification="COMPLIANT if dwc:decimalLatitude is bdqval:NotEmpty; otherwise NOT_COMPLIANT",
)
def validation_decimallatitude_notempty(
    decimal_latitude: Annotated[str | None, ActedUpon("dwc:decimalLatitude")],
) -> DQResponse[ComplianceValue]:
    return validate_not_empty(decimal_latitude, "dwc:decimalLatitude")


@validation(
    label="VALIDATION_DECIMALLONGITUDE_NOTEMPTY",
    guid="9beb9442-d942-4f42-8b6a-fcea01ee086a",
    version=_VERSION.format(guid="9beb9442-d942-4f42-8b6a-fcea01ee086a", date="2026-11-20"),
    specification="COMPLIANT if dwc:decimalLongitude is bdqval:NotEmpty; otherwise NOT_COMPLIANT",
)
def validation_decimallongitude_notempty(
    decimal_longitude: Annotated[str | None, ActedUpon("dwc:decimalLongitude")],
) -> DQResponse[ComplianceValue]:
    return validate_not_empty(decimal_longitude, "dwc:decimalLongitude")
