"""A minimal third-party implementation: one provider-dependent Test.

It shows the pattern for any Test that consults an authority: write the Test
as a function of a Context, register the factory, and let the execution
framework bind a registry to the providers it chooses. The stub identifiers
are not part of the BDQ standard.
"""

from typing import Annotated

from bdq_qc.ffdq import (
    ActedUpon,
    ComplianceValue,
    Context,
    DQResponse,
    Registry,
    Request,
    ResultState,
    ServiceUnavailable,
    is_empty,
    validation,
)
from bdq_qc.providers import CachedProvider, ReplayProvider

LABEL = "VALIDATION_STUB_NAME_KNOWN"
LOOKUP_URL = "https://authority.example.org/lookup"


def name_known(context: Context):
    @validation(
        label=LABEL,
        guid="5717b0d4-0000-4000-8000-000000000001",
        version="https://example.org/stub/version/5717b0d4-2026-12-28",
        specification="INTERNAL_PREREQUISITES_NOT_MET if dwc:scientificName is EMPTY; "
        "EXTERNAL_PREREQUISITES_NOT_MET if the authority is not available; "
        "COMPLIANT if the authority knows the name; otherwise NOT_COMPLIANT.",
    )
    def validation_stub_name_known(
        scientific_name: Annotated[str | None, ActedUpon("dwc:scientificName")],
    ) -> DQResponse[ComplianceValue]:
        if is_empty(scientific_name):
            return DQResponse(
                ResultState.INTERNAL_PREREQUISITES_NOT_MET,
                None,
                "No value provided for dwc:scientificName.",
            )
        try:
            answer = context.provider("authority").fetch(
                Request.of(LOOKUP_URL, {"name": scientific_name})
            )
        except ServiceUnavailable as error:
            return DQResponse(ResultState.EXTERNAL_PREREQUISITES_NOT_MET, None, str(error))
        known = answer.status == 200 and answer.json().get("found") is True
        return DQResponse(
            ResultState.RUN_HAS_RESULT,
            ComplianceValue.COMPLIANT if known else ComplianceValue.NOT_COMPLIANT,
            "The authority knows the name." if known else "The authority does not know the name.",
        )

    return validation_stub_name_known


def unbound_registry() -> Registry:
    registry = Registry()
    registry.register_factory(name_known)
    return registry


def bound_registry(fixture: str) -> Registry:
    """What each worker builds for itself: replay provider, cache, bound registry."""
    provider = CachedProvider(ReplayProvider.from_file(fixture))
    return unbound_registry().bind(Context({"authority": provider}))
