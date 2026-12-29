import importlib.util
import inspect
from typing import Annotated

import pytest

from bdq_qc.ffdq import (
    ActedUpon,
    AmendmentValue,
    ComplianceValue,
    Consulted,
    DQResponse,
    Parameter,
    Registry,
    ResultState,
    amendment,
    discover,
    measure,
    validation,
)
from bdq_qc.ffdq.registry import arguments
from bdq_qc.generator import generate
from bdq_qc.runner import bind, run_row


@validation(
    label="VALIDATION_EXAMPLE",
    guid="123",
    version="https://example.org/v1",
    specification="An example specification",
)
def example(
    value: Annotated[str | None, ActedUpon("dwc:eventDate")],
    other: Annotated[str | None, Consulted("dwc:year")] = None,
    source: Annotated[str | None, Parameter("bdqval:sourceAuthority")] = "default",
):
    return DQResponse(
        ResultState.RUN_HAS_RESULT,
        ComplianceValue.COMPLIANT if value == source else ComplianceValue.NOT_COMPLIANT,
        "fixture",
    )


def test_registry_discovery_and_duplicates(monkeypatch):
    class EntryPoint:
        def load(self):
            return Registry([example])

    monkeypatch.setattr("bdq_qc.ffdq.registry.entry_points", lambda **kwargs: [EntryPoint()])
    assert discover()["VALIDATION_EXAMPLE"].__wrapped__ is example
    with pytest.raises(ValueError, match="Duplicate"):
        Registry([example, example])


TESTS_TTL = """\
@prefix bdqffdq: <https://rs.tdwg.org/bdqffdq/terms/> .
@prefix bdqtest: <https://rs.tdwg.org/bdqtest/terms/> .
@prefix bdqval: <https://rs.tdwg.org/bdqval/terms/> .
@prefix dcterms: <http://purl.org/dc/terms/> .
@prefix dwc: <http://rs.tdwg.org/dwc/terms/> .
@prefix owl: <http://www.w3.org/2002/07/owl#> .
@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
@prefix ex: <https://example.org/> .

bdqtest:aaa a bdqffdq:Validation ;
    rdfs:label "VALIDATION_DEPTH_INRANGE" ;
    owl:sameAs <urn:uuid:aaa> ;
    dcterms:hasVersion <https://rs.tdwg.org/bdqtest/terms/version/aaa-2023-09-18>,
        <https://rs.tdwg.org/bdqtest/terms/version/aaa-2026-11-21> ;
    bdqffdq:hasResourceType bdqffdq:SingleRecord ;
    bdqffdq:hasActedUponInformationElement ex:ie1 ;
    bdqffdq:hasConsultedInformationElement ex:ie2 .
ex:ie1 bdqffdq:composedOf dwc:minimumDepthInMeters, dwc:maximumDepthInMeters .
ex:ie2 bdqffdq:composedOf dwc:country .
ex:m1 bdqffdq:forValidation bdqtest:aaa ; bdqffdq:hasSpecification ex:s1 .
ex:s1 bdqffdq:hasExpectedResponse 'A "quoted" specification\\nwith a newline' ;
    bdqffdq:hasArgument ex:a1, ex:a2 .
ex:a1 bdqffdq:hasParameter bdqval:maximumValidDepthInMeters ;
    bdqffdq:hasArgumentValue "11000" .
ex:a2 bdqffdq:hasParameter bdqval:sourceAuthority .

bdqtest:bbb a bdqffdq:Amendment ;
    rdfs:label "AMENDMENT_EXAMPLE" ;
    dcterms:hasVersion <https://rs.tdwg.org/bdqtest/terms/version/bbb-2026-11-21> ;
    bdqffdq:hasResourceType bdqffdq:SingleRecord ;
    bdqffdq:hasActedUponInformationElement ex:ie3 .
ex:ie3 bdqffdq:composedOf dwc:eventDate .
ex:m2 bdqffdq:forAmendment bdqtest:bbb ; bdqffdq:hasSpecification ex:s2 .
ex:s2 bdqffdq:hasExpectedResponse "amend" .

bdqtest:ccc a bdqffdq:Measure ;
    rdfs:label "MULTIRECORD_MEASURE_EXAMPLE" ;
    dcterms:hasVersion <https://rs.tdwg.org/bdqtest/terms/version/ccc-2026-11-21> ;
    bdqffdq:hasResourceType bdqffdq:MultiRecord .
ex:m3 bdqffdq:forMeasure bdqtest:ccc ; bdqffdq:hasSpecification ex:s2 .
"""


