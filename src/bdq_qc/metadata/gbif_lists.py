"""Pathway, sex and type status against GBIF vocabularies.

Layering: the Tests share one validation and one amendment ladder over a
:class:`~bdq_qc.metadata.vocabulary.Vocabulary`; each Test is a thin factory
naming its term, vocabulary and authority. Fragments of sex and type status
are matched by prefix (``f`` for Female, ``Holo.`` for Holotype); pathway also
allows a fragment of more than four characters inside a term name, and a match
ignoring case, spaces, hyphens and underscores.

Type status is a ``|`` delimited list; the first word of each element is
matched and the rest of the element is kept as it was.
"""

import re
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

from .authority import Authority, UnsupportedAuthority, require
from .vocabulary import Match, Vocabulary, VocabularySource

_VERSION = "https://rs.tdwg.org/bdqtest/terms/version/{guid}-2026-12-16"


def _status(state: ResultState, comment: str) -> DQResponse[Any]:
    return DQResponse(state, None, comment)


def _separators(value: str) -> str:
    return re.sub(r"[\s_-]+", "", value.strip().lower())


def _standardize(vocabulary: Vocabulary, value: str, kind: str) -> str | None:
    """The one term ``value`` stands for, or None. ``kind`` is pathway, sex or typestatus."""
    found = vocabulary.resolve(value)
    if found.match is Match.ALTERNATE:
        return found.term
    if found.match is Match.AMBIGUOUS:
        return None
    if kind == "pathway":
        key = _separators(value)
        terms = {
            term
            for term, aliases in vocabulary.labels.items()
            for alias in (term, *aliases)
            if key and _separators(alias) == key
        }
        if len(terms) == 1:
            return next(iter(terms))
        found = vocabulary.fragment(value, terms_only=True)
    else:
        found = vocabulary.fragment(value, prefix=True)
    return found.term if found.match is Match.ALTERNATE else None


def _load(
    source: VocabularySource, name: str, text: str | None, authority: Authority
) -> Vocabulary | DQResponse[Any]:
    """The vocabulary, or the EXTERNAL_PREREQUISITES_NOT_MET response saying why not."""
    try:
        require(text, authority, authority)
        return source.get(name)
    except (UnsupportedAuthority, ServiceUnavailable) as error:
        return _status(ResultState.EXTERNAL_PREREQUISITES_NOT_MET, str(error))


def _validate(
    source: VocabularySource,
    name: str,
    authority: Authority,
    term: str,
    value: str | None,
    text: str | None,
) -> DQResponse[ComplianceValue]:
    if is_empty(value):
        return _status(ResultState.INTERNAL_PREREQUISITES_NOT_MET, f"{term} is empty.")
    assert value is not None
    vocabulary = _load(source, name, text, authority)
    if isinstance(vocabulary, DQResponse):
        return vocabulary
    if term == "dwc:typeStatus":
        words = [_first_word(bit) for bit in value.split("|")]
        compliant = all(word in vocabulary for word in words)
    else:
        compliant = value in vocabulary
    return DQResponse(
        ResultState.RUN_HAS_RESULT,
        ComplianceValue.COMPLIANT if compliant else ComplianceValue.NOT_COMPLIANT,
        f"Provided value of {term} [{value}] "
        + ("was" if compliant else "was not")
        + " found in the source authority.",
    )


def _first_word(bit: str) -> str:
    return bit.strip().split(" ", 1)[0]


