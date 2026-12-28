"""Test metadata, argument annotations, the Registry and discovery."""

from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass
from importlib.metadata import entry_points
from inspect import Parameter as SignatureParameter
from inspect import signature
from typing import Annotated, Any, TypeVar, get_args, get_origin, get_type_hints

from rdflib import RDF, RDFS, BNode, Graph, Literal, URIRef
from rdflib.namespace import DCTERMS, OWL

from .namespaces import BDQTEST, DEFAULT_RESOURCE_TYPE, FFDQ, PREFIXES, RESOURCE_TYPES

ENTRY_POINT_GROUP = "bdq.tests"
KINDS = ("Validation", "Amendment", "Issue", "Measure")

F = TypeVar("F", bound=Callable[..., Any])


@dataclass(frozen=True)
class ActedUpon:
    """Marks an argument bound to a term the test acts upon."""

    term: str


@dataclass(frozen=True)
class Consulted:
    """Marks an argument bound to a term the test consults without changing."""

    term: str


@dataclass(frozen=True)
class Parameter:
    """Marks an argument bound to a BDQ parameter, such as bdqval:sourceAuthority."""

    term: str


ARGUMENT_TYPES = (ActedUpon, Consulted, Parameter)


@dataclass(frozen=True)
class TestMetadata:
    __test__ = False  # not a pytest test class

    kind: str
    label: str
    guid: str
    version: str
    specification: str
    resource_type: str = DEFAULT_RESOURCE_TYPE


def _decorator(kind: str) -> Callable[..., Callable[[F], F]]:
    def decorate(
        *,
        label: str,
        guid: str,
        version: str,
        specification: str,
        resource_type: str = DEFAULT_RESOURCE_TYPE,
    ) -> Callable[[F], F]:
        def attach(func: F) -> F:
            func.bdq_metadata = TestMetadata(  # type: ignore[attr-defined]
                kind, label, guid, version, specification, resource_type
            )
            return func

        return attach

    decorate.__name__ = kind.lower()
    decorate.__doc__ = f"Declare a function as the implementation of a BDQ {kind} test."
    return decorate


validation = _decorator("Validation")
amendment = _decorator("Amendment")
issue = _decorator("Issue")
measure = _decorator("Measure")


def metadata_of(function: Callable[..., Any]) -> TestMetadata:
    """Return the metadata attached by a test decorator."""
    try:
        return function.bdq_metadata  # type: ignore[attr-defined, no-any-return]
    except AttributeError:
        name = getattr(function, "__qualname__", repr(function))
        raise TypeError(
            f"{name} has no BDQ metadata; decorate it with @validation, "
            "@amendment, @issue or @measure before registering it"
        ) from None


def arguments(func: Callable[..., Any]) -> Iterator[tuple[str, Any]]:
    """Yield (argument name, ActedUpon | Consulted | Parameter) for a test function."""
    hints = get_type_hints(func, include_extras=True)
    for name in signature(func).parameters:
        yield from ((name, annotation) for annotation in _annotations(hints.get(name)))


def _annotations(hint: Any) -> Iterator[Any]:
    # Python 3.10 wraps an Annotated hint in Optional when the default is None,
    # so the BDQ annotation may sit one level down.
    for item in get_args(hint):
        if isinstance(item, ARGUMENT_TYPES):
            yield item
        elif get_origin(item) is Annotated:
            yield from _annotations(item)


def _validate(function: Callable[..., Any]) -> TestMetadata:
    meta = metadata_of(function)
    name = getattr(function, "__qualname__", repr(function))
    if meta.kind not in KINDS:
        raise ValueError(f"{name}: unknown test kind {meta.kind!r}")
    for field in ("label", "guid", "version", "specification"):
        if not getattr(meta, field).strip():
            raise ValueError(f"{name}: BDQ {field} is empty")
    if meta.resource_type not in RESOURCE_TYPES:
        raise ValueError(f"{name}: unknown resource type {meta.resource_type!r}")
    terms = set()
    for argument, annotation in arguments(function):
        if annotation.term in terms:
            raise ValueError(f"{name}: term {annotation.term} is bound twice")
        terms.add(annotation.term)
        if (
            isinstance(annotation, Parameter)
            and signature(function).parameters[argument].default is SignatureParameter.empty
        ):
            raise ValueError(f"{name}: parameter {annotation.term} needs a default value")
    return meta


