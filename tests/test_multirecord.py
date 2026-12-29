"""Step 1d: MultiRecord metadata, typed Response inputs, and the registration table."""

from collections import Counter
from collections.abc import Sequence
from pathlib import Path
from typing import Annotated

import pytest
from rdflib import Graph

from bdq_qc.ffdq import (
    ActedUpon,
    CompletenessValue,
    ComplianceValue,
    DQResponse,
    Registry,
    ResultState,
    measure,
    multirecord_measures,
    standard_tests,
    validation,
)
from bdq_qc.generator import generate, read_tests

ROOT = Path(__file__).resolve().parent.parent
BDQ = ROOT.parent / "bdq"
needs_baseline = pytest.mark.skipif(
    not (BDQ / "tg2/_review/dist/bdqtest.ttl").exists(), reason="no tdwg/bdq checkout"
)

SOURCE_GUID = "11111111-0000-4000-8000-000000000001"
MEASURE_GUID = "11111111-0000-4000-8000-000000000002"


def _registry() -> Registry:
    @validation(
        label="VALIDATION_X_NOTEMPTY",
        guid=SOURCE_GUID,
        version=f"https://example.org/v/{SOURCE_GUID}-2026-12-28",
        specification="COMPLIANT if dwc:x is not EMPTY.",
    )
    def validation_x_notempty(
        x: Annotated[str | None, ActedUpon("dwc:recordedBy")],
    ) -> DQResponse[ComplianceValue]:
        raise NotImplementedError

    @measure(
        label="MULTIRECORD_MEASURE_QA_X_NOTEMPTY",
        guid=MEASURE_GUID,
        version=f"https://example.org/v/{MEASURE_GUID}-2026-12-28",
        specification="COMPLETE if every VALIDATION_X_NOTEMPTY in the MultiRecord has "
        "Response.result=COMPLIANT; otherwise NOT_COMPLETE.",
        resource_type="MultiRecord",
    )
    def multirecord_measure_qa_x_notempty(
        outcomes: Annotated[
            Sequence[DQResponse[ComplianceValue]],
            ActedUpon("bdqval:AggregatedTestResponseOutcomes", aggregates=SOURCE_GUID),
        ],
    ) -> DQResponse[CompletenessValue]:
        if all(r.result == ComplianceValue.COMPLIANT for r in outcomes):
            return DQResponse(ResultState.RUN_HAS_RESULT, CompletenessValue.COMPLETE, "fixture")
        return DQResponse(ResultState.RUN_HAS_RESULT, CompletenessValue.NOT_COMPLETE, "fixture")

    registry = Registry()
    registry.register(validation_x_notempty)
    registry.register(multirecord_measure_qa_x_notempty)
    return registry


def test_info_exposes_aggregated_test():
    info = _registry().info("MULTIRECORD_MEASURE_QA_X_NOTEMPTY")
    assert info.resource_type == "MultiRecord"
    assert [(a.term, a.aggregates) for a in info.arguments] == [
        ("bdqval:AggregatedTestResponseOutcomes", SOURCE_GUID)
    ]


def test_aggregation_is_rejected_on_single_record_tests():
    @validation(
        label="VALIDATION_BAD",
        guid="11111111-0000-4000-8000-000000000003",
        version="https://example.org/v/bad",
        specification="x",
    )
    def validation_bad(a: Annotated[str | None, ActedUpon("dwc:a", aggregates=SOURCE_GUID)]):
        raise NotImplementedError

    with pytest.raises(ValueError, match="only a MultiRecord"):
        Registry().register(validation_bad)


def test_rdf_round_trip_preserves_aggregates_and_types(tmp_path):
    graph = _registry().to_rdf()
    tests = {t["label"]: t for t in read_tests(graph, "MultiRecord")}
    test = tests["MULTIRECORD_MEASURE_QA_X_NOTEMPTY"]
    assert test["returns"] == "DQResponse[CompletenessValue]"
    argument = test["arguments"][0]
    assert argument["aggregates"] == SOURCE_GUID
    assert argument["type"] == "Sequence[DQResponse[ComplianceValue]]"

    ttl = tmp_path / "tests.ttl"
    graph.serialize(ttl, format="turtle")
    stubs = tmp_path / "stubs.py"
    generate(ttl, stubs, "MultiRecord")
    namespace: dict = {}
    exec(compile(stubs.read_text(), str(stubs), "exec"), namespace)
    info = namespace["registry"].info("MULTIRECORD_MEASURE_QA_X_NOTEMPTY")
    assert info.arguments[0].aggregates == SOURCE_GUID
    with pytest.raises(NotImplementedError):
        namespace["registry"].lookup("MULTIRECORD_MEASURE_QA_X_NOTEMPTY")([])


def test_measure_function_runs_on_typed_responses():
    function = _registry().lookup("MULTIRECORD_MEASURE_QA_X_NOTEMPTY")
    ok = DQResponse(ResultState.RUN_HAS_RESULT, ComplianceValue.COMPLIANT, "fixture")
    bad = DQResponse(ResultState.RUN_HAS_RESULT, ComplianceValue.NOT_COMPLIANT, "fixture")
    assert function([ok, ok]).result is CompletenessValue.COMPLETE
    assert function([ok, bad]).result is CompletenessValue.NOT_COMPLETE


def test_registration_table_matches_the_standard():
    rows = multirecord_measures()
    assert len(rows) == 144
    assert Counter(r.rule for r in rows) == {
        "count_compliant": 72,
        "complete_if_all_compliant": 44,
        "complete_if_all_compliant_or_internal_prerequisites_not_met": 28,
    }
    standard = {t.guid: t for t in standard_tests()}
    for row in rows:
        assert standard[row.guid].resource_type == "MultiRecord"
        assert standard[row.guid].label == row.label
        assert standard[row.guid].version == row.version
        source = standard[row.aggregated_guid]
        assert source.label == row.aggregated_label
        assert source.resource_type == "SingleRecord"
        assert source.kind == row.aggregated_kind.capitalize()
    assert len({r.aggregated_guid for r in rows}) == 72
    assert Counter(r.return_type for r in rows) == {"int": 72, "CompletenessValue": 72}


@needs_baseline
def test_registration_table_is_current_with_the_pinned_baseline():
    import sys

    sys.path.insert(0, str(ROOT / "tools"))
    from build_multirecord_table import build, render

    assert render(build(BDQ)) == (ROOT / "src/bdq_qc/data/multirecord_measures.csv").read_text(
        encoding="utf-8"
    )


@needs_baseline
def test_stubs_for_all_multirecord_measures_from_the_baseline():
    graph = Graph()
    graph.parse(str(BDQ / "tg2/_review/dist/bdqtest.ttl"))
    tests = read_tests(graph, "MultiRecord")
    assert len(tests) == 144
    assert {t["arguments"][0]["aggregates"] is not None for t in tests} == {True}
