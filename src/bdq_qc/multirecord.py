"""The 144 mechanical MultiRecord Measures of the pinned BDQ baseline.

Registration metadata comes from the generated ``multirecord_measures.csv``
table. Only the three generic aggregation rules contain decision logic; these
small factories preserve each Measure's RDF identity and typed signature.
"""

from collections.abc import Callable, Sequence
from typing import Annotated, Any, TypeVar

from bdq_qc.ffdq import (
    ActedUpon,
    CompletenessValue,
    ComplianceValue,
    DQResponse,
    MultiRecordMeasure,
    Registry,
    ResultState,
    measure,
    multirecord_measures,
    standard_tests,
)
from bdq_qc.ffdq.aggregation import (
    complete_if_all_compliant,
    complete_if_all_compliant_or_internal_prerequisites_not_met,
    count_compliant,
    validated_responses,
)

F = TypeVar("F", bound=Callable[..., Any])
STRICT_QA = "complete_if_all_compliant"
INTERNAL_QA = "complete_if_all_compliant_or_internal_prerequisites_not_met"
SOURCES = {test.guid: test for test in standard_tests()}


def _named(function: F, label: str) -> F:
    name = label.lower()
    function.__name__ = name
    function.__qualname__ = name
    return function


def _check_registration(row: MultiRecordMeasure) -> None:
    source = SOURCES.get(row.aggregated_guid)
    if (
        source is None
        or source.label != row.aggregated_label
        or source.kind != "Validation"
        or source.resource_type != "SingleRecord"
        or row.aggregated_kind != "validation"
    ):
        raise ValueError(f"{row.label}: upstream is not its SingleRecord Validation")


def _qa_function(row: MultiRecordMeasure) -> Callable[..., Any]:
    if row.rule not in (STRICT_QA, INTERNAL_QA) or row.return_type != "CompletenessValue":
        raise ValueError(f"{row.label}: inconsistent QA registration metadata")

    @measure(
        label=row.label,
        guid=row.guid,
        version=row.version,
        specification=row.specification,
        resource_type="MultiRecord",
    )
    def aggregate(
        outcomes: Annotated[
            Sequence[DQResponse[ComplianceValue]],
            ActedUpon("bdqval:AggregatedTestResponseOutcomes", aggregates=row.aggregated_guid),
        ],
    ) -> DQResponse[CompletenessValue]:
        responses = validated_responses(outcomes, row.aggregated_guid)
        if row.rule == STRICT_QA:
            result = complete_if_all_compliant(responses)
        else:
            result = complete_if_all_compliant_or_internal_prerequisites_not_met(responses)
        return DQResponse(ResultState.RUN_HAS_RESULT, result)

    return _named(aggregate, row.label)


def _count_function(row: MultiRecordMeasure) -> Callable[..., Any]:
    if row.rule != "count_compliant" or row.return_type != "int":
        raise ValueError(f"{row.label}: inconsistent count registration metadata")

    @measure(
        label=row.label,
        guid=row.guid,
        version=row.version,
        specification=row.specification,
        resource_type="MultiRecord",
    )
    def aggregate(
        outcomes: Annotated[
            Sequence[DQResponse[ComplianceValue]],
            ActedUpon("bdqval:AggregatedTestResponseOutcomes", aggregates=row.aggregated_guid),
        ],
    ) -> DQResponse[int]:
        responses = validated_responses(outcomes, row.aggregated_guid)
        return DQResponse(ResultState.RUN_HAS_RESULT, count_compliant(responses))

    return _named(aggregate, row.label)


def _make_measure(row: MultiRecordMeasure) -> Callable[..., Any]:
    _check_registration(row)
    if row.return_type == "CompletenessValue":
        return _qa_function(row)
    if row.return_type == "int":
        return _count_function(row)
    raise ValueError(f"{row.label}: unsupported return type {row.return_type!r}")


registry = Registry(_make_measure(row) for row in multirecord_measures())

__all__ = ["registry"]
