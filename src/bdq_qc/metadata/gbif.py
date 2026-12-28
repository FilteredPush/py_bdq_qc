"""Tests whose authority is a GBIF vocabulary.

The vocabulary is read through the ``gbif-vocabularies`` provider of the
Context (see :mod:`bdq_qc.metadata.vocabulary`), so the same Tests run
against live GBIF, a recorded fixture or any other provider. A provider that
cannot answer makes the Test EXTERNAL_PREREQUISITES_NOT_MET.

Differences from the Java implementation, deliberate: a fragment that fits
labels of several terms is ambiguous (Java compared object references and
could pick one at random), and an authority that does not apply to the
Test's term is an unavailable authority for all of these Tests.
"""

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

from .authority import Authority, UnsupportedAuthority, parse_authority, require
from .vocabulary import Match, VocabularySource

_VERSION = "https://rs.tdwg.org/bdqtest/terms/version/{guid}-2026-12-16"


def _internal(term: str) -> DQResponse[Any]:
    return DQResponse(ResultState.INTERNAL_PREREQUISITES_NOT_MET, None, f"{term} is empty.")


def _external(error: object) -> DQResponse[Any]:
    return DQResponse(ResultState.EXTERNAL_PREREQUISITES_NOT_MET, None, str(error))


def _compliance(term: str, value: str, compliant: bool) -> DQResponse[ComplianceValue]:
    return DQResponse(
        ResultState.RUN_HAS_RESULT,
        ComplianceValue.COMPLIANT if compliant else ComplianceValue.NOT_COMPLIANT,
        f"Provided value for {term} [{value}] "
        + (
            "is a term in the source authority." if compliant else "is not in the source authority."
        ),
    )


def _amended(term: str, old: str, new: str) -> DQResponse[AmendmentValue]:
    return DQResponse(
        ResultState.AMENDED, {term: new}, f"{term} [{old}] amended to [{new}] from the authority."
    )


def _not_amended(term: str, value: str) -> DQResponse[AmendmentValue]:
    return DQResponse(
        ResultState.NOT_AMENDED,
        None,
        f"No unambiguous amendment of {term} [{value}] to the source authority found.",
    )


def establishmentmeans_standard(context: Context) -> Callable[..., Any]:
    source = VocabularySource(context)

    @validation(
        label="VALIDATION_ESTABLISHMENTMEANS_STANDARD",
        guid="4eb48fdf-7299-4d63-9d08-246902e2857f",
        version=_VERSION.format(guid="4eb48fdf-7299-4d63-9d08-246902e2857f"),
        specification="EXTERNAL_PREREQUISITES_NOT_MET if the bdqval:sourceAuthority is not "
        "available; INTERNAL_PREREQUISITES_NOT_MET if dwc:establishmentMeans is bdqval:Empty; "
        "COMPLIANT if the value of dwc:establishmentMeans is in the bdqval:sourceAuthority; "
        "otherwise NOT_COMPLIANT.",
    )
    def validation_establishmentmeans_standard(
        establishment_means: Annotated[str | None, ActedUpon("dwc:establishmentMeans")],
        source_authority: Annotated[
            str | None, Parameter("bdqval:sourceAuthority")
        ] = "Establishment Means Controlled Vocabulary List of Terms",
    ) -> DQResponse[ComplianceValue]:
        if is_empty(establishment_means):
            return _internal("dwc:establishmentMeans")
        assert establishment_means is not None
        try:
            require(
                source_authority,
                Authority.GBIF_ESTABLISHMENTMEANS,
                Authority.GBIF_ESTABLISHMENTMEANS,
            )
        except UnsupportedAuthority as error:
            return _external(error)
        try:
            vocabulary = source.get("EstablishmentMeans")
        except ServiceUnavailable as error:
            return _external(error)
        return _compliance(
            "dwc:establishmentMeans", establishment_means, establishment_means in vocabulary
        )

    return validation_establishmentmeans_standard