def _amend(
    source: VocabularySource,
    name: str,
    authority: Authority,
    term: str,
    kind: str,
    value: str | None,
    text: str | None,
) -> DQResponse[AmendmentValue]:
    if is_empty(value):
        return _status(ResultState.INTERNAL_PREREQUISITES_NOT_MET, f"{term} is empty.")
    assert value is not None
    vocabulary = _load(source, name, text, authority)
    if isinstance(vocabulary, DQResponse):
        return vocabulary
    if kind == "typestatus":
        bits = [bit.strip() for bit in value.split("|")]
        out: list[str] = []
        for bit in bits:
            word = _first_word(bit)
            if word in vocabulary:
                out.append(bit)
                continue
            term_found = _standardize(vocabulary, word, kind)
            out.append(bit.replace(word, term_found, 1) if term_found else bit)
        amended = " | ".join(out)
        if all(_first_word(bit) in vocabulary for bit in bits):
            return _status(ResultState.NOT_AMENDED, f"{term} already matches the source authority.")
        if amended == value:
            return _status(ResultState.NOT_AMENDED, f"No amendment of {term} [{value}] found.")
        return DQResponse(
        ResultState.AMENDED, {term: amended}, f"{term} [{value}] conformed to [{amended}]."
    )
    if value in vocabulary:
        return _status(ResultState.NOT_AMENDED, f"{term} is already a term of the authority.")
    standard = _standardize(vocabulary, value, kind)
    if standard is None:
        return _status(
            ResultState.NOT_AMENDED, f"Unable to conform {term} [{value}] to the source authority."
        )
    return DQResponse(
        ResultState.AMENDED, {term: standard}, f"{term} [{value}] conformed to [{standard}]."
    )


def _spec_validation(term: str, tail: str) -> str:
    return (
        "EXTERNAL_PREREQUISITES_NOT_MET if the bdqval:sourceAuthority is not available; "
        f"INTERNAL_PREREQUISITES_NOT_MET if {term} is bdqval:Empty; COMPLIANT if {tail} is "
        "in the bdqval:sourceAuthority; otherwise NOT_COMPLIANT."
    )


def _spec_amendment(term: str, tail: str, end: str) -> str:
    return (
        "EXTERNAL_PREREQUISITES_NOT_MET if the bdqval:sourceAuthority is not available; "
        f"INTERNAL_PREREQUISITES_NOT_MET if {term} is bdqval:Empty; AMENDED {tail} if it can "
        "be unambiguously matched to a term in the bdqval:sourceAuthority; "
        f"otherwise NOT_AMENDED{end}"
    )


def pathway_standard(context: Context) -> Callable[..., Any]:
    source = VocabularySource(context)

    @validation(
        label="VALIDATION_PATHWAY_STANDARD",
        guid="5424e933-bee7-4125-839e-d8743ea69f93",
        version=_VERSION.format(guid="5424e933-bee7-4125-839e-d8743ea69f93"),
        specification=_spec_validation("dwc:pathway", "the value of dwc:pathway"),
    )
    def validation_pathway_standard(
        pathway: Annotated[str | None, ActedUpon("dwc:pathway")],
        source_authority: Annotated[
            str | None, Parameter("bdqval:sourceAuthority")
        ] = "Pathway Controlled Vocabulary List of Terms",
    ) -> DQResponse[ComplianceValue]:
        return _validate(
            source, "Pathway", Authority.GBIF_PATHWAY, "dwc:pathway", pathway, source_authority
        )

    return validation_pathway_standard


def pathway_standardized(context: Context) -> Callable[..., Any]:
    source = VocabularySource(context)

    @amendment(
        label="AMENDMENT_PATHWAY_STANDARDIZED",
        guid="f9205977-f145-44f5-8cb9-e3e2e35ce908",
        version=_VERSION.format(guid="f9205977-f145-44f5-8cb9-e3e2e35ce908"),
        specification=_spec_amendment("dwc:pathway", "the value of dwc:pathway", ""),
    )
    def amendment_pathway_standardized(
        pathway: Annotated[str | None, ActedUpon("dwc:pathway")],
        source_authority: Annotated[
            str | None, Parameter("bdqval:sourceAuthority")
        ] = "Pathway Controlled Vocabulary List of Terms",
    ) -> DQResponse[AmendmentValue]:
        return _amend(
            source,
            "Pathway",
            Authority.GBIF_PATHWAY,
            "dwc:pathway",
            "pathway",
            pathway,
            source_authority,
        )

    return amendment_pathway_standardized


