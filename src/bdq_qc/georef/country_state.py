"""The country, state/province and country code Tests of the SPACE domain (Step 15).

Java reference: ``DwCGeoRefDQ`` (``amendmentCountrycodeStandardized``, ``validationCountryFound``,
``validationCountryCountrycodeConsistent``, ``validationStateprovinceFound``,
``validationCountrystateprovinceUnambiguous``) over ``util/CountryLookup``, ``GEOUtil`` and
``util/GettyLookup``. The local lookups are in ``countrylookup``; the Getty Thesaurus of
Geographic Names is a provider (``gettytgn``). Where the Java code differs from the Tests' text,
see the discrepancies recorded in ``IMPLEMENTATION_PLAN.md`` (Step 15).
"""

import unicodedata
from collections.abc import Callable
from typing import Annotated, Any

from bdq_qc.ffdq import (
    ActedUpon,
    AmendmentValue,
    ComplianceValue,
    Context,
    DQResponse,
    Parameter,
    ResultState,
    ServiceUnavailable,
    amendment,
    is_empty,
    validation,
)
from bdq_qc.georef import countrylookup
from bdq_qc.georef.gazetteer import (
    Gazetteer,
    TgnGazetteer,
    nation_from_parentage,
    parentage_contains_country,
)
from bdq_qc.georef.source_authority import GETTY_TGN_NAME, Authority, parse_authority

_VERSION = "https://rs.tdwg.org/bdqtest/terms/version/{guid}-{date}"
_STRIPPED = "".join(map(chr, range(0x21)))


@amendment(
    label="AMENDMENT_COUNTRYCODE_STANDARDIZED",
    guid="fec5ffe6-3958-4312-82d9-ebcca0efb350",
    version=_VERSION.format(guid="fec5ffe6-3958-4312-82d9-ebcca0efb350", date="2026-11-23"),
    specification="EXTERNAL_PREREQUISITES_NOT_MET if the bdqval:sourceAuthority is not "
    "available; INTERNAL_PREREQUISITES_NOT_MET if the value of "
    "dwc:countryCode is bdqval:Empty; AMENDED the value of dwc:countryCode if "
    "it can be unambiguously interpreted to a value in the "
    "bdqval:sourceAuthority; otherwise NOT_AMENDED",
)
def amendment_countrycode_standardized(
    country_code: Annotated[str | None, ActedUpon("dwc:countryCode")],
) -> DQResponse[AmendmentValue]:
    if country_code is None or is_empty(country_code):
        return DQResponse(
            ResultState.INTERNAL_PREREQUISITES_NOT_MET, None, "dwc:countryCode is empty."
        )
    if countrylookup.is_known_code(country_code):
        return DQResponse(
            ResultState.NOT_AMENDED,
            None,
            f"The value of dwc:countryCode [{country_code}] is a known ISO 3166-1-alpha-2 code.",
        )
    upper = country_code.strip(_STRIPPED).upper()
    if countrylookup.is_known_code(upper):
        return DQResponse(
            ResultState.AMENDED,
            AmendmentValue({"dwc:countryCode": upper}),
            f"Changed dwc:countryCode [{country_code}] to the ISO 3166-1-alpha-2 code [{upper}].",
        )
    trimmed = country_code.strip(_STRIPPED)
    match = countrylookup.lookup_code2(trimmed) or countrylookup.lookup_code2(upper)
    if match is not None:
        return DQResponse(
            ResultState.AMENDED,
            AmendmentValue({"dwc:countryCode": match}),
            f"Interpreted dwc:countryCode [{country_code}] as the ISO 3166-1-alpha-2 code "
            f"[{match}].",
        )
    return DQResponse(
        ResultState.NOT_AMENDED,
        None,
        f"Unable to interpret dwc:countryCode [{country_code}] as an ISO 3166-1-alpha-2 code.",
    )


_EXTERNAL = ResultState.EXTERNAL_PREREQUISITES_NOT_MET
_INTERNAL = ResultState.INTERNAL_PREREQUISITES_NOT_MET
_RESULT = ResultState.RUN_HAS_RESULT
_TGN = (
    ' bdqval:sourceAuthority default = "The Getty Thesaurus of Geographic Names (TGN)" '
    "{[https://www.getty.edu/research/tools/vocabularies/tgn/index.html]}"
)