def _load_generated(tmp_path, resource_type="SingleRecord"):
    source, output = tmp_path / "tests.ttl", tmp_path / "generated.py"
    source.write_text(TESTS_TTL, encoding="utf-8")
    generate([source], output, resource_type)
    spec = importlib.util.spec_from_file_location("generated", output)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_generation_from_rdf(tmp_path):
    module = _load_generated(tmp_path)
    function = module.validation_depth_inrange
    assert module.registry["VALIDATION_DEPTH_INRANGE"] is function
    assert "MULTIRECORD_MEASURE_EXAMPLE" not in module.registry
    metadata = function.bdq_metadata
    assert metadata.guid == "aaa"
    assert metadata.version.endswith("aaa-2026-11-21")
    assert metadata.specification == 'A "quoted" specification\nwith a newline'
    assert [(a.__class__.__name__, a.term) for _, a in arguments(function)] == [
        ("ActedUpon", "dwc:maximumDepthInMeters"),
        ("ActedUpon", "dwc:minimumDepthInMeters"),
        ("Consulted", "dwc:country"),
        ("Parameter", "bdqval:maximumValidDepthInMeters"),
        ("Parameter", "bdqval:sourceAuthority"),
    ]
    with pytest.raises(NotImplementedError):
        function("1", "0", "AU")
    # Inputs are required strings; parameters default to the BDQ default or None.
    with pytest.raises(TypeError):
        function()
    defaults = inspect.signature(function).parameters
    assert defaults["maximum_valid_depth_in_meters"].default == "11000"
    assert defaults["source_authority"].default is None
    assert "dwc:eventDate" in [a.term for _, a in arguments(module.amendment_example)]
    assert (
        inspect.signature(module.amendment_example).return_annotation == DQResponse[AmendmentValue]
    )


def test_generation_can_include_all_resource_types(tmp_path):
    module = _load_generated(tmp_path, None)
    assert "MULTIRECORD_MEASURE_EXAMPLE" in module.registry


def test_generation_rejects_empty_input(tmp_path):
    source = tmp_path / "empty.ttl"
    source.write_text("", encoding="utf-8")
    with pytest.raises(ValueError, match="No tests"):
        generate([source], tmp_path / "out.py")


@validation(label="VALIDATION_BOUND", guid="1", version="https://example.org/v1", specification="s")
def bound(
    value: Annotated[str | None, ActedUpon("dwc:eventDate")],
    source: Annotated[str | None, Parameter("bdqval:sourceAuthority")] = "default",
):
    return DQResponse(
        ResultState.RUN_HAS_RESULT,
        ComplianceValue.COMPLIANT
        if (value, source) == ("x", "default")
        else ComplianceValue.NOT_COMPLIANT,
        "fixture",
    )


@amendment(label="AMENDMENT_BOUND", guid="2", version="https://example.org/v2", specification="s")
def amended(value: Annotated[str | None, ActedUpon("dwc:eventDate")]):
    changes = {"dwc:month": "1", "dwc:year": "2020", "dwc:day": "2"}
    return DQResponse(ResultState.AMENDED, changes, "fixture")


@measure(label="MEASURE_BOUND", guid="3", version="https://example.org/v3", specification="s")
def measured(value: Annotated[str | None, ActedUpon("dwc:eventDate")]):
    return DQResponse(ResultState.RUN_HAS_RESULT, 86400.0, "fixture")


def test_binding_keeps_strings_and_defaults():
    kwargs, missing = bind(bound, {"dwc:eventDate": "x", "bdqval:sourceAuthority": " "})
    assert kwargs == {"value": "x"} and missing == []
    assert bind(bound, {"dwc:eventDate": "", "bdq:sourceAuthority": "Other"})[0] == {
        "value": None,
        "source": "Other",
    }
    # Sentinel-looking strings are ordinary NotEmpty values; real NULs are kept.
    assert bind(bound, {"dwc:eventDate": "[null]"})[0] == {"value": "[null]"}
    assert bind(bound, {"dwc:eventDate": " \x00"})[0] == {"value": " \x00"}
    assert bind(bound, {})[1] == ["dwc:eventDate"]


def test_row_missing_required_column_is_an_error():
    row = {"Label": "VALIDATION_BOUND", "Response.status": "", "Response.result": ""}
    assert run_row(row, Registry([bound]))["outcome"] == "error"


