"""Generate Python stubs from the RDF description of the BDQ tests.

The input is the bdqffdq description of the tests published by
rs.tdwg.org: the aggregate ``bdqtest.ttl`` (or any other RDF serialization,
file or URL) or the per-Test graphs, which can be given together.
"""

import argparse
import keyword
import re
from pathlib import Path

from jinja2 import Environment, StrictUndefined
from rdflib import Graph, Namespace, RDF, RDFS, URIRef
from rdflib.namespace import DCTERMS, OWL

FFDQ = Namespace("https://rs.tdwg.org/bdqffdq/terms/")

KINDS = {"Validation": "validation", "Amendment": "amendment",
         "Issue": "issue", "Measure": "measure"}
RETURN_TYPES = {"validation": "DQResponse[ComplianceValue]",
                "amendment": "DQResponse[AmendmentValue]",
                "issue": "DQResponse[IssueValue]",
                "measure": "DQResponse[MeasureValue]"}
METHOD_LINKS = {"validation": FFDQ.forValidation, "amendment": FFDQ.forAmendment,
                "issue": FFDQ.forIssue, "measure": FFDQ.forMeasure}
PREFIXES = {
    "dwc": "http://rs.tdwg.org/dwc/terms/",
    "dc": "http://purl.org/dc/elements/1.1/",
    "dcterms": "http://purl.org/dc/terms/",
    "bdqval": "https://rs.tdwg.org/bdqval/terms/",
    "bdqffdq": "https://rs.tdwg.org/bdqffdq/terms/",
}

# Darwin Core data reaches the tests as strings, so every argument is a
# string (or None); an implementation parses what it needs. ActedUpon and
# Consulted arguments are required, Parameters default to their BDQ default
# value, or None where the standard gives none.
TEMPLATE = """\
from typing import Annotated
from bdq_qc.ffdq import (
    ActedUpon, AmendmentValue, ComplianceValue, Consulted, DQResponse,
    IssueValue, MeasureValue, Parameter, Registry,
    amendment, issue, measure, validation,
)

registry = Registry()
{% for test in tests %}


@registry.register
@{{ test.kind }}(label={{ test.label|repr }}, guid={{ test.guid|repr }},
            version={{ test.version|repr }},
            specification={{ test.specification|repr }})
def {{ test.name }}(
{% for arg in test.arguments %}    {{ arg.name }}: Annotated[str | None, {{ arg.role }}({{ arg.term|repr }})]{% if arg.has_default %} = {{ arg.default|repr }}{% endif %},
{% endfor %}) -> {{ test.returns }}:
    raise NotImplementedError({{ (test.label ~ ' is not implemented')|repr }})
{% endfor %}"""


def _identifier(value):
    value = value.rsplit(":", 1)[-1]
    value = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", value).lower()
    value = re.sub(r"\W", "_", value, flags=re.ASCII).strip("_")
    if not value:
        raise ValueError("Empty Python identifier")
    if value[0].isdigit() or keyword.iskeyword(value):
        value = "field_" + value
    return value


def _curie(graph, iri):
    iri = str(iri)
    candidates = list(PREFIXES.items())
    candidates += [(p, str(n)) for p, n in graph.namespaces() if p]
    for prefix, namespace in candidates:
        if iri.startswith(namespace) and len(iri) > len(namespace):
            return f"{prefix}:{iri[len(namespace):]}"
    raise ValueError(f"No prefix known for term {iri}")


def _one(graph, subject, predicate, what):
    values = set(graph.objects(subject, predicate))
    if len(values) != 1:
        raise ValueError(f"{what}: expected one {predicate}, found {len(values)}")
    return next(iter(values))


def _version(graph, test):
    versions = sorted(graph.objects(test, DCTERMS.hasVersion), key=str)
    if versions:
        # Version IRIs end in the date issued, so the last sorts as latest.
        return versions[-1], test
    term = graph.value(test, DCTERMS.isVersionOf)
    return (test, term) if term else (None, test)