def _edge_nonprinting(text: str) -> bool:
    """Whether the first or last character is whitespace, a separator, a control or a format character."""
    return any(
        unicodedata.category(char) in ("Zs", "Zl", "Zp", "Cc", "Cf")
        for char in (text[0], text[-1])
    )


def _compliant(compliant: bool, comment: str) -> DQResponse[ComplianceValue]:
    value = ComplianceValue.COMPLIANT if compliant else ComplianceValue.NOT_COMPLIANT
    return DQResponse(_RESULT, value, comment)


def _external(comment: str) -> DQResponse[ComplianceValue]:
    return DQResponse(_EXTERNAL, None, comment)


def _authority(source_authority: str | None, *, default_if_blank: bool) -> Authority | None:
    """The parsed ``bdqval:sourceAuthority``; None if Java rejects it.

    Java defaults an empty value in every Test but VALIDATION_STATEPROVINCE_FOUND, which
    defaults only a missing one (so an empty value is an error there); all the Tests here
    default both (see the Step 15 discrepancies).
    """
    if source_authority is None or (default_if_blank and is_empty(source_authority)):
        source_authority = GETTY_TGN_NAME
    return parse_authority(source_authority)


def _getty(context: Context) -> Gazetteer:
    return TgnGazetteer(context)


def country_found(context: Context) -> Callable[..., Any]:
    @validation(
        label="VALIDATION_COUNTRY_FOUND",
        guid="69b2efdc-6269-45a4-aecb-4cb99c2ae134",
        version=_VERSION.format(guid="69b2efdc-6269-45a4-aecb-4cb99c2ae134", date="2026-11-20"),
        specification="EXTERNAL_PREREQUISITES_NOT_MET if the bdqval:sourceAuthority is not "
        "available; INTERNAL_PREREQUISITES_NOT_MET if dwc:country is "
        "bdqval:Empty; COMPLIANT if value of dwc:country is a place type "
        'equivalent to administrative entity of "nation" in the '
        "bdqval:sourceAuthority; otherwise NOT_COMPLIANT",
    )
    def validation_country_found(
        country: Annotated[str | None, ActedUpon("dwc:country")],
        source_authority: Annotated[
            str | None, Parameter("bdqval:sourceAuthority")
        ] = "The Getty Thesaurus of Geographic Names (TGN)",
    ) -> DQResponse[ComplianceValue]:
        authority = _authority(source_authority, default_if_blank=True)
        if authority is None:
            return _external(f"Unsupported bdqval:sourceAuthority [{source_authority}].")
        if country is None or is_empty(country):
            return DQResponse(_INTERNAL, None, "dwc:country is empty.")
        if authority is Authority.NE_ADMIN_0:
            known = countrylookup.natural_earth_country_known(country)
            return _compliant(
                known,
                f"dwc:country [{country}] is {'' if known else 'not '}"
                "a country name in the Natural Earth admin-0 countries.",
            )
        if authority is Authority.DATAHUB:
            known = countrylookup.country_exists_has_code(country)
            return _compliant(
                known,
                f"dwc:country [{country}] is {'' if known else 'not '}"
                "a country name in the datahub.io list of countries.",
            )
        if authority is not Authority.GETTY_TGN:
            return _external(f"Unsupported bdqval:sourceAuthority [{source_authority}].")
        try:
            known = _getty(context).nation_found(country)
        except ServiceUnavailable as error:
            return _external(f"Error looking up dwc:country in the Getty TGN: {error}")
        return _compliant(
            known,
            f"dwc:country [{country}] is {'' if known else 'not '}a nation in the Getty "
            "Thesaurus of Geographic Names (TGN).",
        )

    return validation_country_found


