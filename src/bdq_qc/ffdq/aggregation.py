"""Validation and generic rules for MultiRecord response aggregation."""

from collections.abc import Iterable, Sequence
from typing import cast

from .context import ConfigurationError
from .model import CompletenessValue, ComplianceValue, DQResponse, ResultState
from .response_list import SourcedResponse


class ResponseCollectionError(ConfigurationError):
    """A response collection violates the MultiRecord Measure input contract.

    This is a caller/binding error, like an argument that does not fit a Test's
    signature, rather than a scientific result from the Measure.
    """


def validated_responses(
    outcomes: Iterable[object], source_guid: str
) -> list[DQResponse[ComplianceValue]]:
    """Return validated Responses for one SingleRecord Validation.

    Bare ``DQResponse`` objects use the Measure's declared upstream as their
    implicit source. ``SourcedResponse`` envelopes make the source explicit
    and may carry an opaque string record identity. The two forms cannot be
    mixed in one collection. Duplicate identities are rejected; bare
    Responses have no identity and therefore cannot be deduplicated.
    """
    if isinstance(outcomes, (str, bytes)) or not isinstance(outcomes, Iterable):
        raise ResponseCollectionError("MultiRecord input must be an iterable of Responses")
    items = list(outcomes)
    enveloped: bool | None = None
    seen_records: set[str] = set()
    responses: list[DQResponse[ComplianceValue]] = []
    for index, item in enumerate(items):
        if not isinstance(item, (DQResponse, SourcedResponse)):
            raise ResponseCollectionError(f"Response {index} is null or not a DQResponse")
        item_enveloped = isinstance(item, SourcedResponse)
        if enveloped is None:
            enveloped = item_enveloped
        elif item_enveloped != enveloped:
            raise ResponseCollectionError(
                "Cannot mix bare DQResponse and SourcedResponse inputs in one collection"
            )
        if isinstance(item, SourcedResponse):
            if item.test_guid != source_guid:
                raise ResponseCollectionError(
                    f"Response {index} comes from {item.test_guid!r}; "
                    f"this Measure aggregates {source_guid!r}"
                )
            if item.record_id is not None:
                if not isinstance(item.record_id, str):
                    raise ResponseCollectionError(
                        f"Response {index} record identity must be a string or None"
                    )
                if item.record_id in seen_records:
                    raise ResponseCollectionError(
                        f"Duplicate response for record {item.record_id!r}"
                    )
                seen_records.add(item.record_id)
            response = item.response
        else:
            response = item
        responses.append(_validated_response(response, index))
    return responses


def _validated_response(response: object, index: int) -> DQResponse[ComplianceValue]:
    if not isinstance(response, DQResponse):
        raise ResponseCollectionError(f"Response {index} envelope has no DQResponse")
    if not isinstance(response.status, ResultState):
        raise ResponseCollectionError(f"Response {index} has a malformed status")
    if response.status is ResultState.RUN_HAS_RESULT:
        if not isinstance(response.result, ComplianceValue):
            raise ResponseCollectionError(
                f"Response {index} with RUN_HAS_RESULT needs a ComplianceValue result"
            )
    elif response.status in (
        ResultState.INTERNAL_PREREQUISITES_NOT_MET,
        ResultState.EXTERNAL_PREREQUISITES_NOT_MET,
    ):
        if response.result is not None:
            raise ResponseCollectionError(
                f"Response {index} without a result state must have a null result"
            )
    else:
        raise ResponseCollectionError(
            f"Response {index} status {response.status.value} is not a Validation response"
        )
    return cast(DQResponse[ComplianceValue], response)


def complete_if_all_compliant(
    responses: Sequence[DQResponse[ComplianceValue]],
) -> CompletenessValue:
    """COMPLETE exactly when every source Response is COMPLIANT (vacuously if empty)."""
    complete = all(response.result is ComplianceValue.COMPLIANT for response in responses)
    return CompletenessValue.COMPLETE if complete else CompletenessValue.NOT_COMPLETE


def complete_if_all_compliant_or_internal_prerequisites_not_met(
    responses: Sequence[DQResponse[ComplianceValue]],
) -> CompletenessValue:
    """COMPLETE when every Response is COMPLIANT or has internal prerequisites unmet."""
    complete = all(
        response.result is ComplianceValue.COMPLIANT
        or response.status is ResultState.INTERNAL_PREREQUISITES_NOT_MET
        for response in responses
    )
    return CompletenessValue.COMPLETE if complete else CompletenessValue.NOT_COMPLETE


def count_compliant(responses: Sequence[DQResponse[ComplianceValue]]) -> int:
    """Count source Responses whose result is COMPLIANT."""
    return sum(response.result is ComplianceValue.COMPLIANT for response in responses)
