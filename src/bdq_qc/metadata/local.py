"""Tests over vocabularies that the standard defines locally.

``dc:type`` (the DCMI Type Vocabulary), ``dwc:basisOfRecord`` (local names of
Darwin Core classes) and ``dwc:occurrenceStatus`` (``present`` and ``absent``)
need no service. Layering: :mod:`bdq_qc.metadata.matching` holds the matching
steps, which the Java implementation spreads over several methods; each Test
here is its thin, annotated layer.
"""

import re
from typing import Annotated, Any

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

from .authority import Authority, UnsupportedAuthority, parse_authority, require
from .matching import match_literal

_VERSION = "https://rs.tdwg.org/bdqtest/terms/version/{guid}-2026-12-16"

DCTYPE_LITERALS = (
    "Collection",
    "Dataset",
    "Event",
    "Image",
    "InteractiveResource",
    "MovingImage",
    "PhysicalObject",
    "Service",
    "Software",
    "Sound",
    "StillImage",
    "Text",
)

# The local names of Darwin Core classes, as the Java implementation lists them.
BASISOFRECORD_LITERALS = (
    "Dataset",
    "Event",
    "EventAttribute",
    "EventMeasurement",
    "FossilSpecimen",
    "GeologicalContext",
    "HumanObservation",
    "Identification",
    "LivingSpecimen",
    "Location",
    "MachineObservation",
    "MaterialCitation",
    "MaterialSample",
    "MeasurementOrFact",
    "Occurrence",
    "OccurrenceMeasurement",
    "Organism",
    "PreservedSpecimen",
    "ResourceRelationship",
    "Sample",
    "SampleAttribute",
    "SamplingEvent",
    "SamplingLocation",
    "Taxon",
)

OCCURRENCESTATUS_LITERALS = ("present", "absent")
GBIF_OCCURRENCESTATUS_LITERALS = ("Present", "Absent")  # GBIF capitalises them

_DCTYPE_IRI = re.compile(r"^https?://purl\.org/dc/dcmitype/")
_BASISOFRECORD_IRI = re.compile(r"^https?://rs\.tdwg\.org/dwc/(dwctype|terms)/")


def _not_available(message: object) -> DQResponse[Any]:
    return DQResponse(ResultState.EXTERNAL_PREREQUISITES_NOT_MET, None, str(message))


def _amended(term: str, value: str, comment: str) -> DQResponse[AmendmentValue]:
    return DQResponse(ResultState.AMENDED, {term: value}, comment)


@validation(
    label="VALIDATION_DCTYPE_STANDARD",
    guid="cdaabb0d-a863-49d0-bc0f-738d771acba5",
    version=_VERSION.format(guid="cdaabb0d-a863-49d0-bc0f-738d771acba5"),
    specification="EXTERNAL_PREREQUISITES_NOT_MET if the bdqval:sourceAuthority is not "
    "available; INTERNAL_PREREQUISITES_NOT_MET if the value of dc:type is bdqval:Empty; "
    "COMPLIANT if the value of dc:type is a term name in the bdqval:sourceAuthority; "
    "otherwise NOT_COMPLIANT",
)
def validation_dctype_standard(
    dc_type: Annotated[str | None, ActedUpon("dc:type")],
) -> DQResponse[ComplianceValue]:
    if is_empty(dc_type):
        return DQResponse(ResultState.INTERNAL_PREREQUISITES_NOT_MET, None, "dc:type is empty.")
    if dc_type in DCTYPE_LITERALS:
        return DQResponse(
            ResultState.RUN_HAS_RESULT,
            ComplianceValue.COMPLIANT,
            "Provided value for dc:type is a valid dc:type literal.",
        )
    return DQResponse(
        ResultState.RUN_HAS_RESULT,
        ComplianceValue.NOT_COMPLIANT,
        "Provided value for dc:type is not a valid dc:type literal.",
    )