def _guid(graph, term):
    for same in graph.objects(term, OWL.sameAs):
        if str(same).startswith("urn:uuid:"):
            return str(same)[len("urn:uuid:"):]
    return str(term).rstrip("/").rsplit("/", 1)[-1]


def _terms(graph, nodes):
    return {_curie(graph, term)
            for node in nodes for term in graph.objects(node, FFDQ.composedOf)}


def read_tests(graph, resource_type="SingleRecord"):
    """Describe each test in the graph as a dict for the stub template.

    resource_type selects tests by bdqffdq resource type; None keeps all.
    """
    tests, names = [], set()
    nodes = sorted(((node, kind) for local, kind in KINDS.items()
                    for node in graph.subjects(RDF.type, FFDQ[local])),
                   key=lambda item: str(item[0]))
    for node, kind in nodes:
        if resource_type and FFDQ[resource_type] not in set(
                graph.objects(node, FFDQ.hasResourceType)):
            continue
        version, term = _version(graph, node)
        label = str(_one(graph, node, RDFS.label, str(node)))
        if version is None:
            raise ValueError(f"{label}: no version IRI")
        method = next(iter(graph.subjects(METHOD_LINKS[kind], node)), None)
        if method is None:
            raise ValueError(f"{label}: no Method")
        spec = _one(graph, method, FFDQ.hasSpecification, label)
        expected = str(_one(graph, spec, FFDQ.hasExpectedResponse, label))

        defaults = {}
        for argument in graph.objects(spec, FFDQ.hasArgument):
            parameter = _curie(graph, _one(graph, argument, FFDQ.hasParameter, label))
            if parameter in defaults:
                raise ValueError(f"{label}: two Arguments for {parameter}")
            value = graph.value(argument, FFDQ.hasArgumentValue)
            defaults[parameter] = None if value is None else str(value)

        roles = [("ActedUpon", sorted(_terms(graph, graph.objects(
                     node, FFDQ.hasActedUponInformationElement)))),
                 ("Consulted", sorted(_terms(graph, graph.objects(
                     node, FFDQ.hasConsultedInformationElement)))),
                 ("Parameter", sorted(defaults))]
        arguments, argument_names = [], set()
        for role, terms in roles:
            for item in terms:
                name = _identifier(item)
                if name in argument_names:
                    raise ValueError(f"Duplicate argument {name} in {label}")
                argument_names.add(name)
                arguments.append({
                    "name": name, "term": item, "role": role,
                    "has_default": role == "Parameter",
                    "default": defaults.get(item)})
        name = _identifier(label)
        if name in names:
            raise ValueError(f"Duplicate Python test name: {name}")
        names.add(name)
        tests.append({"name": name, "label": label, "kind": kind,
                      "guid": _guid(graph, term), "version": str(version),
                      "specification": expected, "arguments": arguments,
                      "returns": RETURN_TYPES[kind]})
    return tests


def render(tests):
    env = Environment(undefined=StrictUndefined, keep_trailing_newline=True,
                      trim_blocks=True, lstrip_blocks=True)
    env.filters["repr"] = repr
    return env.from_string(TEMPLATE).render(tests=tests).rstrip() + "\n"


def generate(sources, output, resource_type="SingleRecord"):
    graph = Graph()
    for source in ([sources] if isinstance(sources, (str, Path)) else sources):
        graph.parse(str(source))
    tests = read_tests(graph, resource_type)
    if not tests:
        raise ValueError("No tests found in the RDF input")
    rendered = render(tests)
    compile(rendered, str(output), "exec")
    Path(output).write_text(rendered, encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", help="Python module to write")
    parser.add_argument("source", nargs="+",
                        help="RDF file or URL describing the tests (bdqtest.ttl)")
    parser.add_argument("--resource-type", default="SingleRecord",
                        help="bdqffdq resource type to generate (default "
                             "SingleRecord); 'all' for every type")
    args = parser.parse_args()
    generate(args.source, args.output,
             None if args.resource_type == "all" else args.resource_type)


if __name__ == "__main__":
    main()