def stateprovince_found(context: Context) -> Callable[..., Any]:
    @validation(
        label="VALIDATION_STATEPROVINCE_FOUND",
        guid="4daa7986-d9b0-4dd5-ad17-2d7a771ea71a",
        version=_VERSION.format(guid="4daa7986-d9b0-4dd5-ad17-2d7a771ea71a", date="2026-11-20"),
        specification="EXTERNAL_PREREQUISITES_NOT_MET if the bdqval:sourceAuthority is not "
        "available; INTERNAL_PREREQUISITES_NOT_MET if dwc:stateProvince is "
        "bdqval:Empty; COMPLIANT if the value of dwc:stateProvince occurs as an "
        "administrative entity that is a child to at least one entity "
        "representing an ISO 3166 country-like entity in the "
        "bdqval:sourceAuthority; otherwise NOT_COMPLIANT",
    )
    def validation_stateprovince_found(
        state_province: Annotated[str | None, ActedUpon("dwc:stateProvince")],
        source_authority: Annotated[
            str | None, Parameter("bdqval:sourceAuthority")
        ] = "The Getty Thesaurus of Geographic Names (TGN)",
    ) -> DQResponse[ComplianceValue]:
        authority = _authority(source_authority, default_if_blank=True)
        if authority is None:
            return _external(f"Unsupported bdqval:sourceAuthority [{source_authority}].")
        if state_province is None or is_empty(state_province):
            return DQResponse(_INTERNAL, None, "dwc:stateProvince is empty.")
        if authority is not Authority.GETTY_TGN:
            return _external(f"Unsupported bdqval:sourceAuthority [{source_authority}].")
        try:
            known = _getty(context).subdivision_found(state_province)
        except ServiceUnavailable as error:
            return _external(f"Error looking up dwc:stateProvince in the Getty TGN: {error}")
        return _compliant(
            known,
            f"dwc:stateProvince [{state_province}] is {'' if known else 'not '}a "
            "first-level administrative division in the Getty Thesaurus of Geographic Names (TGN).",
        )

    return validation_stateprovince_found


def countrycountrycode_consistent(context: Context) -> Callable[..., Any]:
    @validation(
        label="VALIDATION_COUNTRYCOUNTRYCODE_CONSISTENT",
        guid="b23110e7-1be7-444a-a677-cdee0cf4330c",
        version=_VERSION.format(guid="b23110e7-1be7-444a-a677-cdee0cf4330c", date="2026-11-23"),
        specification="EXTERNAL_PREREQUISITES_NOT_MET if the bdqval:sourceAuthority is not "
        "available; INTERNAL_PREREQUISITES_NOT_MET if either of the terms "
        "dwc:country or dwc:countryCode are bdqval:Empty; COMPLIANT if the values "
        "of dwc:country and dwc:countryCode match national-level country name and "
        "matching country code respectively in the bdqval:sourceAuthority",
    )
    def validation_countrycountrycode_consistent(
        country: Annotated[str | None, ActedUpon("dwc:country")],
        country_code: Annotated[str | None, ActedUpon("dwc:countryCode")],
    ) -> DQResponse[ComplianceValue]:
        if country_code is None or is_empty(country_code):
            return DQResponse(_INTERNAL, None, "dwc:countryCode is empty.")
        if country is None or is_empty(country):
            return DQResponse(_INTERNAL, None, "dwc:country is empty.")
        if _edge_nonprinting(country):
            return _compliant(
                False,
                "dwc:country has leading or trailing whitespace or non-printing "
                "characters, which is not compliant.",
            )
        if _edge_nonprinting(country_code):
            return _compliant(
                False,
                "dwc:countryCode has leading or trailing whitespace or non-printing "
                "characters, which is not compliant.",
            )
        if country_code == "XZ":
            return _compliant(
                False, "dwc:country is not empty but dwc:countryCode is XZ (high seas)."
            )
        found = countrylookup.lookup_country_from_code(country_code)
        if found is None:
            return _compliant(
                False, f"dwc:countryCode [{country_code}] is not a known country code."
            )
        if found == country:
            return _compliant(
                True, f"[{country_code}] is the country code for dwc:country [{country}]."
            )
        try:
            names = _getty(context).nation_names(country)
        except ServiceUnavailable as error:
            return _external(f"Error looking up alternative names in the Getty TGN: {error}")
        matched = found in names
        return _compliant(
            matched,
            f"dwc:countryCode [{country_code}] is {'' if matched else 'not '}the code for "
            f"dwc:country [{country}].",
        )

    return validation_countrycountrycode_consistent