def test_amendment_result_compares_json_without_key_order():
    registry = Registry([amended])
    row = {
        "Label": "AMENDMENT_BOUND",
        "dwc:eventDate": "",
        "Response.status": "AMENDED",
        "Response.result": '{"dwc:year":"2020","dwc:day":"2","dwc:month":"1"}',
    }
    assert run_row(row, registry)["outcome"] == "pass"
    assert run_row({**row, "Response.result": '{"dwc:year":"2021"}'}, registry)["outcome"] == "fail"
    assert run_row({**row, "Response.result": "not json"}, registry)["outcome"] == "fail"
    assert run_row({**row, "Response.status": "FILLED_IN"}, registry)["outcome"] == "fail"


def test_measure_number_compares_by_value():
    row = {
        "Label": "MEASURE_BOUND",
        "dwc:eventDate": "",
        "Response.status": "RUN_HAS_RESULT",
        "Response.result": "86400",
    }
    assert run_row(row, Registry([measured]))["outcome"] == "pass"


@pytest.mark.parametrize(
    ("value", "expected", "outcome"),
    [
        ("default", "COMPLIANT", "pass"),
        ("other", "COMPLIANT", "fail"),
        ("other", "NOT_COMPLIANT", "pass"),
    ],
)
def test_validation_row(value, expected, outcome):
    row = {
        "Label": "VALIDATION_EXAMPLE",
        "dwc:eventDate": value,
        "Response.status": "RUN_HAS_RESULT",
        "Response.result": expected,
    }
    assert run_row(row, Registry([example]))["outcome"] == outcome


def test_unsupported_and_invalid_rows():
    row = {"Label": "UNKNOWN", "Response.status": "", "Response.result": ""}
    assert run_row(row, Registry())["outcome"] == "unsupported"
    with pytest.raises(ValueError, match="require"):
        run_row({"Label": "UNKNOWN"}, Registry())


# --- Registry API and validation -------------------------------------------------------------


def test_registry_public_api():
    registry = Registry([example])
    assert len(registry) == 1
    assert "VALIDATION_EXAMPLE" in registry
    assert registry.get("VALIDATION_EXAMPLE").__wrapped__ is example
    assert registry.get("NOPE") is None
    assert registry.labels() == ["VALIDATION_EXAMPLE"]


def test_registry_rejects_bad_registrations():
    with pytest.raises(TypeError, match="no BDQ metadata"):
        Registry([lambda: None])

    with pytest.raises(ValueError, match="Duplicate"):
        Registry([example, _same_guid_other_label])


@validation(label="VALIDATION_OTHER", guid="123", version="v", specification="s")
def _same_guid_other_label(value: Annotated[str | None, ActedUpon("dwc:eventDate")]):
    return DQResponse(ResultState.RUN_HAS_RESULT, ComplianceValue.COMPLIANT, "fixture")


def test_rdf_round_trip(tmp_path):
    """Registry.to_rdf() output must be readable by the stub generator."""
    source, output = tmp_path / "export.ttl", tmp_path / "stubs.py"
    Registry([example, amended, measured]).to_rdf().serialize(source, format="turtle")
    generate([source], output)
    spec = importlib.util.spec_from_file_location("roundtrip", output)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    for original in (example, amended, measured):
        original_meta = original.bdq_metadata
        regenerated = module.registry[original_meta.label]
        meta = regenerated.bdq_metadata
        assert (meta.kind, meta.guid, meta.version, meta.specification) == (
            original_meta.kind,
            original_meta.guid,
            original_meta.version,
            original_meta.specification,
        )
        assert sorted((type(a).__name__, a.term) for _, a in arguments(regenerated)) == sorted(
            (type(a).__name__, a.term) for _, a in arguments(original)
        )
    defaults = inspect.signature(module.registry["VALIDATION_EXAMPLE"]).parameters
    assert defaults["source_authority"].default == "default"


# --- Generator guardrails --------------------------------------------------------------------


def test_generator_header_and_overwrite_guard(tmp_path):
    source, output = tmp_path / "tests.ttl", tmp_path / "out.py"
    source.write_text(TESTS_TTL, encoding="utf-8")
    generate([source], output)
    text = output.read_text(encoding="utf-8")
    assert text.startswith("#") and "tests.ttl" in text.splitlines()[0] + text.splitlines()[1]
    assert str(tmp_path) not in text
    output.write_text("# hand-written\n", encoding="utf-8")
    with pytest.raises(FileExistsError):
        generate([source], output)
    assert output.read_text(encoding="utf-8") == "# hand-written\n"
    generate([source], output, overwrite=True)
    assert "VALIDATION_DEPTH_INRANGE" in output.read_text(encoding="utf-8")
    assert list(tmp_path.glob("*.tmp")) == []


