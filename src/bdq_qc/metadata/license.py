"""``dcterms:license`` against Creative Commons 4.0 licences and CC0.

No service is needed: the Creative Commons licence IRIs are matched with the
regular expression of the Test's Specification. Layering: the pattern and the
mapping of informal names to IRIs are plain module data; the two Tests are
thin layers over them.
"""

import re
from typing import Annotated

from bdq_qc.ffdq import (
    ActedUpon,
    AmendmentValue,
    ComplianceValue,
    DQResponse,
    Parameter,
    ResultState,
    amendment,
    is_empty,
    validation,
)

from .authority import Authority, UnsupportedAuthority, require

_VERSION = "https://rs.tdwg.org/bdqtest/terms/version/{guid}-2026-12-16"

_LANGUAGES = (
    "id|eu|da|de|en|es|fr|fy|hr|it|lv|lt|mi|ni|no|pl|pt|ro|si|fi|sv|tr|cs|el|ru|uk|ar|jp|"
    "zh-hans|zh-hant|ko"
)
_CC0_LANGUAGES = _LANGUAGES.replace("mi|", "")  # the Specification's CC0 list has no "mi"
LICENSE_PATTERN = re.compile(
    r"(https?://creativecommons[.]org/licenses/(by|by-sa|by-nc|by-nc-sa|by-nd|by-nc-nd)/4[.]0/"
    rf"((deed|legalcode)([.]({_LANGUAGES}))?)?)"
    r"|"
    r"(https?://creativecommons[.]org/publicdomain/zero/1[.]0/"
    rf"((deed|legalcode)([.]({_CC0_LANGUAGES}))?)?)"
)

_BY = "https://creativecommons.org/licenses/by/4.0"
_BY_SA = "https://creativecommons.org/licenses/by-sa/4.0"
_BY_NC = "https://creativecommons.org/licenses/by-nc/4.0"
_BY_ND = "https://creativecommons.org/licenses/by-nd/4.0"
_BY_NC_SA = "https://creativecommons.org/licenses/by-nc-sa/4.0"
_BY_NC_ND = "https://creativecommons.org/licenses/by-nc-nd/4.0"

# Keys are the value uppercased with spaces and hyphens removed, in the orders
# and abbreviations the Java implementation accepts.
INFORMAL_NAMES = {
    "CC0": "https://creativecommons.org/publicdomain/zero/1.0",
    "CCBY": _BY,
    "CCBYSA": _BY_SA,
    "CCSABY": _BY_SA,
    "CCBYNC": _BY_NC,
    "CCNCBY": _BY_NC,
    "CCBYND": _BY_ND,
    "CCNDBY": _BY_ND,
    "CCBYNCSA": _BY_NC_SA,
    "CCNCSABY": _BY_NC_SA,
    "CCBYSANC": _BY_NC_SA,
    "CCSANCBY": _BY_NC_SA,
    "CCBYNCND": _BY_NC_ND,
    "CCBYNCD": _BY_NC_ND,
    "CCNDSABY": _BY_NC_ND,
    "CCBYSAND": _BY_NC_ND,
    "CCSANDBY": _BY_NC_ND,
}


@validation(
    label="VALIDATION_LICENSE_STANDARD",
    guid="3136236e-04b6-49ea-8b34-a65f25e3aba1",
    version=_VERSION.format(guid="3136236e-04b6-49ea-8b34-a65f25e3aba1"),
    specification="EXTERNAL_PREREQUISITES_NOT_MET if the bdqval:sourceAuthority is not "
    "available; INTERNAL_PREREQUISITES_NOT_MET if dcterms:license is bdqval:Empty; COMPLIANT "
    "if the value of the term dcterms:license is in the bdqval:sourceAuthority; otherwise "
    "NOT_COMPLIANT",
)
def validation_license_standard(
    license: Annotated[str | None, ActedUpon("dcterms:license")],
    source_authority: Annotated[
        str | None, Parameter("bdqval:sourceAuthority")
    ] = "Creative Commons 4.0 Licenses or CC0",
) -> DQResponse[ComplianceValue]:
    if is_empty(license):
        return DQResponse(
            ResultState.INTERNAL_PREREQUISITES_NOT_MET,
            None,
            "No value provided for dcterms:license.",
        )
    assert license is not None
    try:
        require(source_authority, Authority.CREATIVE_COMMONS, Authority.CREATIVE_COMMONS)
    except UnsupportedAuthority as error:
        return DQResponse(ResultState.EXTERNAL_PREREQUISITES_NOT_MET, None, str(error))
    if LICENSE_PATTERN.fullmatch(license):
        return DQResponse(
            ResultState.RUN_HAS_RESULT,
            ComplianceValue.COMPLIANT,
            "Provided value for dcterms:license conforms to expectations.",
        )
    return DQResponse(
        ResultState.RUN_HAS_RESULT,
        ComplianceValue.NOT_COMPLIANT,
        f"Provided value for dcterms:license [{license}] does not conform to expectations.",
    )


@amendment(
    label="AMENDMENT_LICENSE_STANDARDIZED",
    guid="dcbe5bd2-42a0-4aab-bb4d-8f148c6490f8",
    version=_VERSION.format(guid="dcbe5bd2-42a0-4aab-bb4d-8f148c6490f8"),
    specification="EXTERNAL_PREREQUISITES_NOT_MET if the bdqval:sourceAuthority is not "
    "available; AMENDED value of dcterms:license if it could be unambiguously interpreted as "
    "a value in the bdqval:sourceAuthority; otherwise NOT_AMENDED.",
)
def amendment_license_standardized(
    license: Annotated[str | None, ActedUpon("dcterms:license")],
    source_authority: Annotated[
        str | None, Parameter("bdqval:sourceAuthority")
    ] = "Creative Commons",
) -> DQResponse[AmendmentValue]:
    # The Specification has no INTERNAL_PREREQUISITES_NOT_MET: nothing to amend is not amended.
    if is_empty(license):
        return DQResponse(ResultState.NOT_AMENDED, None, "No value provided for dcterms:license.")
    assert license is not None
    try:
        require(source_authority, Authority.CREATIVE_COMMONS, Authority.CREATIVE_COMMONS)
    except UnsupportedAuthority as error:
        return DQResponse(ResultState.EXTERNAL_PREREQUISITES_NOT_MET, None, str(error))
    if LICENSE_PATTERN.fullmatch(license):
        return DQResponse(
            ResultState.NOT_AMENDED, None, "Provided value for dcterms:license conforms."
        )
    key = license.strip().upper().replace("-", "").replace(" ", "")
    base = INFORMAL_NAMES.get(key)
    if base is None:
        return DQResponse(
            ResultState.NOT_AMENDED,
            None,
            f"Provided value of dcterms:license [{license}] unable to be conformed to the "
            "source authority.",
        )
    # a terminal legalcode, as in the Darwin Core examples
    new = base + "/legalcode"
    return DQResponse(
        ResultState.AMENDED,
        {"dcterms:license": new},
        f"Provided value for dcterms:license [{license}] modified to match the controlled "
        "vocabulary.",
    )
