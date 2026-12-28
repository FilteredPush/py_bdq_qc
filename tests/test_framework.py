import importlib.util
import inspect
from typing import Annotated

import pytest
from rdflib import Literal, Namespace, RDF, RDFS, URIRef
from rdflib.namespace import DCTERMS

from bdq_qc.ffdq import (
    ActedUpon, AmendmentValue, ComplianceValue, Consulted, DQResponse, Parameter, Registry,
    ResultState, amendment, discover, measure, validation,
)
from bdq_qc.ffdq.registry import arguments
from bdq_qc.generator import generate
from bdq_qc.runner import bind, run_row


@validation(label="VALIDATION_EXAMPLE", guid="123", version="https://example.org/v1",
            specification="An example specification")
def example(value: Annotated[str | None, ActedUpon("dwc:eventDate")],
            other: Annotated[str | None, Consulted("dwc:year")] = None,
            source: Annotated[str | None, Parameter("bdqval:sourceAuthority")] = "default"):
    return DQResponse(ResultState.RUN_HAS_RESULT,
                      ComplianceValue.COMPLIANT if value == source else ComplianceValue.NOT_COMPLIANT)


def test_registry_discovery_and_duplicates(monkeypatch):
    class EntryPoint:
        def load(self):
            return Registry([example])

    monkeypatch.setattr("bdq_qc.ffdq.registry.entry_points", lambda **kwargs: [EntryPoint()])
    assert discover()["VALIDATION_EXAMPLE"] is example
    with pytest.raises(ValueError, match="Duplicate"):
        Registry([example, example])


def test_rdf_export():
    graph = Registry([example]).to_rdf()
    bdq = Namespace("https://rs.tdwg.org/bdqffdq/terms/")
    subject = URIRef("https://example.org/v1")
    assert (subject, RDF.type, bdq.Validation) in graph
    assert (subject, RDFS.label, Literal("VALIDATION_EXAMPLE")) in graph
    assert (subject, DCTERMS.isVersionOf, URIRef("https://rs.tdwg.org/bdqtest/terms/123")) in graph
    assert (None, bdq.hasExpectedResponse, Literal("An example specification")) in graph
    element = graph.value(subject, bdq.hasActedUponInformationElement)
    assert (element, bdq.composedOf, URIRef("http://rs.tdwg.org/dwc/terms/eventDate")) in graph
    assert graph.value(subject, bdq.hasConsultedInformationElement) is not None
    assert graph.value(subject, bdq.hasParameter) is not None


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
    assert [label for label in ("MULTIRECORD_MEASURE_EXAMPLE",)
            if label in module.registry._tests] == []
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
    assert inspect.signature(module.amendment_example).return_annotation == DQResponse[AmendmentValue]


def test_generation_can_include_all_resource_types(tmp_path):
    module = _load_generated(tmp_path, None)
    assert "MULTIRECORD_MEASURE_EXAMPLE" in module.registry._tests


def test_generation_rejects_empty_input(tmp_path):
    source = tmp_path / "empty.ttl"
    source.write_text("", encoding="utf-8")
    with pytest.raises(ValueError, match="No tests"):
        generate([source], tmp_path / "out.py")


@validation(label="VALIDATION_BOUND", guid="1", version="https://example.org/v1",
            specification="s")
def bound(value: Annotated[str | None, ActedUpon("dwc:eventDate")],
          source: Annotated[str | None, Parameter("bdqval:sourceAuthority")] = "default"):
    return DQResponse(ResultState.RUN_HAS_RESULT,
                      ComplianceValue.COMPLIANT if (value, source) == ("x", "default")
                      else ComplianceValue.NOT_COMPLIANT)


@amendment(label="AMENDMENT_BOUND", guid="2", version="https://example.org/v2",
           specification="s")
def amended(value: Annotated[str | None, ActedUpon("dwc:eventDate")]):
    return DQResponse(ResultState.AMENDED,
                      {"dwc:month": "1", "dwc:year": "2020", "dwc:day": "2"})


@measure(label="MEASURE_BOUND", guid="3", version="https://example.org/v3", specification="s")
def measured(value: Annotated[str | None, ActedUpon("dwc:eventDate")]):
    return DQResponse(ResultState.RUN_HAS_RESULT, 86400.0)


def test_binding_keeps_strings_and_defaults():
    kwargs, missing = bind(bound, {"dwc:eventDate": "x", "bdqval:sourceAuthority": " "})
    assert kwargs == {"value": "x"} and missing == []
    assert bind(bound, {"dwc:eventDate": "", "bdq:sourceAuthority": "Other"})[0] == {
        "value": None, "source": "Other"}
    assert bind(bound, {"dwc:eventDate": "[null]"})[0] == {"value": "\x00"}
    assert bind(bound, {})[1] == ["dwc:eventDate"]


def test_row_missing_required_column_is_an_error():
    row = {"Label": "VALIDATION_BOUND", "Response.status": "", "Response.result": ""}
    assert run_row(row, Registry([bound]))["outcome"] == "error"


def test_amendment_result_compares_json_without_key_order():
    registry = Registry([amended])
    row = {"Label": "AMENDMENT_BOUND", "dwc:eventDate": "",
           "Response.status": "AMENDED",
           "Response.result": '{"dwc:year":"2020","dwc:day":"2","dwc:month":"1"}'}
    assert run_row(row, registry)["outcome"] == "pass"
    assert run_row({**row, "Response.result": '{"dwc:year":"2021"}'}, registry)["outcome"] == "fail"
    assert run_row({**row, "Response.result": "not json"}, registry)["outcome"] == "fail"
    assert run_row({**row, "Response.status": "FILLED_IN"}, registry)["outcome"] == "fail"


def test_measure_number_compares_by_value():
    row = {"Label": "MEASURE_BOUND", "dwc:eventDate": "", "Response.status": "RUN_HAS_RESULT",
           "Response.result": "86400"}
    assert run_row(row, Registry([measured]))["outcome"] == "pass"


@pytest.mark.parametrize(("value", "expected", "outcome"), [
    ("default", "COMPLIANT", "pass"),
    ("other", "COMPLIANT", "fail"),
    ("other", "NOT_COMPLIANT", "pass"),
])
def test_validation_row(value, expected, outcome):
    row = {"Label": "VALIDATION_EXAMPLE", "dwc:eventDate": value,
           "Response.status": "RUN_HAS_RESULT", "Response.result": expected}
    assert run_row(row, Registry([example]))["outcome"] == outcome


def test_unsupported_and_invalid_rows():
    row = {"Label": "UNKNOWN", "Response.status": "", "Response.result": ""}
    assert run_row(row, Registry())["outcome"] == "unsupported"
    with pytest.raises(ValueError, match="require"):
        run_row({"Label": "UNKNOWN"}, Registry())
