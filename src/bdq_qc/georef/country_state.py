"""The country, state/province and country code Tests of the SPACE domain (Step 15).

Java reference: ``DwCGeoRefDQ`` (``amendmentCountrycodeStandardized``, ``validationCountryFound``,
``validationCountryCountrycodeConsistent``, ``validationStateprovinceFound``,
``validationCountrystateprovinceUnambiguous``) over ``util/CountryLookup``, ``GEOUtil`` and
``util/GettyLookup``. The local lookups are in ``countrylookup``; the Getty Thesaurus of
Geographic Names is a provider (``gettytgn``). Where the Java code differs from the Tests' text,
see the discrepancies recorded in ``IMPLEMENTATION_PLAN.md`` (Step 15).
"""

from typing import Annotated

from bdq_qc.ffdq import (
    ActedUpon,
    AmendmentValue,
    DQResponse,
    ResultState,
    amendment,
    is_empty,
)
from bdq_qc.georef import countrylookup

_VERSION = "https://rs.tdwg.org/bdqtest/terms/version/{guid}-{date}"
_STRIPPED = "".join(map(chr, range(0x21)))


@amendment(
    label="AMENDMENT_COUNTRYCODE_STANDARDIZED",
    guid="fec5ffe6-3958-4312-82d9-ebcca0efb350",
    version=_VERSION.format(guid="fec5ffe6-3958-4312-82d9-ebcca0efb350", date="2026-11-23"),
    specification="EXTERNAL_PREREQUISITES_NOT_MET if the bdqval:sourceAuthority is not "
    "available; INTERNAL_PREREQUISITES_NOT_MET if the value of dwc:countryCode is "
    "bdqval:Empty; AMENDED the value of dwc:countryCode if it can be unambiguously "
    "interpreted to a value in the bdqval:sourceAuthority; otherwise NOT_AMENDED",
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