@amendment(
    label="AMENDMENT_DCTYPE_STANDARDIZED",
    guid="bd385eeb-44a2-464b-a503-7abe407ef904",
    version=_VERSION.format(guid="bd385eeb-44a2-464b-a503-7abe407ef904"),
    specification="EXTERNAL_PREREQUISITES_NOT_MET if the bdqval:sourceAuthority is not "
    "available; INTERNAL_PREREQUISITES_NOT_MET if the value of dc:type is bdqval:Empty; "
    "AMENDED the value of dc:type if it can be unambiguously interpreted as a term name "
    "in the bdqval:sourceAuthority; otherwise NOT_AMENDED",
)
def amendment_dctype_standardized(
    dc_type: Annotated[str | None, ActedUpon("dc:type")],
) -> DQResponse[AmendmentValue]:
    if is_empty(dc_type):
        return DQResponse(ResultState.INTERNAL_PREREQUISITES_NOT_MET, None, "dc:type is empty.")
    assert dc_type is not None
    if dc_type in DCTYPE_LITERALS:
        return DQResponse(
            ResultState.NOT_AMENDED, None, "Provided value for dc:type is a valid dc:type literal."
        )
    found = match_literal(dc_type, DCTYPE_LITERALS, iri_prefix=_DCTYPE_IRI)
    if found is None:
        return DQResponse(
            ResultState.NOT_AMENDED,
            None,
            f"Unable to propose an amendment to conform the provided value for dc:type "
            f"[{dc_type}] to a valid dc:type literal.",
        )
    return _amended(
        "dc:type",
        found.literal,
        f"Provided value for dc:type [{dc_type}] amended to the dc:type literal "
        f"[{found.literal}] ({found.how}).",
    )


@validation(
    label="VALIDATION_BASISOFRECORD_STANDARD",
    guid="42408a00-bf71-4892-a399-4325e2bc1fb8",
    version=_VERSION.format(guid="42408a00-bf71-4892-a399-4325e2bc1fb8"),
    specification="EXTERNAL_PREREQUISITES_NOT_MET if the bdqval:sourceAuthority is not "
    "available; INTERNAL_PREREQUISITES_NOT_MET if dwc:basisOfRecord is bdqval:Empty; "
    "COMPLIANT if the value of dwc:basisOfRecord is valid in the bdqval:sourceAuthority; "
    "otherwise NOT_COMPLIANT",
)
def validation_basisofrecord_standard(
    basis_of_record: Annotated[str | None, ActedUpon("dwc:basisOfRecord")],
    source_authority: Annotated[
        str | None, Parameter("bdqval:sourceAuthority")
    ] = "Darwin Core basisOfRecord",
) -> DQResponse[ComplianceValue]:
    if is_empty(basis_of_record):
        return DQResponse(
            ResultState.INTERNAL_PREREQUISITES_NOT_MET,
            None,
            "No value provided for dwc:basisOfRecord.",
        )
    try:
        require(source_authority, Authority.DWC_BASISOFRECORD, Authority.DWC_BASISOFRECORD)
    except UnsupportedAuthority as error:
        return _not_available(error)
    if basis_of_record in BASISOFRECORD_LITERALS:
        return DQResponse(
            ResultState.RUN_HAS_RESULT,
            ComplianceValue.COMPLIANT,
            "Provided value for dwc:basisOfRecord conforms to sourceAuthority.",
        )
    return DQResponse(
        ResultState.RUN_HAS_RESULT,
        ComplianceValue.NOT_COMPLIANT,
        f"Provided value for dwc:basisOfRecord [{basis_of_record}] not found in specified "
        "sourceAuthority.",
    )


