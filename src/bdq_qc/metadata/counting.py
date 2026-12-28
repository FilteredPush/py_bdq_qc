"""SingleRecord Measures that count the Responses of the other Tests run on one record.

The ActedUpon term of each Measure is the set of Responses of the Tests of one
type run on the same record in one run: ``bdqval:AllValidationTestsRunOnSingleRecord``
or ``bdqval:AllAmendmentTestsRunOnSingleRecord``. Here that set is a sequence
of :class:`SourcedResponse`, one per distinct Test, identified by Test GUID;
Responses are never read from arbitrary strings, and a bare ``DQResponse``
cannot say which Test produced it, so it is rejected. A Test of the counted
type that was not run on the record is simply absent. No Tests run (``None``
or an empty sequence) counts 0.

A collection that breaks this contract (not a sequence, an entry that is not a
``SourcedResponse``, a GUID that is not a SingleRecord Test of the counted
type, a GUID given twice, a Response whose status or result does not fit its
Test type) is a caller error and raises ``ResponseCollectionError``, never a
count. ``NOT_RUN`` Responses are accepted and not counted, as in Java, where
they are skipped with null entries (Python rejects null entries).
"""

from collections.abc import Callable, Iterable, Sequence
from typing import Annotated, Any

from bdq_qc.ffdq import (
    ActedUpon,
    ComplianceValue,
    DQResponse,
    ResponseCollectionError,
    ResultState,
    SourcedResponse,
    measure,
    standard_tests,
)

_VERSION = "https://rs.tdwg.org/bdqtest/terms/version/{guid}-2026-12-16"
_PREREQUISITES = (
    ResultState.INTERNAL_PREREQUISITES_NOT_MET,
    ResultState.EXTERNAL_PREREQUISITES_NOT_MET,
)
_SOURCES = {
    kind: frozenset(
        test.guid
        for test in standard_tests()
        if test.kind == kind and test.resource_type == "SingleRecord"
    )
    for kind in ("Validation", "Amendment")
}


def _check_result(kind: str, index: int, response: DQResponse[Any]) -> None:
    status, result = response.status, response.result
    if not isinstance(status, ResultState):
        raise ResponseCollectionError(f"Response {index} has a malformed status")
    if kind == "Validation":
        if status is ResultState.RUN_HAS_RESULT:
            if not isinstance(result, ComplianceValue):
                raise ResponseCollectionError(
                    f"Response {index} with RUN_HAS_RESULT needs a ComplianceValue result"
                )
            return
        allowed: tuple[ResultState, ...] = _PREREQUISITES
    else:
        if status in (ResultState.AMENDED, ResultState.FILLED_IN):
            if not (
                isinstance(result, dict)
                and all(isinstance(k, str) and isinstance(v, str) for k, v in result.items())
            ):
                raise ResponseCollectionError(
                    f"Response {index} with {status.value} needs a dict of term to string value"
                )
            return
        allowed = (ResultState.NOT_AMENDED, *_PREREQUISITES)
    if status is ResultState.NOT_RUN or status in allowed:
        if result is not None:
            raise ResponseCollectionError(
                f"Response {index} with status {status.value} must have a null result"
            )
        return
    raise ResponseCollectionError(
        f"Response {index} status {status.value} is not an {kind} Response status"
    )


def counted_responses(
    responses: Iterable[SourcedResponse] | None, kind: str
) -> list[DQResponse[Any]]:
    """Validate the Responses of the Tests of one kind and return those that were run."""
    if responses is None:
        return []
    if isinstance(responses, (str, bytes, dict)) or not isinstance(responses, Iterable):
        raise ResponseCollectionError("Responses must be a sequence of SourcedResponse")
    seen: set[str] = set()
    run: list[DQResponse[Any]] = []
    for index, item in enumerate(responses):
        if not isinstance(item, SourcedResponse):
            raise ResponseCollectionError(f"Response {index} is not a SourcedResponse")
        guid = item.test_guid.lower() if isinstance(item.test_guid, str) else None
        if guid not in _SOURCES[kind]:
            raise ResponseCollectionError(
                f"Response {index} comes from {item.test_guid!r}, which is not a "
                f"SingleRecord {kind} Test of the standard"
            )
        if guid in seen:
            raise ResponseCollectionError(
                f"Test {guid} given more than once; one Response per distinct Test"
            )
        seen.add(guid)
        if not isinstance(item.response, DQResponse):
            raise ResponseCollectionError(f"Response {index} envelope has no DQResponse")
        _check_result(kind, index, item.response)
        if item.response.status is not ResultState.NOT_RUN:
            run.append(item.response)
    return run


