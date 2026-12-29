"""Step 18: generic MultiRecord algorithms and all 144 real registrations."""

import csv
import inspect
import random
from collections import Counter
from collections.abc import Sequence
from pathlib import Path
from typing import get_type_hints

import pytest
from rdflib import Graph

from bdq_qc.ffdq import (
    CompletenessValue,
    ComplianceValue,
    DQResponse,
    IssueValue,
    Registry,
    ResponseCollectionError,
    ResultState,
    SourcedResponse,
    discover,
    multirecord_measures,
    standard_tests,
)
from bdq_qc.generator import read_tests

ROOT = Path(__file__).resolve().parent.parent
BDQ = ROOT.parent / "bdq"
needs_baseline = pytest.mark.skipif(
    not (BDQ / "tg2/_review/dist/bdqtest.ttl").exists(), reason="no tdwg/bdq checkout"
)
ROWS = multirecord_measures()
STRICT = next(row for row in ROWS if row.rule == "complete_if_all_compliant")
INTERNAL = next(
    row for row in ROWS if row.rule == "complete_if_all_compliant_or_internal_prerequisites_not_met"
)
COUNT = next(row for row in ROWS if row.rule == "count_compliant")
RULES = (STRICT, INTERNAL, COUNT)


def compliant() -> DQResponse[ComplianceValue]:
    return DQResponse(ResultState.RUN_HAS_RESULT, ComplianceValue.COMPLIANT, "fixture")


def not_compliant() -> DQResponse[ComplianceValue]:
    return DQResponse(ResultState.RUN_HAS_RESULT, ComplianceValue.NOT_COMPLIANT, "fixture")


def internal() -> DQResponse[ComplianceValue]:
    return DQResponse(ResultState.INTERNAL_PREREQUISITES_NOT_MET, None, "fixture")


def external() -> DQResponse[ComplianceValue]:
    return DQResponse(ResultState.EXTERNAL_PREREQUISITES_NOT_MET, None, "fixture")


def sourced(
    row,
    record_id: str | None,
    response: DQResponse[ComplianceValue] | None = None,
) -> SourcedResponse:
    return SourcedResponse(row.aggregated_guid, response or compliant(), record_id)


@pytest.fixture(scope="module")
def registry() -> Registry:
    return discover()


@pytest.mark.parametrize("row", RULES, ids=lambda row: row.rule)
def test_empty_collection_has_explicit_semantics(registry: Registry, row) -> None:
    response = registry.run_measure(row.label, [])
    assert response.status is ResultState.RUN_HAS_RESULT
    if row.return_type == "int":
        assert response.result == 0 and type(response.result) is int
    else:
        # The Specifications are universal statements: vacuous truth is intentional.
        assert response.result is CompletenessValue.COMPLETE


@pytest.mark.parametrize("row", RULES, ids=lambda row: row.rule)
def test_all_compliant(registry: Registry, row) -> None:
    response = registry.run_measure(row.label, [compliant(), compliant(), compliant()])
    expected = 3 if row.return_type == "int" else CompletenessValue.COMPLETE
    assert response.result == expected


@pytest.mark.parametrize("row", RULES, ids=lambda row: row.rule)
def test_mixed_compliance(registry: Registry, row) -> None:
    responses = [compliant(), not_compliant(), compliant()]
    response = registry.run_measure(row.label, responses)
    expected = 2 if row.return_type == "int" else CompletenessValue.NOT_COMPLETE
    assert response.result == expected


@pytest.mark.parametrize("row", RULES, ids=lambda row: row.rule)
@pytest.mark.parametrize(
    ("responses", "strict_result", "internal_result", "count"),
    [
        ([compliant(), internal()], CompletenessValue.NOT_COMPLETE, CompletenessValue.COMPLETE, 1),
        (
            [compliant(), external()],
            CompletenessValue.NOT_COMPLETE,
            CompletenessValue.NOT_COMPLETE,
            1,
        ),
        (
            [internal(), external()],
            CompletenessValue.NOT_COMPLETE,
            CompletenessValue.NOT_COMPLETE,
            0,
        ),
        (
            [internal(), internal()],
            CompletenessValue.NOT_COMPLETE,
            CompletenessValue.COMPLETE,
            0,
        ),
    ],
)
def test_internal_and_external_prerequisites(
    registry: Registry,
    row,
    responses: list[DQResponse[ComplianceValue]],
    strict_result: CompletenessValue,
    internal_result: CompletenessValue,
    count: int,
) -> None:
    expected = {
        STRICT.rule: strict_result,
        INTERNAL.rule: internal_result,
        COUNT.rule: count,
    }[row.rule]
    assert registry.run_measure(row.label, responses).result == expected