@amendment(
    label="AMENDMENT_BASISOFRECORD_STANDARDIZED",
    guid="07c28ace-561a-476e-a9b9-3d5ad6e35933",
    version=_VERSION.format(guid="07c28ace-561a-476e-a9b9-3d5ad6e35933"),
    specification="EXTERNAL_PREREQUISITES_NOT_MET if the bdqval:sourceAuthority is not "
    "available; INTERNAL_PREREQUISITES_NOT_MET if dwc:basisOfRecord is bdqval:Empty; "
    "AMENDED the value of dwc:basisOfRecord if it could be unambiguously interpreted as a "
    "value in the bdqval:sourceAuthority; otherwise NOT_AMENDED",
)
def amendment_basisofrecord_standardized(
    basis_of_record: Annotated[str | None, ActedUpon("dwc:basisOfRecord")],
    source_authority: Annotated[
        str | None, Parameter("bdqval:sourceAuthority")
    ] = "Darwin Core basisOfRecord",
) -> DQResponse[AmendmentValue]:
    try:
        require(source_authority, Authority.DWC_BASISOFRECORD, Authority.DWC_BASISOFRECORD)
    except UnsupportedAuthority as error:
        if is_empty(basis_of_record):
            return DQResponse(
                ResultState.INTERNAL_PREREQUISITES_NOT_MET,
                None,
                "Provided value for dwc:basisOfRecord is empty.",
            )
        return _not_available(error)
    if is_empty(basis_of_record):
        return DQResponse(
            ResultState.INTERNAL_PREREQUISITES_NOT_MET,
            None,
            "Provided value for dwc:basisOfRecord is empty.",
        )
    assert basis_of_record is not None
    if basis_of_record in BASISOFRECORD_LITERALS:
        return DQResponse(
            ResultState.NOT_AMENDED,
            None,
            "Provided value for dwc:basisOfRecord is a valid dwc:basisOfRecord literal.",
        )
    found = match_literal(
        basis_of_record,
        BASISOFRECORD_LITERALS,
        iri_prefix=_BASISOFRECORD_IRI,
        ignore_spaces=True,
        punctuation=True,
        substring=True,
    )
    if found is None:
        return DQResponse(
            ResultState.NOT_AMENDED,
            None,
            "Unable to propose an amendment to conform the provided value for "
            f"dwc:basisOfRecord [{basis_of_record}] to a valid dwc:basisOfRecord literal.",
        )
    return _amended(
        "dwc:basisOfRecord",
        found.literal,
        f"Provided value for dwc:basisOfRecord [{basis_of_record}] amended to the "
        f"dwc:basisOfRecord literal [{found.literal}] ({found.how}).",
    )


@validation(
    label="VALIDATION_OCCURRENCESTATUS_STANDARD",
    guid="7af25f1e-a4e2-4ff4-b161-d1f25a5c3e47",
    version=_VERSION.format(guid="7af25f1e-a4e2-4ff4-b161-d1f25a5c3e47"),
    specification="EXTERNAL_PREREQUISITES_NOT_MET if the bdqval:sourceAuthority is not "
    "available; INTERNAL_PREREQUISITES_NOT_MET if dwc:occurrenceStatus is bdqval:Empty; "
    "COMPLIANT if the value of dwc:occurrenceStatus is resolved in the "
    "bdqval:sourceAuthority; otherwise NOT_COMPLIANT",
)
def validation_occurrencestatus_standard(
    occurrence_status: Annotated[str | None, ActedUpon("dwc:occurrenceStatus")],
    source_authority: Annotated[
        str | None, Parameter("bdqval:sourceAuthority")
    ] = "Regex present/absent",
) -> DQResponse[ComplianceValue]:
    if is_empty(occurrence_status):
        return DQResponse(
            ResultState.INTERNAL_PREREQUISITES_NOT_MET,
            None,
            "No value provided for dwc:occurrenceStatus.",
        )
    try:
        authority = parse_authority(source_authority, Authority.DWC_OCCURRENCE_STATUS)
    except UnsupportedAuthority as error:
        return _not_available(error)
    if authority is Authority.DWC_OCCURRENCE_STATUS:
        literals = OCCURRENCESTATUS_LITERALS
    elif authority is Authority.GBIF_OCCURRENCESTATUS:
        literals = GBIF_OCCURRENCESTATUS_LITERALS
    else:
        return _not_available(f"source authority [{source_authority}] does not apply to this Test")
    if occurrence_status in literals:
        return DQResponse(
            ResultState.RUN_HAS_RESULT,
            ComplianceValue.COMPLIANT,
            "Provided value for dwc:occurrenceStatus conforms to sourceAuthority.",
        )
    return DQResponse(
        ResultState.RUN_HAS_RESULT,
        ComplianceValue.NOT_COMPLIANT,
        f"Provided value for dwc:occurrenceStatus [{occurrence_status}] not found in "
        "specified sourceAuthority.",
    )
