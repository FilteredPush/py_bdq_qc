"""Georeferencing quality checks."""

from bdq_qc.ffdq import Registry
from bdq_qc.georef import (
    country,
    country_state,
    datum,
    presence,
    ranges,
    space_amendments,
    space_consistency,
    verbatim_coordinates,
    verbatim_range,
)
from bdq_qc.providers import GETTY_TGN, WORMS

registry = Registry()
for _function in (
    presence.validation_location_notempty,
    presence.validation_country_notempty,
    presence.validation_countrycode_notempty,
    presence.validation_geodeticdatum_notempty,
    presence.validation_decimallatitude_notempty,
    presence.validation_decimallongitude_notempty,
    ranges.validation_decimallatitude_inrange,
    ranges.validation_decimallongitude_inrange,
    ranges.validation_coordinates_notzero,
    space_consistency.validation_coordinatescountrycode_consistent,
    space_consistency.validation_coordinatesstateprovince_consistent,
    space_consistency.issue_coordinates_centerofcountry,
    ranges.validation_coordinateuncertainty_inrange,
    ranges.validation_mindepth_inrange,
    ranges.validation_maxdepth_inrange,
    ranges.validation_mindepth_lessthan_maxdepth,
    ranges.validation_minelevation_inrange,
    ranges.validation_maxelevation_inrange,
    ranges.validation_minelevation_lessthan_maxelevation,
    country.validation_countrycode_standard,
    country_state.amendment_countrycode_standardized,
    datum.validation_geodeticdatum_standard,
    datum.amendment_geodeticdatum_standardized,
    datum.amendment_geodeticdatum_assumeddefault,
    space_amendments.amendment_countrycode_from_coordinates,
    space_amendments.amendment_coordinates_transposed,
    verbatim_coordinates.amendment_coordinates_from_verbatim,
    verbatim_range.amendment_mindepthmaxdepth_from_verbatim,
    verbatim_range.amendment_minelevationmaxelevation_from_verbatim,
):
    registry.register(_function)
del _function
for _factory in (
    country_state.country_found,
    country_state.stateprovince_found,
    country_state.countrycountrycode_consistent,
    country_state.countrystateprovince_unambiguous,
):
    registry.register_factory(_factory, requires=(GETTY_TGN,))
del _factory
registry.register_factory(
    space_consistency.coordinates_terrestrialmarine_consistent, requires=(WORMS,)
)
