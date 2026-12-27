from dataclasses import dataclass
from importlib.metadata import entry_points
from typing import Callable, get_args, get_type_hints
from inspect import signature

from rdflib import BNode, Graph, Literal, Namespace, RDF, RDFS, URIRef
from rdflib.namespace import DCTERMS


@dataclass(frozen=True)
class ActedUpon:
    term: str


@dataclass(frozen=True)
class Consulted:
    term: str


@dataclass(frozen=True)
class Parameter:
    term: str


@dataclass(frozen=True)
class TestMetadata:
    kind: str
    label: str
    guid: str
    version: str
    specification: str


def _decorator(kind):
    def decorate(*, label, guid, version, specification):
        def attach(func):
            func.bdq_metadata = TestMetadata(kind, label, guid, version, specification)
            return func
        return attach
    return decorate


validation = _decorator("Validation")
amendment = _decorator("Amendment")
issue = _decorator("Issue")
measure = _decorator("Measure")


def arguments(func):
    hints = get_type_hints(func, include_extras=True)
    for name in signature(func).parameters:
        for annotation in get_args(hints.get(name)):
            if isinstance(annotation, (ActedUpon, Consulted, Parameter)):
                yield name, annotation


class Registry:
    def __init__(self, functions=()):
        self._tests = {}
        for function in functions:
            self.register(function)

    def register(self, function: Callable):
        metadata = function.bdq_metadata
        if metadata.label in self._tests:
            raise ValueError(f"Duplicate BDQ label: {metadata.label}")
        self._tests[metadata.label] = function
        return function

    def __iter__(self):
        return iter(self._tests.values())

    def __getitem__(self, label):
        return self._tests[label]

    def to_rdf(self):
        graph = Graph()
        bdq = Namespace("https://rs.tdwg.org/bdqffdq/terms/")
        graph.bind("ffdq", bdq)
        graph.bind("rdfs", RDFS)
        prefixes = {
            "dwc": "http://rs.tdwg.org/dwc/terms/",
            "dc": "http://purl.org/dc/elements/1.1/",
            "dcterms": str(DCTERMS),
            "bdqval": "https://rs.tdwg.org/bdqval/terms/",
            "oa": "http://www.w3.org/ns/oa#",
        }
        for function in self:
            meta = function.bdq_metadata
            subject = URIRef(meta.version)
            graph.add((subject, RDF.type, bdq[meta.kind]))
            graph.add((subject, RDFS.label, Literal(meta.label)))
            graph.add((subject, DCTERMS.isVersionOf,
                       URIRef(f"https://rs.tdwg.org/bdqtest/terms/{meta.guid}")))
            method, spec = BNode(), BNode()
            graph.add((method, bdq.forMeasurement, subject))
            graph.add((method, bdq.hasSpecification, spec))
            graph.add((spec, RDF.type, bdq.Specification))
            graph.add((spec, bdq.hasExpectedResponse, Literal(meta.specification)))
            for _, annotation in arguments(function):
                kind = type(annotation).__name__
                node = BNode()
                relation = {
                    "ActedUpon": "hasActedUponInformationElement",
                    "Consulted": "hasConsultedInformationElement",
                    "Parameter": "hasParameter",
                }[kind]
                graph.add((subject, bdq[relation], node))
                graph.add((node, RDF.type, bdq[kind]))
                prefix, sep, local = annotation.term.partition(":")
                if sep and prefix in prefixes:
                    graph.add((node, bdq.composedOf, URIRef(prefixes[prefix] + local)))
                else:
                    graph.add((node, RDFS.label, Literal(annotation.term)))
        return graph


def discover():
    registry = Registry()
    for entry_point in entry_points(group="bdq.tests"):
        for function in entry_point.load():
            registry.register(function)
    return registry
