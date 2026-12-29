"""The taxonRank Tests against the GBIF taxonomic rank vocabulary (Step 11).

The vocabulary (``rank.xml``) is read through the ``gbif-rank-vocabulary``
provider. The accepted ``bdqval:sourceAuthority`` values are the vocabulary's
name, its title and its address (ignoring case and surrounding spaces); any
other makes the Test EXTERNAL_PREREQUISITES_NOT_MET.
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

from .rank_vocabulary import RANK_AUTHORITY_NAME, RANK_URL, RankSource

_VERSION = "https://rs.tdwg.org/bdqtest/terms/version/{guid}-2026-12-16"
_ACCEPTED = {
    RANK_AUTHORITY_NAME.lower(),
    RANK_URL.lower(),
    "taxonomic rank gbif vocabulary",
    "gbif taxonrank vocabulary",
}
_TAIL = (
    " bdqval:sourceAuthority default = 'GBIF Vocabulary: Taxonomic Rank' "
    "{[https://rs.gbif.org/vocabulary/gbif/rank.xml]} "
    "{dwc:taxonRank [https://dwc.tdwg.org/list/#dwc_taxonRank]}"
)


def _authority_available(source_authority: str | None) -> bool:
    return is_empty(source_authority) or str(source_authority).strip().lower() in _ACCEPTED


def _external(message: str) -> DQResponse[Any]:
    return DQResponse(ResultState.EXTERNAL_PREREQUISITES_NOT_MET, None, message)


def taxonrank_standard(context: Context) -> Callable[..., Any]:
    source = RankSource(context)

    @validation(
        label="VALIDATION_TAXONRANK_STANDARD",
        guid="7bdb13a4-8a51-4ee5-be7f-20693fdb183e",
        version=_VERSION.format(guid="7bdb13a4-8a51-4ee5-be7f-20693fdb183e"),
        specification="EXTERNAL_PREREQUISITES_NOT_MET if the bdqval:sourceAuthority is not "
        "available; INTERNAL_PREREQUISITES_NOT_MET if dwc:taxonRank is "
        "bdqval:Empty; COMPLIANT if the value of dwc:taxonRank is in the "
        "bdqval:sourceAuthority; otherwise NOT_COMPLIANT.",
    )
    def validation_taxonrank_standard(
        taxon_rank: Annotated[str | None, ActedUpon("dwc:taxonRank")],
        source_authority: Annotated[
            str | None, Parameter("bdqval:sourceAuthority")
        ] = "GBIF TaxonRank Vocabulary",
    ) -> DQResponse[ComplianceValue]:
        if is_empty(taxon_rank):
            return DQResponse(
                ResultState.INTERNAL_PREREQUISITES_NOT_MET, None, "dwc:taxonRank is empty."
            )
        assert taxon_rank is not None
        if not _authority_available(source_authority):
            return _external(f"unsupported source authority [{source_authority}]")
        try:
            vocabulary = source.get()
        except ServiceUnavailable as error:
            return _external(str(error))
        compliant = vocabulary.is_standard(taxon_rank)
        return DQResponse(
            ResultState.RUN_HAS_RESULT,
            ComplianceValue.COMPLIANT if compliant else ComplianceValue.NOT_COMPLIANT,
            f"Provided value for dwc:taxonRank [{taxon_rank}] "
            + ("is" if compliant else "is not")
            + " in the GBIF taxonomic rank vocabulary.",
        )

    return validation_taxonrank_standard


def taxonrank_standardized(context: Context) -> Callable[..., Any]:
    source = RankSource(context)

    @amendment(
        label="AMENDMENT_TAXONRANK_STANDARDIZED",
        guid="e39098df-ef46-464c-9aef-bcdeee2a88cb",
        version=_VERSION.format(guid="e39098df-ef46-464c-9aef-bcdeee2a88cb"),
        specification="EXTERNAL_PREREQUISITES_NOT_MET if the bdqval:sourceAuthority is not "
        "available; INTERNAL_PREREQUISITES_NOT_MET if dwc:taxonRank is "
        "bdqval:Empty; AMENDED the value of dwc:taxonRank if it can be "
        "unambiguously matched to a term in the bdqval:sourceAuthority; otherwise "
        "NOT_AMENDED",
    )
    def amendment_taxonrank_standardized(
        taxon_rank: Annotated[str | None, ActedUpon("dwc:taxonRank")],
        source_authority: Annotated[
            str | None, Parameter("bdqval:sourceAuthority")
        ] = "GBIF TaxonRank Vocabulary",
    ) -> DQResponse[AmendmentValue]:
        if is_empty(taxon_rank):
            return DQResponse(
                ResultState.INTERNAL_PREREQUISITES_NOT_MET, None, "dwc:taxonRank is empty."
            )
        assert taxon_rank is not None
        if not _authority_available(source_authority):
            return _external(f"unsupported source authority [{source_authority}]")
        try:
            vocabulary = source.get()
        except ServiceUnavailable as error:
            return _external(str(error))
        if taxon_rank in vocabulary.labels:
            return DQResponse(
                ResultState.NOT_AMENDED,
                None,
                f"dwc:taxonRank [{taxon_rank}] is already a term of the source authority.",
            )
        standard = vocabulary.standardize(taxon_rank)
        if standard is None:
            return DQResponse(
                ResultState.NOT_AMENDED,
                None,
                f"No unambiguous amendment of dwc:taxonRank [{taxon_rank}] to the source "
                "authority found.",
            )
        return DQResponse(
            ResultState.AMENDED,
            {"dwc:taxonRank": standard},
            f"dwc:taxonRank [{taxon_rank}] amended to [{standard}] from the source authority.",
        )

    return amendment_taxonrank_standardized
