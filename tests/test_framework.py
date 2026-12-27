import csv
import importlib.util
from typing import Annotated

import pytest
from rdflib import Literal, Namespace, RDF, RDFS, URIRef
from rdflib.namespace import DCTERMS

from bdq_qc.ffdq import (
    ActedUpon, ComplianceValue, Consulted, DQResponse, Parameter, Registry,
    ResultState, discover, validation,
)
from bdq_qc.generator import generate
from bdq_qc.runner import run_row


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


def test_generation(tmp_path):
    source, output = tmp_path / "terms.csv", tmp_path / "generated.py"
    row = {
        "Label": "VALIDATION_EVENTDATE_STANDARD", "Type": "Validation",
        "term_localName": "123", "iri": "https://example.org/v1",
        "ExpectedResponse": 'A "quoted" specification\nwith a newline',
        "InformationElement:ActedUpon": "dwc:eventDate",
        "InformationElement:Consulted": "dwc:year",
        "Parameters": "bdqval:sourceAuthority",
    }
    with source.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=row)
        writer.writeheader()
        writer.writerow(row)
    generate(source, output)
    spec = importlib.util.spec_from_file_location("generated", output)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    function = module.validation_eventdate_standard
    assert module.registry[row["Label"]] is function
    assert function.bdq_metadata.specification == row["ExpectedResponse"]
    with pytest.raises(NotImplementedError):
        function()
    with source.open("a", newline="", encoding="utf-8") as file:
        csv.DictWriter(file, fieldnames=row).writerow(row)
    with pytest.raises(ValueError, match="Duplicate"):
        generate(source, output)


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