def establishmentmeans_standardized(context: Context) -> Callable[..., Any]:
    source = VocabularySource(context)

    @amendment(
        label="AMENDMENT_ESTABLISHMENTMEANS_STANDARDIZED",
        guid="15d15927-7a22-43f8-88d6-298f5eb45c4c",
        version=_VERSION.format(guid="15d15927-7a22-43f8-88d6-298f5eb45c4c"),
        specification="EXTERNAL_PREREQUISITES_NOT_MET if the bdqval:sourceAuthority is not "
        "available; INTERNAL_PREREQUISITES_NOT_MET if dwc:establishmentMeans is bdqval:Empty; "
        "AMENDED the value of dwc:establishmentMeans if it can be unambiguously matched to a "
        "term in the bdqval:sourceAuthority; otherwise NOT_AMENDED",
    )
    def amendment_establishmentmeans_standardized(
        establishment_means: Annotated[str | None, ActedUpon("dwc:establishmentMeans")],
        source_authority: Annotated[
            str | None, Parameter("bdqval:sourceAuthority")
        ] = "Establishment Means Controlled Vocabulary List of Terms",
    ) -> DQResponse[AmendmentValue]:
        if is_empty(establishment_means):
            return _internal("dwc:establishmentMeans")
        assert establishment_means is not None
        try:
            require(
                source_authority,
                Authority.GBIF_ESTABLISHMENTMEANS,
                Authority.GBIF_ESTABLISHMENTMEANS,
            )
        except UnsupportedAuthority as error:
            return _external(error)
        try:
            vocabulary = source.get("EstablishmentMeans")
        except ServiceUnavailable as error:
            return _external(error)
        found = vocabulary.resolve(establishment_means)
        if found.match is Match.EXACT:
            return DQResponse(
                ResultState.NOT_AMENDED, None, "dwc:establishmentMeans is already a term."
            )
        if found.match is Match.NONE:
            found = vocabulary.fragment(establishment_means)
        if found.term is None:
            return _not_amended("dwc:establishmentMeans", establishment_means)
        return _amended("dwc:establishmentMeans", establishment_means, found.term)

    return amendment_establishmentmeans_standardized


def degreeofestablishment_standard(context: Context) -> Callable[..., Any]:
    source = VocabularySource(context)

    @validation(
        label="VALIDATION_DEGREEOFESTABLISHMENT_STANDARD",
        guid="060e7734-607d-4737-8b2c-bfa17788bf1a",
        version=_VERSION.format(guid="060e7734-607d-4737-8b2c-bfa17788bf1a"),
        specification="EXTERNAL_PREREQUISITES_NOT_MET if the bdqval:sourceAuthority is not "
        "available; INTERNAL_PREREQUISITES_NOT_MET if dwc:degreeOfEstablishment is "
        "bdqval:Empty; COMPLIANT if the value of dwc:degreeOfEstablishment is in the "
        "bdqval:sourceAuthority; otherwise NOT_COMPLIANT.",
    )
    def validation_degreeofestablishment_standard(
        degree_of_establishment: Annotated[str | None, ActedUpon("dwc:degreeOfEstablishment")],
        source_authority: Annotated[
            str | None, Parameter("bdqval:sourceAuthority")
        ] = "Degree of Establishment Controlled Vocabulary List of Terms",
    ) -> DQResponse[ComplianceValue]:
        if is_empty(degree_of_establishment):
            return _internal("dwc:degreeOfEstablishment")
        assert degree_of_establishment is not None
        try:
            require(
                source_authority,
                Authority.GBIF_DEGREEOFESTABLISHMENT,
                Authority.GBIF_DEGREEOFESTABLISHMENT,
            )
        except UnsupportedAuthority as error:
            return _external(error)
        try:
            vocabulary = source.get("DegreeOfEstablishment")
        except ServiceUnavailable as error:
            return _external(error)
        return _compliance(
            "dwc:degreeOfEstablishment",
            degree_of_establishment,
            degree_of_establishment in vocabulary,
        )

    return validation_degreeofestablishment_standard