@pytest.mark.parametrize("row", RULES, ids=lambda row: row.rule)
def test_shuffled_iteration_order_does_not_change_result(registry: Registry, row) -> None:
    responses = [compliant(), not_compliant(), internal(), external()]
    expected = registry.run_measure(row.label, responses)
    shuffled = list(responses)
    for seed in range(10):
        random.Random(seed).shuffle(shuffled)
        assert registry.run_measure(row.label, shuffled) == expected
        assert registry.run_measure(row.label, reversed(shuffled)) == expected


@pytest.mark.parametrize(
    "responses",
    [
        [compliant(), internal()],
        [internal(), compliant(), internal()],
        [internal()],
    ],
)
def test_internal_rule_accepts_every_allowed_order(
    registry: Registry, responses: list[DQResponse[ComplianceValue]]
) -> None:
    expected = registry.run_measure(INTERNAL.label, responses)
    assert expected.result is CompletenessValue.COMPLETE
    assert registry.run_measure(INTERNAL.label, reversed(responses)) == expected


def test_every_registered_measure_executes_the_empty_rule(registry: Registry) -> None:
    for row in ROWS:
        result = registry.run_measure(row.guid, []).result
        assert result == (0 if row.return_type == "int" else CompletenessValue.COMPLETE)


def test_duplicate_record_identity_is_rejected_for_every_rule(
    registry: Registry,
) -> None:
    for row in RULES:
        responses = [sourced(row, "record-1"), sourced(row, "record-1", not_compliant())]
        with pytest.raises(ResponseCollectionError, match="Duplicate response for record"):
            registry.run_measure(row.label, responses)


def test_distinct_record_identities_and_unidentified_responses(registry: Registry) -> None:
    identified = [sourced(COUNT, "a"), sourced(COUNT, "b", not_compliant())]
    assert registry.run_measure(COUNT.label, identified).result == 1
    assert registry.run_measure(COUNT.label, reversed(identified)).result == 1

    # Bare Responses and envelopes without identities cannot be deduplicated.
    assert registry.run_measure(COUNT.label, [compliant(), compliant()]).result == 2
    unidentified = [sourced(COUNT, None), sourced(COUNT, None)]
    assert registry.run_measure(COUNT.label, unidentified).result == 2


@pytest.mark.parametrize("row", RULES, ids=lambda row: row.rule)
def test_explicit_source_association_is_validated(registry: Registry, row) -> None:
    other = next(
        candidate for candidate in ROWS if candidate.aggregated_guid != row.aggregated_guid
    )
    with pytest.raises(ResponseCollectionError, match="this Measure aggregates"):
        registry.run_measure(row.label, [sourced(other, "a")])
    with pytest.raises(ResponseCollectionError, match="this Measure aggregates"):
        registry.lookup(row.label)([sourced(other, "a")])


@pytest.mark.parametrize("row", RULES, ids=lambda row: row.rule)
@pytest.mark.parametrize("resource_type", ["SingleRecord", "MultiRecord"])
def test_wrong_source_test_kind_or_resource_type_is_rejected(
    registry: Registry, row, resource_type: str
) -> None:
    if resource_type == "SingleRecord":
        wrong = next(test for test in standard_tests() if test.kind == "Amendment")
    else:
        wrong = next(test for test in standard_tests() if test.resource_type == "MultiRecord")
    envelope = SourcedResponse(wrong.guid, compliant(), "record-1")
    with pytest.raises(ResponseCollectionError, match="this Measure aggregates"):
        registry.run_measure(row.label, [envelope])


@pytest.mark.parametrize("row", RULES, ids=lambda row: row.rule)
def test_unknown_source_guid_is_rejected(registry: Registry, row) -> None:
    envelope = SourcedResponse("00000000-0000-0000-0000-000000000000", compliant())
    with pytest.raises(ResponseCollectionError, match="this Measure aggregates"):
        registry.run_measure(row.label, [envelope])


@pytest.mark.parametrize("row", RULES, ids=lambda row: row.rule)
def test_invalid_mixed_collection_forms_are_rejected(registry: Registry, row) -> None:
    with pytest.raises(ResponseCollectionError, match="Cannot mix"):
        registry.run_measure(row.label, [compliant(), sourced(row, "a")])
    with pytest.raises(ResponseCollectionError, match="Cannot mix"):
        registry.run_measure(row.label, [sourced(row, "a"), compliant()])


@pytest.mark.parametrize("row", RULES, ids=lambda row: row.rule)
@pytest.mark.parametrize(
    "responses",
    [
        None,
        "COMPLIANT",
        [None],
        ["COMPLIANT"],
        [DQResponse("RUN_HAS_RESULT", ComplianceValue.COMPLIANT)],
        [DQResponse(ResultState.RUN_HAS_RESULT, "COMPLIANT")],
        [DQResponse(ResultState.RUN_HAS_RESULT, None)],
        [DQResponse(ResultState.RUN_HAS_RESULT, IssueValue.NOT_ISSUE, "fixture")],
        [
            DQResponse(
                ResultState.INTERNAL_PREREQUISITES_NOT_MET, ComplianceValue.COMPLIANT, "fixture"
            )
        ],
        [
            DQResponse(
                ResultState.EXTERNAL_PREREQUISITES_NOT_MET, ComplianceValue.COMPLIANT, "fixture"
            )
        ],
        [DQResponse(ResultState.AMENDED, {"dwc:year": "2020"}, "fixture")],
    ],
)
def test_null_and_malformed_responses_are_caller_errors(registry: Registry, row, responses) -> None:
    with pytest.raises(ResponseCollectionError):
        registry.run_measure(row.label, responses)


