"""The NotEmpty Tests of the OTHER domain (Step 2).

Layering: each BDQ Test is a thin annotated function over one of two shared
helpers (:func:`validate_not_empty`, :func:`issue_if_not_empty`), which use the
single Empty predicate :func:`bdq_qc.ffdq.is_empty`. The Java implementation
(``DwCMetadataDQ`` over ``MetadataUtils.isEmpty``) has the same shape. The
string literals "none" and "null" are data, not Empty.
"""

from typing import Annotated

from bdq_qc.ffdq import (
    ActedUpon,
    ComplianceValue,
    DQResponse,
    IssueValue,
    ResultState,
    is_empty,
    issue,
    validation,
)

NOTE_DATAGENERALIZATIONS = (
    "The information present in dwc:dataGeneralizations may (through obfuscation of "
    "spatial information or other changes to the data) make the data unfit for desired "
    "purpose. Determining whether the data are fit for your use will require examination "
    "of the asserted data generalizations and consideration against your data quality needs."
)

_VERSION = "https://rs.tdwg.org/bdqtest/terms/version/{guid}-2026-12-16"


def validate_not_empty(value: str | None, term: str) -> DQResponse[ComplianceValue]:
    """COMPLIANT if the value of ``term`` is NotEmpty; otherwise NOT_COMPLIANT."""
    if is_empty(value):
        return DQResponse(
            ResultState.RUN_HAS_RESULT,
            ComplianceValue.NOT_COMPLIANT,
            f"No value provided for {term}.",
        )
    return DQResponse(
        ResultState.RUN_HAS_RESULT, ComplianceValue.COMPLIANT, f"Some value provided for {term}."
    )


def issue_if_not_empty(value: str | None, term: str, note: str = "") -> DQResponse[IssueValue]:
    """POTENTIAL_ISSUE if the value of ``term`` is NotEmpty; otherwise NOT_ISSUE."""
    if is_empty(value):
        return DQResponse(
            ResultState.RUN_HAS_RESULT, IssueValue.NOT_ISSUE, f"No value provided for {term}."
        )
    return DQResponse(
        ResultState.RUN_HAS_RESULT,
        IssueValue.POTENTIAL_ISSUE,
        f"Some value provided for {term}." + (f" {note}" if note else ""),
    )


@validation(
    label="VALIDATION_OCCURRENCEID_NOTEMPTY",
    guid="c486546c-e6e5-48a7-b286-eba7f5ca56c4",
    version=_VERSION.format(guid="c486546c-e6e5-48a7-b286-eba7f5ca56c4"),
    specification="COMPLIANT if dwc:occurrenceID is bdqval:NotEmpty; otherwise NOT_COMPLIANT",
)
def validation_occurrenceid_notempty(
    occurrence_id: Annotated[str | None, ActedUpon("dwc:occurrenceID")],
) -> DQResponse[ComplianceValue]:
    return validate_not_empty(occurrence_id, "dwc:occurrenceID")


@validation(
    label="VALIDATION_BASISOFRECORD_NOTEMPTY",
    guid="ac2b7648-d5f9-48ca-9b07-8ad5879a2536",
    version=_VERSION.format(guid="ac2b7648-d5f9-48ca-9b07-8ad5879a2536"),
    specification="COMPLIANT if dwc:basisOfRecord is bdqval:NotEmpty; otherwise NOT_COMPLIANT",
)
def validation_basisofrecord_notempty(
    basis_of_record: Annotated[str | None, ActedUpon("dwc:basisOfRecord")],
) -> DQResponse[ComplianceValue]:
    return validate_not_empty(basis_of_record, "dwc:basisOfRecord")


@validation(
    label="VALIDATION_LICENSE_NOTEMPTY",
    guid="15f78619-811a-4c6f-997a-a4c7888ad849",
    version=_VERSION.format(guid="15f78619-811a-4c6f-997a-a4c7888ad849"),
    specification="COMPLIANT if dcterms:license is bdqval:NotEmpty; otherwise NOT_COMPLIANT",
)
def validation_license_notempty(
    license: Annotated[str | None, ActedUpon("dcterms:license")],
) -> DQResponse[ComplianceValue]:
    return validate_not_empty(license, "dcterms:license")


@validation(
    label="VALIDATION_DCTYPE_NOTEMPTY",
    guid="374b091a-fc90-4791-91e5-c1557c649169",
    version=_VERSION.format(guid="374b091a-fc90-4791-91e5-c1557c649169"),
    specification="COMPLIANT if dc:type is bdqval:NotEmpty; otherwise NOT_COMPLIANT",
)
def validation_dctype_notempty(
    dc_type: Annotated[str | None, ActedUpon("dc:type")],
) -> DQResponse[ComplianceValue]:
    return validate_not_empty(dc_type, "dc:type")


@validation(
    label="VALIDATION_OCCURRENCESTATUS_NOTEMPTY",
    guid="eb4a17f6-6bea-4cdd-93dd-d5a7e9d1eccf",
    version=_VERSION.format(guid="eb4a17f6-6bea-4cdd-93dd-d5a7e9d1eccf"),
    specification="COMPLIANT if dwc:occurrenceStatus is bdqval:NotEmpty; otherwise NOT_COMPLIANT",
)
def validation_occurrencestatus_notempty(
    occurrence_status: Annotated[str | None, ActedUpon("dwc:occurrenceStatus")],
) -> DQResponse[ComplianceValue]:
    return validate_not_empty(occurrence_status, "dwc:occurrenceStatus")


@issue(
    label="ISSUE_DATAGENERALIZATIONS_NOTEMPTY",
    guid="13d5a10e-188e-40fd-a22c-dbaa87b91df2",
    version=_VERSION.format(guid="13d5a10e-188e-40fd-a22c-dbaa87b91df2"),
    specification="POTENTIAL_ISSUE if dwc:dataGeneralizations is bdqval:NotEmpty; "
    "otherwise NOT_ISSUE",
)
def issue_datageneralizations_notempty(
    data_generalizations: Annotated[str | None, ActedUpon("dwc:dataGeneralizations")],
) -> DQResponse[IssueValue]:
    return issue_if_not_empty(
        data_generalizations, "dwc:dataGeneralizations", NOTE_DATAGENERALIZATIONS
    )


@issue(
    label="ISSUE_ESTABLISHMENTMEANS_NOTEMPTY",
    guid="acc8dff2-d8d1-483a-946d-65a02a452700",
    version=_VERSION.format(guid="acc8dff2-d8d1-483a-946d-65a02a452700"),
    specification="POTENTIAL_ISSUE if dwc:establishmentMeans is bdqval:NotEmpty; "
    "otherwise NOT_ISSUE",
)
def issue_establishmentmeans_notempty(
    establishment_means: Annotated[str | None, ActedUpon("dwc:establishmentMeans")],
) -> DQResponse[IssueValue]:
    return issue_if_not_empty(establishment_means, "dwc:establishmentMeans")