def sex_standard(context: Context) -> Callable[..., Any]:
    source = VocabularySource(context)

    @validation(
        label="VALIDATION_SEX_STANDARD",
        guid="88d8598b-3318-483d-9475-a5acf9887404",
        version=_VERSION.format(guid="88d8598b-3318-483d-9475-a5acf9887404"),
        specification=_spec_validation("dwc:sex", "the value of dwc:sex"),
    )
    def validation_sex_standard(
        sex: Annotated[str | None, ActedUpon("dwc:sex")],
        source_authority: Annotated[
            str | None, Parameter("bdqval:sourceAuthority")
        ] = "GBIF Sex Vocabulary",
    ) -> DQResponse[ComplianceValue]:
        return _validate(source, "Sex", Authority.GBIF_SEX, "dwc:sex", sex, source_authority)

    return validation_sex_standard


def sex_standardized(context: Context) -> Callable[..., Any]:
    source = VocabularySource(context)

    @amendment(
        label="AMENDMENT_SEX_STANDARDIZED",
        guid="33c45ae1-e2db-462a-a59e-7169bb01c5d6",
        version=_VERSION.format(guid="33c45ae1-e2db-462a-a59e-7169bb01c5d6"),
        specification=_spec_amendment("dwc:sex", "the value of dwc:sex", ""),
    )
    def amendment_sex_standardized(
        sex: Annotated[str | None, ActedUpon("dwc:sex")],
        source_authority: Annotated[
            str | None, Parameter("bdqval:sourceAuthority")
        ] = "GBIF Sex Vocabulary",
    ) -> DQResponse[AmendmentValue]:
        return _amend(source, "Sex", Authority.GBIF_SEX, "dwc:sex", "sex", sex, source_authority)

    return amendment_sex_standardized


def typestatus_standard(context: Context) -> Callable[..., Any]:
    source = VocabularySource(context)

    @validation(
        label="VALIDATION_TYPESTATUS_STANDARD",
        guid="4833a522-12eb-4fe0-b4cf-7f7a337a6048",
        version=_VERSION.format(guid="4833a522-12eb-4fe0-b4cf-7f7a337a6048"),
        specification=_spec_validation(
            "dwc:typeStatus",
            "the value of the first word in each &#124; delimited portion of dwc:typeStatus",
        ),
    )
    def validation_typestatus_standard(
        type_status: Annotated[str | None, ActedUpon("dwc:typeStatus")],
        source_authority: Annotated[
            str | None, Parameter("bdqval:sourceAuthority")
        ] = "GBIF TypeStatus Vocabulary",
    ) -> DQResponse[ComplianceValue]:
        return _validate(
            source,
            "TypeStatus",
            Authority.GBIF_TYPESTATUS,
            "dwc:typeStatus",
            type_status,
            source_authority,
        )

    return validation_typestatus_standard


def typestatus_standardized(context: Context) -> Callable[..., Any]:
    source = VocabularySource(context)

    @amendment(
        label="AMENDMENT_TYPESTATUS_STANDARDIZED",
        guid="b3471c65-b53e-453b-8282-abfa27bf1805",
        version=_VERSION.format(guid="b3471c65-b53e-453b-8282-abfa27bf1805"),
        specification=_spec_amendment(
            "dwc:typeStatus",
            "the value of the first word in each &#124; delimited portion of dwc:typeStatus",
            ".",
        ),
    )
    def amendment_typestatus_standardized(
        type_status: Annotated[str | None, ActedUpon("dwc:typeStatus")],
        source_authority: Annotated[
            str | None, Parameter("bdqval:sourceAuthority")
        ] = "GBIF TypeStatus Vocabulary",
    ) -> DQResponse[AmendmentValue]:
        return _amend(
            source,
            "TypeStatus",
            Authority.GBIF_TYPESTATUS,
            "dwc:typeStatus",
            "typestatus",
            type_status,
            source_authority,
        )

    return amendment_typestatus_standardized