def countrystateprovince_unambiguous(context: Context) -> Callable[..., Any]:
    @validation(
        label="VALIDATION_COUNTRYSTATEPROVINCE_UNAMBIGUOUS",
        guid="d257eb98-27cb-48e5-8d3c-ab9fca4edd11",
        version=_VERSION.format(guid="d257eb98-27cb-48e5-8d3c-ab9fca4edd11", date="2026-11-20"),
        specification="EXTERNAL_PREREQUISITES_NOT_MET if the bdqval:sourceAuthority is not "
        "available; INTERNAL_PREREQUISITES_NOT_MET if the terms dwc:country and "
        "dwc:stateProvince are bdqval:Empty; COMPLIANT if the combination of "
        "values of dwc:country and dwc:stateProvince are unambiguously resolved "
        "to a single result with a child-parent relationship in the "
        "bdqval:sourceAuthority and the entity matching the value of dwc:country "
        "in the bdqval:sourceAuthority is an ISO 3166 country-like administrative "
        "entity in the bdqval:sourceAuthority; otherwise NOT_COMPLIANT",
    )
    def validation_countrystateprovince_unambiguous(
        country: Annotated[str | None, ActedUpon("dwc:country")],
        state_province: Annotated[str | None, ActedUpon("dwc:stateProvince")],
        source_authority: Annotated[
            str | None, Parameter("bdqval:sourceAuthority")
        ] = "The Getty Thesaurus of Geographic Names (TGN)",
    ) -> DQResponse[ComplianceValue]:
        authority = _authority(source_authority, default_if_blank=True)
        if authority is None:
            return _external(f"Unsupported bdqval:sourceAuthority [{source_authority}].")
        country_empty = country is None or is_empty(country)
        state_empty = state_province is None or is_empty(state_province)
        if country_empty and state_empty:
            return DQResponse(_INTERNAL, None, "dwc:country and dwc:stateProvince are empty.")
        if authority is not Authority.GETTY_TGN:
            return _external(f"Unsupported bdqval:sourceAuthority [{source_authority}].")
        try:
            return _unambiguous(_getty(context), country or "", state_province or "")
        except ServiceUnavailable as error:
            return _external(f"Error looking up dwc:country or dwc:stateProvince: {error}")

    return validation_countrystateprovince_unambiguous


def _unambiguous(tgn: Gazetteer, country: str, state: str) -> DQResponse[ComplianceValue]:
    preferred = tgn.preferred_nation_name(country)
    lookup_name = country
    if preferred is None:
        for name in tgn.nation_names(country):
            preferred = tgn.preferred_nation_name(name)
            if preferred is not None:
                lookup_name = preferred
                break
    if is_empty(country):
        unique = tgn.subdivision_unique(state)
        return _compliant(
            unique,
            f"dwc:country is empty and dwc:stateProvince [{state}] is "
            f"{'' if unique else 'not '}a single first-level division in the Getty TGN.",
        )
    if is_empty(state):
        found = tgn.nation_found(lookup_name)
        return _compliant(
            found,
            f"dwc:stateProvince is empty and dwc:country [{country}] is "
            f"{'' if found else 'not '}a nation in the Getty TGN.",
        )
    if not tgn.nation_found(lookup_name):
        return _compliant(False, f"dwc:country [{country}] is not a nation in the Getty TGN.")
    matches = tgn.subdivisions(state)
    if not matches:
        return _compliant(
            False,
            f"dwc:stateProvince [{state}] is not a first-level division in the Getty TGN.",
        )
    preferred = preferred if preferred is not None else lookup_name
    with_parentage = [m for m in matches if m.preferred_parent is not None]
    if not with_parentage:
        return _compliant(False, f"No parentage for dwc:stateProvince [{state}] in the Getty TGN.")
    count = sum(
        1 for m in with_parentage if parentage_contains_country(m.preferred_parent, preferred)
    )
    if (
        count == 0
        and len(matches) == 1
        and nation_from_parentage(with_parentage[0].preferred_parent) is None
    ):
        return _compliant(
            True,
            f"dwc:stateProvince [{state}] matches a single entity in the Getty TGN whose "
            f"parentage has no nation level entry to compare with dwc:country [{country}].",
        )
    return _compliant(
        count == 1,
        f"dwc:country [{country}] as [{preferred}] is in the parentage of {count} "
        f"first-level division(s) named [{state}] in the Getty TGN.",
    )
