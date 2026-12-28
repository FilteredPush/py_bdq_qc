"""The ``*_FOUND`` Tests: is a higher taxon known to the authority at that rank (Step 11).

kingdom, phylum, class, order, family and genus share one implementation,
:func:`found_test`. The default ``bdqval:sourceAuthority`` is the latest
Catalogue of Life; WoRMS, IRMNG, the GBIF Backbone and some GBIF checklists
can be named instead (see :mod:`bdq_qc.sciname.authority`). Only the
``catalogue-of-life`` provider is required; naming another authority needs its
provider in the context too (a missing one is a ConfigurationError, not a
Response). The acted-upon parameter is called ``value`` in each Test.
"""

from collections.abc import Callable
from typing import Annotated, Any

from bdq_qc.ffdq import (
    ActedUpon,
    ComplianceValue,
    Context,
    DQResponse,
    Parameter,
    ResultState,
    ServiceUnavailable,
    is_empty,
    validation,
)

from .authority import DEFAULT_AUTHORITY, UnsupportedAuthority, found_at_rank, parse_source

_VERSION = "https://rs.tdwg.org/bdqtest/terms/version/{guid}-2026-12-16"
_TAIL = (
    ' bdqval:sourceAuthority default = "CatalogOfLife:Latest" {[https://www.catalogueoflife.org/]} '
    "{API endpoint [https://api.checklistbank.org/dataset/3LR/nameusage/search"
    "?type=EXACT&content=SCIENTIFIC_NAME&q=]}"
)


def found_test(label: str, guid: str, term: str, rank: str, context: Context) -> Callable[..., Any]:
    """The Test ``label`` for ``dwc:{term}`` at ``rank``, bound to ``context``."""

    def check(value: str | None, source_authority: str | None) -> DQResponse[ComplianceValue]:
        if is_empty(value):
            return DQResponse(
                ResultState.INTERNAL_PREREQUISITES_NOT_MET, None, f"dwc:{term} is empty."
            )
        assert value is not None
        try:
            source = parse_source(source_authority)
        except UnsupportedAuthority as error:
            return DQResponse(ResultState.EXTERNAL_PREREQUISITES_NOT_MET, None, str(error))
        try:
            found = found_at_rank(context, source, value, rank)
        except ServiceUnavailable as error:
            return DQResponse(ResultState.EXTERNAL_PREREQUISITES_NOT_MET, None, str(error))
        return DQResponse(
            ResultState.RUN_HAS_RESULT,
            ComplianceValue.COMPLIANT if found else ComplianceValue.NOT_COMPLIANT,
            f"Exact match to the provided {rank} [{value.strip()}] found in {source.name}."
            if found
            else f"No exact match to the provided {rank} [{value.strip()}] found in {source.name}.",
        )

    @validation(
        label=label,
        guid=guid,
        version=_VERSION.format(guid=guid),
        specification="EXTERNAL_PREREQUISITES_NOT_MET if the bdqval:sourceAuthority is not "
        f"available; INTERNAL_PREREQUISITES_NOT_MET if dwc:{term} is EMPTY; COMPLIANT if the "
        f"value of dwc:{term} was found as a value at the rank of {rank} by the "
        "bdqval:sourceAuthority; otherwise NOT_COMPLIANT" + _TAIL,
    )
    def found(
        value: Annotated[str | None, ActedUpon(f"dwc:{term}")],
        source_authority: Annotated[
            str | None, Parameter("bdqval:sourceAuthority")
        ] = DEFAULT_AUTHORITY,
    ) -> DQResponse[ComplianceValue]:
        return check(value, source_authority)

    return found


def _factory(label: str, guid: str, term: str) -> Callable[[Context], Callable[..., Any]]:
    def factory(context: Context) -> Callable[..., Any]:
        return found_test(label, guid, term, term, context)

    factory.__name__ = f"validation_{term}_found"
    return factory


validation_kingdom_found = _factory(
    "VALIDATION_KINGDOM_FOUND", "125b5493-052d-4a0d-a3e1-ed5bf792689e", "kingdom"
)
validation_phylum_found = _factory(
    "VALIDATION_PHYLUM_FOUND", "eaad41c5-1d46-4917-a08b-4fd1d7ff5c0f", "phylum"
)
validation_class_found = _factory(
    "VALIDATION_CLASS_FOUND", "2cd6884e-3d14-4476-94f7-1191cfff309b", "class"
)
validation_order_found = _factory(
    "VALIDATION_ORDER_FOUND", "81cc974d-43cc-4c0f-a5e0-afa23b455aa3", "order"
)
validation_family_found = _factory(
    "VALIDATION_FAMILY_FOUND", "3667556d-d8f5-454c-922b-af8af38f613c", "family"
)
validation_genus_found = _factory(
    "VALIDATION_GENUS_FOUND", "f2ce7d55-5b1d-426a-b00e-6d4efe3058ec", "genus"
)