def test_generator_cli_requires_force(tmp_path, capsys):
    from bdq_qc.generator import main as generate_main

    source, output = tmp_path / "tests.ttl", tmp_path / "out.py"
    source.write_text(TESTS_TTL, encoding="utf-8")
    assert generate_main([str(output), str(source)]) == 0
    assert generate_main([str(output), str(source)]) != 0
    assert "--force" in capsys.readouterr().err
    assert generate_main([str(output), str(source), "--force"]) == 0


# --- Runner ----------------------------------------------------------------------------------


def _row(**extra):
    row = {"Label": "VALIDATION_BOUND", "LineNumber": "7", "dataID": "6"}
    row.update({"Response.status": "RUN_HAS_RESULT", "Response.result": "COMPLIANT"})
    row.update(extra)
    return row


def test_run_row_reports_identity_and_outcome():
    registry = Registry([bound])
    result = run_row(_row(**{"dwc:eventDate": "x"}), registry)
    assert result["outcome"] == "pass" and result["LineNumber"] == "7" and result["dataID"] == "6"
    assert run_row(_row(Label="NOPE"), registry)["outcome"] == "unsupported"
    assert run_row(_row(**{"dwc:eventDate": "y"}), registry)["outcome"] == "fail"


def test_run_row_isolates_implementation_failures():
    @validation(label="VALIDATION_RAISES", guid="4", version="v4", specification="s")
    def raises(value: Annotated[str | None, ActedUpon("dwc:eventDate")]):
        raise RuntimeError("boom")

    @validation(label="VALIDATION_MALFORMED", guid="5", version="v5", specification="s")
    def malformed(value: Annotated[str | None, ActedUpon("dwc:eventDate")]):
        return "COMPLIANT"

    registry = Registry([raises, malformed])
    result = run_row(_row(Label="VALIDATION_RAISES", **{"dwc:eventDate": "x"}), registry)
    assert result["outcome"] == "error" and result["code"] == "defect"
    assert "RuntimeError: boom" in result["message"] and result["LineNumber"] == "7"
    result = run_row(_row(Label="VALIDATION_MALFORMED", **{"dwc:eventDate": "x"}), registry)
    assert result["outcome"] == "error" and "DQResponse" in result["message"]
    assert result["code"] == "malformed_response"


def test_run_row_rejects_a_response_without_a_comment():
    @validation(label="VALIDATION_NOCOMMENT", guid="6", version="v6", specification="s")
    def nocomment(value: Annotated[str | None, ActedUpon("dwc:eventDate")]):
        return DQResponse(ResultState.RUN_HAS_RESULT, ComplianceValue.COMPLIANT)

    result = run_row(
        _row(Label="VALIDATION_NOCOMMENT", **{"dwc:eventDate": "x"}), Registry([nocomment])
    )
    assert result["code"] == "malformed_response" and "comment" in result["message"]


# --- CLI integration against real validation data --------------------------------------------

DATA = __import__("pathlib").Path(__file__).parent / "data"


def _sample_module(tmp_path):
    output = tmp_path / "sample_stubs.py"
    generate([DATA / "bdqtest_sample.ttl"], output, resource_type=None)
    spec = importlib.util.spec_from_file_location("sample_stubs", output)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_cli_on_real_validation_data(tmp_path, capsys):
    import json

    from bdq_qc.runner import main as run_main

    module = _sample_module(tmp_path)
    assert len(module.registry) == 3
    assert run_main([str(DATA / "validation_sample.csv")], registry=module.registry) == 1
    lines = capsys.readouterr().out.splitlines()
    records = [json.loads(line) for line in lines]
    assert len(records) == 22
    assert {r["outcome"] for r in records} == {"unimplemented"}
    assert all(r["LineNumber"] and r["dataID"] for r in records)


def test_cli_reports_malformed_csv(tmp_path, capsys):
    from bdq_qc.runner import main as run_main

    bad = tmp_path / "bad.csv"
    bad.write_text("a,b\n1,2\n", encoding="utf-8")
    assert run_main([str(bad)], registry=Registry()) == 2
    assert "Response.status" in capsys.readouterr().err
    assert run_main([str(tmp_path / "missing.csv")], registry=Registry()) == 2