@pytest.mark.parametrize("row", RULES, ids=lambda row: row.rule)
@pytest.mark.parametrize("malformed", [None, "COMPLIANT"])
def test_null_and_malformed_envelopes_are_caller_errors(registry: Registry, row, malformed) -> None:
    with pytest.raises(ResponseCollectionError):
        registry.run_measure(row.label, [SourcedResponse(row.aggregated_guid, malformed)])
    with pytest.raises(ResponseCollectionError, match="record identity"):
        registry.run_measure(row.label, [SourcedResponse(row.aggregated_guid, compliant(), 1)])


def test_execution_facade_rejects_the_wrong_resource_type(registry: Registry) -> None:
    with pytest.raises(TypeError, match="not a MultiRecord Measure"):
        registry.run_measure("VALIDATION_BASISOFRECORD_NOTEMPTY", [])
    with pytest.raises(TypeError, match="takes Responses"):
        registry.run_test(COUNT.label, {})


def test_discovery_exposes_all_real_registrations_and_public_metadata(
    registry: Registry,
) -> None:
    standard = {test.guid: test for test in standard_tests()}
    assert len(registry) == 254
    assert len(registry.unimplemented()) == 0
    assert Counter(row.rule for row in ROWS) == {
        "complete_if_all_compliant": 44,
        "complete_if_all_compliant_or_internal_prerequisites_not_met": 28,
        "count_compliant": 72,
    }
    for row in ROWS:
        function = registry.lookup(row.label)
        assert registry.lookup(row.guid) is function
        assert registry.lookup(row.version) is function
        info = registry.info(row.label)
        assert info.kind == "Measure"
        assert info.resource_type == "MultiRecord"
        assert (info.label, info.guid, info.version) == (row.label, row.guid, row.version)
        assert info.specification == row.specification
        assert [(a.role, a.term, a.aggregates, a.required) for a in info.arguments] == [
            (
                "ActedUpon",
                "bdqval:AggregatedTestResponseOutcomes",
                row.aggregated_guid,
                True,
            )
        ]
        source = standard[row.aggregated_guid]
        assert source.kind == "Validation" and source.resource_type == "SingleRecord"
        assert source.label == row.aggregated_label

        hints = get_type_hints(function)
        assert hints["outcomes"] == Sequence[DQResponse[ComplianceValue]]
        expected_return = DQResponse[int if row.return_type == "int" else CompletenessValue]
        assert inspect.signature(function).return_annotation == expected_return


def test_one_qa_and_one_qc_measure_per_source_validation() -> None:
    pairs: dict[str, set[str]] = {}
    for row in ROWS:
        pairs.setdefault(row.aggregated_guid, set()).add(row.return_type)
    assert len(pairs) == 72
    assert {frozenset(kinds) for kinds in pairs.values()} == {
        frozenset({"int", "CompletenessValue"})
    }


@needs_baseline
def test_all_registrations_reconcile_with_pinned_rdf(registry: Registry) -> None:
    graph = Graph()
    graph.parse(str(BDQ / "tg2/_review/dist/bdqtest.ttl"))
    rdf = {test["guid"]: test for test in read_tests(graph, "MultiRecord")}
    assert len(rdf) == 144
    for row in ROWS:
        source = rdf[row.guid]
        info = registry.info(row.guid)
        assert source["label"] == info.label == row.label
        assert source["version"] == info.version == row.version
        assert source["specification"] == info.specification == row.specification
        assert source["returns"] == f"DQResponse[{row.return_type}]"
        assert source["arguments"][0]["type"] == "Sequence[DQResponse[ComplianceValue]]"
        assert source["arguments"][0]["aggregates"] == row.aggregated_guid


def test_coverage_manifest_marks_step_18_implemented() -> None:
    path = ROOT / "tests/manifests/test_coverage.csv"
    with path.open(newline="", encoding="utf-8") as handle:
        rows = [row for row in csv.DictReader(handle) if row["plan_step"] == "18"]
    assert len(rows) == 144
    assert {row["status"] for row in rows} == {"implemented"}
    assert {row["python_module"] for row in rows} == {"bdq_qc.multirecord"}


def test_empty_set_question_is_in_the_local_discrepancy_ledger() -> None:
    path = ROOT / "tests/manifests/discrepancy_ledger.csv"
    with path.open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    row = next(row for row in rows if row["dataID"] == "empty-set")
    assert row["status"] == "open"
    assert "vacuous" in row["cause"]
    assert "TG2" in row["decision"]