class Registry:
    """The test implementations of a package, keyed by label."""

    def __init__(self, functions: Iterable[Callable[..., Any]] = ()) -> None:
        self._tests: dict[str, Callable[..., Any]] = {}
        for function in functions:
            self.register(function)

    def register(self, function: F) -> F:
        """Add a decorated test; usable as a decorator. Labels and GUIDs must be unique."""
        meta = _validate(function)
        if meta.label in self._tests:
            raise ValueError(f"Duplicate BDQ label: {meta.label}")
        for other in self._tests.values():
            if metadata_of(other).guid == meta.guid:
                raise ValueError(f"Duplicate BDQ GUID {meta.guid} for {meta.label}")
        self._tests[meta.label] = function
        return function

    def __iter__(self) -> Iterator[Callable[..., Any]]:
        return iter(self._tests.values())

    def __len__(self) -> int:
        return len(self._tests)

    def __contains__(self, label: object) -> bool:
        return label in self._tests

    def __getitem__(self, label: str) -> Callable[..., Any]:
        return self._tests[label]

    def get(self, label: str) -> Callable[..., Any] | None:
        return self._tests.get(label)

    def labels(self) -> list[str]:
        return sorted(self._tests)

    def to_rdf(self) -> Graph:
        """Describe the tests in the bdqffdq structure that bdq-generate reads.

        The graph holds, for each test, the term (typed, labelled, versioned,
        owl:sameAs its urn:uuid), its Method and Specification with the
        expected response, the Arguments carrying parameter defaults, and the
        ActedUpon and Consulted information elements. It describes what this
        framework knows; it is not the complete TDWG test graph.
        """
        graph = Graph()
        graph.bind("bdqtest", BDQTEST)
        graph.bind("dcterms", DCTERMS)
        graph.bind("owl", OWL)
        for prefix, namespace in PREFIXES.items():
            graph.bind(prefix, namespace)
        for function in self:
            self._describe(graph, function)
        return graph

    @staticmethod
    def _term(term: str) -> URIRef:
        prefix, separator, local = term.partition(":")
        if not separator or prefix not in PREFIXES:
            raise ValueError(f"No namespace known for term {term!r}")
        return URIRef(PREFIXES[prefix] + local)

    def _describe(self, graph: Graph, function: Callable[..., Any]) -> None:
        meta = metadata_of(function)
        test = BDQTEST[meta.guid]
        graph.add((test, RDF.type, FFDQ[meta.kind]))
        graph.add((test, RDFS.label, Literal(meta.label)))
        graph.add((test, DCTERMS.hasVersion, URIRef(meta.version)))
        graph.add((test, OWL.sameAs, URIRef(f"urn:uuid:{meta.guid}")))
        graph.add((test, FFDQ.hasResourceType, FFDQ[meta.resource_type]))

        method, specification = BNode(), BNode()
        graph.add((method, RDF.type, FFDQ[f"{meta.kind}Method"]))
        graph.add((method, FFDQ[f"for{meta.kind}"], test))
        graph.add((method, FFDQ.hasSpecification, specification))
        graph.add((specification, RDF.type, FFDQ.Specification))
        graph.add((specification, FFDQ.hasExpectedResponse, Literal(meta.specification)))

        defaults = signature(function).parameters
        for name, annotation in arguments(function):
            term = self._term(annotation.term)
            if isinstance(annotation, Parameter):
                argument = BNode()
                graph.add((specification, FFDQ.hasArgument, argument))
                graph.add((argument, RDF.type, FFDQ.Argument))
                graph.add((argument, FFDQ.hasParameter, term))
                graph.add((term, RDF.type, FFDQ.Parameter))
                default = defaults[name].default
                if default is not None:
                    graph.add((argument, FFDQ.hasArgumentValue, Literal(default)))
            else:
                role = type(annotation).__name__
                element = BNode()
                graph.add((test, FFDQ[f"has{role}InformationElement"], element))
                graph.add((element, RDF.type, FFDQ[role]))
                graph.add((element, FFDQ.composedOf, term))


def discover() -> Registry:
    """Load every registry published under the ``bdq.tests`` entry-point group."""
    registry = Registry()
    for entry_point in entry_points(group=ENTRY_POINT_GROUP):
        try:
            published = entry_point.load()
        except Exception as error:
            raise RuntimeError(
                f"Cannot load BDQ entry point {entry_point.name!r}: {error}"
            ) from error
        if not isinstance(published, Registry):
            raise TypeError(
                f"BDQ entry point {entry_point.name!r} must be a Registry, "
                f"not {type(published).__name__}"
            )
        for function in published:
            registry.register(function)
    return registry