def _count(
    responses: Iterable[SourcedResponse] | None,
    kind: str,
    matches: Callable[[DQResponse[Any]], bool],
    describe: str,
) -> DQResponse[int]:
    run = counted_responses(responses, kind)
    count = sum(matches(response) for response in run)
    return DQResponse(
        ResultState.RUN_HAS_RESULT,
        count,
        f"{count} of {len(run)} Tests run on the record had {describe}.",
    )


@measure(
    label="MEASURE_VALIDATIONTESTS_COMPLIANT",
    guid="45fb49eb-4a1b-4b49-876f-15d5034dfc73",
    version=_VERSION.format(guid="45fb49eb-4a1b-4b49-876f-15d5034dfc73"),
    specification="RUN_HAS_RESULT with the result being the number of distinct VALIDATION "
    "Tests run on the record that have Response.result=COMPLIANT.",
)
def measure_validationtests_compliant(
    responses: Annotated[
        Sequence[SourcedResponse] | None, ActedUpon("bdqval:AllValidationTestsRunOnSingleRecord")
    ],
) -> DQResponse[int]:
    return _count(
        responses,
        "Validation",
        lambda r: r.result is ComplianceValue.COMPLIANT,
        "Response.result=COMPLIANT",
    )


@measure(
    label="MEASURE_VALIDATIONTESTS_NOTCOMPLIANT",
    guid="453844ae-9df4-439f-8e24-c52498eca84a",
    version=_VERSION.format(guid="453844ae-9df4-439f-8e24-c52498eca84a"),
    specification="RUN_HAS_RESULT with the result being the number of distinct VALIDATION "
    "Tests run on the record that have Response.result=NOT_COMPLIANT.",
)
def measure_validationtests_notcompliant(
    responses: Annotated[
        Sequence[SourcedResponse] | None, ActedUpon("bdqval:AllValidationTestsRunOnSingleRecord")
    ],
) -> DQResponse[int]:
    return _count(
        responses,
        "Validation",
        lambda r: r.result is ComplianceValue.NOT_COMPLIANT,
        "Response.result=NOT_COMPLIANT",
    )


@measure(
    label="MEASURE_VALIDATIONTESTS_PREREQUISITESNOTMET",
    guid="49a94636-a562-4e6b-803c-665c80628a3d",
    version=_VERSION.format(guid="49a94636-a562-4e6b-803c-665c80628a3d"),
    specification="RUN_HAS_RESULT with the result being the number of distinct VALIDATION "
    "Tests run on the record that have Response.status=INTERNAL_PREREQUISITES_NOT_MET or "
    "Response.status=EXTERNAL_PREREQUISITES_NOT_MET.",
)
def measure_validationtests_prerequisitesnotmet(
    responses: Annotated[
        Sequence[SourcedResponse] | None, ActedUpon("bdqval:AllValidationTestsRunOnSingleRecord")
    ],
) -> DQResponse[int]:
    return _count(
        responses,
        "Validation",
        lambda r: r.status in _PREREQUISITES,
        "Response.status=INTERNAL_PREREQUISITES_NOT_MET or EXTERNAL_PREREQUISITES_NOT_MET",
    )


@measure(
    label="MEASURE_AMENDMENTS_PROPOSED",
    guid="03049fe5-a575-404f-b564-ae63f5a1cf8b",
    version=_VERSION.format(guid="03049fe5-a575-404f-b564-ae63f5a1cf8b"),
    specification="RUN_HAS_RESULT with the result being the number of distinct AMENDMENT "
    "Tests run on the record that have Response.status=AMENDED or "
    "Response.status=FILLED_IN.",
)
def measure_amendments_proposed(
    responses: Annotated[
        Sequence[SourcedResponse] | None, ActedUpon("bdqval:AllAmendmentTestsRunOnSingleRecord")
    ],
) -> DQResponse[int]:
    return _count(
        responses,
        "Amendment",
        lambda r: r.status in (ResultState.AMENDED, ResultState.FILLED_IN),
        "Response.status=AMENDED or FILLED_IN",
    )