def degreeofestablishment_standardized(context: Context) -> Callable[..., Any]:
    source = VocabularySource(context)

    @amendment(
        label="AMENDMENT_DEGREEOFESTABLISHMENT_STANDARDIZED",
        guid="74ef1034-e289-4596-b5b0-cde73796697d",
        version=_VERSION.format(guid="74ef1034-e289-4596-b5b0-cde73796697d"),
        specification="EXTERNAL_PREREQUISITES_NOT_MET if the bdqval:sourceAuthority is not "
        "available; INTERNAL_PREREQUISITES_NOT_MET if dwc:degreeOfEstablishment is "
        "bdqval:Empty; AMENDED the value of dwc:degreeOfEstablishment if it can be "
        "unambiguously matched to a term in the bdqval:sourceAuthority; otherwise NOT_AMENDED",
    )
    def amendment_degreeofestablishment_standardized(
        degree_of_establishment: Annotated[str | None, ActedUpon("dwc:degreeOfEstablishment")],
        source_authority: Annotated[
            str | None, Parameter("bdqval:sourceAuthority")
        ] = "Degree of Establishment Controlled Vocabulary List of Terms",
    ) -> DQResponse[AmendmentValue]:
        if is_empty(degree_of_establishment):
            return _internal("dwc:degreeOfEstablishment")
        assert degree_of_establishment is not None
        try:
            require(
                source_authority,
                Authority.GBIF_DEGREEOFESTABLISHMENT,
                Authority.GBIF_DEGREEOFESTABLISHMENT,
            )
        except UnsupportedAuthority as error:
            return _external(error)
        try:
            vocabulary = source.get("DegreeOfEstablishment")
        except ServiceUnavailable as error:
            return _external(error)
        found = vocabulary.resolve(degree_of_establishment)
        if found.match is Match.EXACT:
            return DQResponse(
                ResultState.NOT_AMENDED, None, "dwc:degreeOfEstablishment is already a term."
            )
        if found.match is Match.NONE:
            squeezed = degree_of_establishment.strip().lower()
            if squeezed in ("widespread invasive", "widespreadinvasive"):
                found = vocabulary.resolve("widespreadInvasive")
            else:
                found = vocabulary.fragment(degree_of_establishment, terms_only=True)
        if found.term is None:
            return _not_amended("dwc:degreeOfEstablishment", degree_of_establishment)
        return _amended("dwc:degreeOfEstablishment", degree_of_establishment, found.term)

    return amendment_degreeofestablishment_standardized


def occurrencestatus_standardized(context: Context) -> Callable[..., Any]:
    source = VocabularySource(context)

    @amendment(
        label="AMENDMENT_OCCURRENCESTATUS_STANDARDIZED",
        guid="f8f3a093-042c-47a3-971a-a482aaaf3b75",
        version=_VERSION.format(guid="f8f3a093-042c-47a3-971a-a482aaaf3b75"),
        specification="EXTERNAL_PREREQUISITES_NOT_MET if the bdqval:sourceAuthority is not "
        "available; INTERNAL_PREREQUISITES_NOT_MET if dwc:occurrenceStatus is bdqval:Empty; "
        "AMENDED the value of dwc:occurrenceStatus if it can be unambiguously interpreted as "
        "a value in the bdqval:sourceAuthority; otherwise NOT_AMENDED",
    )
    def amendment_occurrencestatus_standardized(
        occurrence_status: Annotated[str | None, ActedUpon("dwc:occurrenceStatus")],
        source_authority: Annotated[
            str | None, Parameter("bdqval:sourceAuthority")
        ] = "Regex present/absent",
    ) -> DQResponse[AmendmentValue]:
        if is_empty(occurrence_status):
            return _internal("dwc:occurrenceStatus")
        assert occurrence_status is not None
        try:
            parse_authority(source_authority, Authority.DWC_OCCURRENCE_STATUS)
            require(
                source_authority,
                Authority.DWC_OCCURRENCE_STATUS,
                Authority.DWC_OCCURRENCE_STATUS,
                Authority.GBIF_OCCURRENCESTATUS,
            )
        except UnsupportedAuthority as error:
            return _external(error)
        # Like the Java implementation the GBIF vocabulary must be available
        try:
            vocabulary = source.get("OccurrenceStatus")
        except ServiceUnavailable as error:
            return _external(error)
        if occurrence_status in ("present", "absent"):
            return DQResponse(
                ResultState.NOT_AMENDED, None, "dwc:occurrenceStatus is already present or absent."
            )
        text = occurrence_status.strip()
        replacement = {"1": "present", "0": "absent"}.get(text)
        if replacement is None and text.lower() in ("present", "absent"):
            replacement = text.lower()
        if replacement is None:
            found = vocabulary.resolve(text.lower())
            if found.match is Match.ALTERNATE and found.term is not None:
                replacement = found.term.lower()
        if replacement is None:
            return _not_amended("dwc:occurrenceStatus", occurrence_status)
        return _amended("dwc:occurrenceStatus", occurrence_status, replacement)

    return amendment_occurrencestatus_standardized
