"""Test metadata, argument annotations, the Registry and discovery."""

import functools
import logging
from collections.abc import Callable, Container, Iterable, Iterator, Mapping
from dataclasses import dataclass
from importlib.metadata import entry_points
from inspect import Parameter as SignatureParameter
from inspect import signature
from typing import (
    TYPE_CHECKING,
    Annotated,
    Any,
    TypeVar,
    cast,
    get_args,
    get_origin,
    get_type_hints,
)

from .context import ConfigurationError, Context
from .empty import is_empty
from .model import DQResponse, ResultState
from .namespaces import BDQTEST_IRI, DEFAULT_RESOURCE_TYPE, FFDQ_IRI, PREFIXES, RESOURCE_TYPES
from .response_list import SourcedResponse
from .standard import StandardTest, standard_tests

if TYPE_CHECKING:
    from rdflib import Graph, URIRef

ENTRY_POINT_GROUP = "bdq.tests"
KINDS = ("Validation", "Amendment", "Issue", "Measure")
DEFECT_COMMENT = "Unexpected internal error"

logger = logging.getLogger(__name__)

F = TypeVar("F", bound=Callable[..., Any])


@dataclass(frozen=True)
class ActedUpon:
    """Marks an argument bound to a term the test acts upon.

    ``aggregates`` is set on a MultiRecord Measure's input of Responses: the
    GUID of the Test whose Responses it aggregates
    (``bdqffdq:aggregatesResponsesFrom``).
    """

    term: str
    aggregates: str | None = None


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
    datasets: tuple[str, ...] = ()


@dataclass(frozen=True)
class ArgumentInfo:
    """One declared argument of a Test: its role, Darwin Core or BDQ term, and default."""

    name: str
    role: str  # "ActedUpon", "Consulted" or "Parameter"
    term: str
    required: bool
    default: Any = None
    aggregates: str | None = None  # GUID of the Test whose Responses this input aggregates


@dataclass(frozen=True)
class TestInfo:
    """Public description of a registered Test; frameworks bind data from this."""

    __test__ = False  # not a pytest test class

    kind: str
    label: str
    guid: str
    version: str
    specification: str
    resource_type: str
    arguments: tuple[ArgumentInfo, ...]
    providers: tuple[str, ...] = ()  # names of the Context providers the Test consults
    datasets: tuple[str, ...] = ()  # names of local datasets the Test consults

    def terms(self, role: str) -> tuple[str, ...]:
        """The terms of the given role (``"ActedUpon"``, ``"Consulted"``, ``"Parameter"``)."""
        return tuple(a.term for a in self.arguments if a.role == role)


def _decorator(kind: str) -> Callable[..., Callable[[F], F]]:
    def decorate(
        *,
        label: str,
        guid: str,
        version: str,
        specification: str,
        resource_type: str = DEFAULT_RESOURCE_TYPE,
        datasets: Iterable[str] = (),
    ) -> Callable[[F], F]:
        def attach(func: F) -> F:
            func.bdq_metadata = TestMetadata(  # type: ignore[attr-defined]
                kind,
                label,
                guid,
                version,
                specification,
                resource_type,
                tuple(dict.fromkeys(datasets)),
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


def _guard(function: F) -> F:
    """Wrap a Test so that no exception escapes as a result (guide 6.5.1, 6.6).

    An unexpected exception is logged and becomes an
    INTERNAL_PREREQUISITES_NOT_MET Response whose comment starts with
    DEFECT_COMMENT, never a plausible scientific result. NotImplementedError
    is passed on: it marks a stub that has no implementation yet; so is
    ConfigurationError, which must be fixed by the caller. A call with
    arguments that do not fit the signature raises ``TypeError``.
    """
    if getattr(function, "bdq_guarded", False):
        return function
    label = metadata_of(function).label
    parameters = signature(function)

    @functools.wraps(function)
    def guarded(*args: Any, **kwargs: Any) -> Any:
        parameters.bind(*args, **kwargs)  # a wrong call is the caller's error, so it raises
        try:
            return function(*args, **kwargs)
        except (NotImplementedError, ConfigurationError):
            raise
        except Exception as error:
            logger.exception("Unexpected error in BDQ test %s", label)
            return DQResponse(
                ResultState.INTERNAL_PREREQUISITES_NOT_MET,
                None,
                f"{DEFECT_COMMENT} in {label}: {type(error).__name__}: {error}",
            )

    guarded.bdq_guarded = True  # type: ignore[attr-defined]
    return cast(F, guarded)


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
    if any(not isinstance(dataset, str) or not dataset.strip() for dataset in meta.datasets):
        raise ValueError(f"{name}: dataset names must be non-empty strings")
    terms = set()
    for argument, annotation in arguments(function):
        if annotation.term in terms:
            raise ValueError(f"{name}: term {annotation.term} is bound twice")
        terms.add(annotation.term)
        if getattr(annotation, "aggregates", None) and meta.resource_type != "MultiRecord":
            raise ValueError(f"{name}: only a MultiRecord Test aggregates Responses")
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
        self._index: dict[str, str] = {}  # GUID or version IRI to label
        self._factories: dict[str, Callable[[Context], Callable[..., Any]]] = {}
        self._requires: dict[str, tuple[str, ...]] = {}  # label to required provider names
        self.context: Context | None = None
        for function in functions:
            self.register(function)

    def register(self, function: F) -> F:
        """Add a decorated test; usable as a decorator. Labels, GUIDs and versions must be unique.

        The registered callable (also returned) is guarded so that it never
        raises for a data or service condition; see :func:`_guard`.
        """
        meta = _validate(function)
        if meta.label in self._tests:
            raise ValueError(f"Duplicate BDQ label: {meta.label}")
        if meta.guid in self._index:
            raise ValueError(f"Duplicate BDQ GUID {meta.guid} for {meta.label}")
        if meta.version in self._index:
            raise ValueError(f"Duplicate BDQ version {meta.version} for {meta.label}")
        guarded = _guard(function)
        self._tests[meta.label] = guarded
        self._index[meta.guid] = meta.label
        self._index[meta.version] = meta.label
        return guarded

    def register_factory(
        self, factory: Callable[[Context], F], requires: Iterable[str] = ()
    ) -> Callable[[Context], F]:
        """Register a Test that needs providers, as a function of a :class:`Context`.

        ``factory(context)`` returns the decorated Test function that uses
        ``context.provider(...)`` at call time. It is called once with an
        unbound context to read the metadata (so listing and introspection need
        no providers), and again by :meth:`bind` with the real one. The factory
        must be cheap and must not contact any service. ``requires`` names the
        providers the Test consults; they are public metadata
        (:attr:`TestInfo.providers`, :meth:`required_providers`) that
        frameworks use to check a context before running anything. A single
        name given as a string is accepted.
        """
        names = (requires,) if isinstance(requires, str) else tuple(dict.fromkeys(requires))
        function = factory(Context.unbound())  # an unbound Test resolves its own live providers
        self.register(function)
        label = metadata_of(function).label
        self._factories[label] = factory
        self._requires[label] = names
        return factory

    def bind(self, context: Context) -> "Registry":
        """Return a new registry whose provider-dependent Tests use ``context``.

        Signatures are exactly those of the unbound Tests. The result is not
        changed afterwards and is safe to share between threads; build one per
        worker process. Tests that need no provider are shared as they are.
        """
        bound = Registry()
        bound.context = context
        for label, function in self._tests.items():
            factory = self._factories.get(label)
            if factory is None:
                bound.register(function)
            else:
                bound.register_factory_bound(factory, context, self._requires.get(label, ()))
        return bound

    def register_factory_bound(
        self,
        factory: Callable[[Context], Callable[..., Any]],
        context: Context,
        requires: tuple[str, ...] = (),
    ) -> None:
        function = factory(context)
        self.register(function)
        label = metadata_of(function).label
        self._factories[label] = factory
        self._requires[label] = requires

    def required_providers(self, labels: Iterable[str] | None = None) -> tuple[str, ...]:
        """The sorted provider names needed by the given Tests (all Tests if omitted).

        Labels, GUIDs and version IRIs are accepted; an unknown one raises
        ``KeyError``. Tests that consult no provider add nothing.
        """
        selected = (
            list(self._requires)
            if labels is None
            else [metadata_of(self.lookup(x)).label for x in labels]
        )
        return tuple(sorted({n for label in selected for n in self._requires.get(label, ())}))

    def missing_providers(
        self, context: Context | None = None, labels: Iterable[str] | None = None
    ) -> tuple[str, ...]:
        """The required provider names that ``context`` does not supply.

        ``context`` defaults to the context this registry is bound to. A bound
        context supplies exactly its providers; an unbound registry (or context)
        supplies every provider the library has a live client for, so only a
        genuinely missing client is reported. Nothing is fetched and no Test is
        run. An empty result means execution will not hit a missing-provider
        :class:`ConfigurationError`.
        """
        context = context if context is not None else self.context
        if context is None or not context.bound:
            from bdq_qc.providers.standard import standard_provider_names

            have: Container[str] = set(standard_provider_names())
        else:
            have = context.providers
        return tuple(n for n in self.required_providers(labels) if n not in have)

    def check_providers(
        self, context: Context | None = None, labels: Iterable[str] | None = None
    ) -> None:
        """Raise :class:`ConfigurationError` naming every missing provider."""
        missing = self.missing_providers(context, labels)
        if missing:
            raise ConfigurationError(
                "missing provider(s) for the selected Tests: " + ", ".join(missing)
            )

    def required_datasets(self, labels: Iterable[str] | None = None) -> tuple[str, ...]:
        """The sorted local dataset names needed by the given Tests (all if omitted)."""
        functions = (
            list(self._tests.values()) if labels is None else [self.lookup(x) for x in labels]
        )
        return tuple(sorted({d for function in functions for d in metadata_of(function).datasets}))

    def check_datasets(self, labels: Iterable[str] | None = None) -> None:
        """Raise :class:`ConfigurationError` with the remedy for missing local data.

        Nothing is downloaded and no Test is run. Frameworks can call this during
        preflight instead of receiving EXTERNAL_PREREQUISITES_NOT_MET record by record.
        """
        required = self.required_datasets(labels)
        if required:
            from bdq_qc.georef.geodata import check_available

            check_available(required)

    def update(self, other: "Registry") -> None:
        """Add every Test of another registry, keeping provider factories."""
        for label, function in other._tests.items():
            factory = other._factories.get(label)
            if factory is None:
                self.register(function)
            else:
                self.register_factory(factory, other._requires.get(label, ()))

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

    def find(self, identifier: str) -> Callable[..., Any] | None:
        """Look a Test up by label, GUID (with or without ``urn:uuid:``) or version IRI."""
        identifier = identifier.removeprefix("urn:uuid:")
        label = identifier if identifier in self._tests else self._index.get(identifier)
        return None if label is None else self._tests[label]

    def lookup(self, identifier: str) -> Callable[..., Any]:
        """As :meth:`find`, but raise ``KeyError`` for an unknown identifier."""
        function = self.find(identifier)
        if function is None:
            raise KeyError(f"No BDQ test implementation for {identifier!r}")
        return function

    def info(self, identifier: str) -> TestInfo:
        """Describe a Test (by label, GUID or version IRI) without inspecting its function."""
        function = self.lookup(identifier)
        meta = metadata_of(function)
        parameters = signature(function).parameters
        declared = []
        for name, annotation in arguments(function):
            default = parameters[name].default
            required = default is SignatureParameter.empty
            declared.append(
                ArgumentInfo(
                    name,
                    type(annotation).__name__,
                    annotation.term,
                    required,
                    None if required else default,
                    getattr(annotation, "aggregates", None),
                )
            )
        return TestInfo(
            meta.kind,
            meta.label,
            meta.guid,
            meta.version,
            meta.specification,
            meta.resource_type,
            tuple(declared),
            self._requires.get(meta.label, ()),
            meta.datasets,
        )

    def unimplemented(self) -> list[StandardTest]:
        """The standard's Tests (packaged list of 254) that this registry does not implement."""
        return [test for test in standard_tests() if test.label not in self._tests]

    def run_test(
        self,
        identifier: str,
        record: Mapping[str, str | None],
        parameters: Mapping[str, str | None] | None = None,
    ) -> DQResponse[Any]:
        """Run a SingleRecord Test on one record and return its Response.

        ``record`` maps Darwin Core terms (``"dwc:eventDate"``) to strings or
        ``None``; only the terms the Test declares are read, and a missing term
        is ``None``. Values are passed as given: the Test itself evaluates
        Empty. ``parameters`` maps BDQ terms to values; an Empty value leaves
        the default. The inputs are not changed. This adds no workflow:
        ordering, aggregation and applying Amendments belong to the caller.
        An unknown identifier or parameter term, or a Parameter term in
         ``record``, raises, as it is a caller error.
        """
        function = self.lookup(identifier)
        info = self.info(identifier)
        if info.resource_type != "SingleRecord":
            raise TypeError(f"{info.label} is a {info.resource_type} Test; it takes Responses")
        given = dict(parameters or {})
        unknown = set(given) - set(info.terms("Parameter"))
        if unknown:
            raise ValueError(f"{info.label} has no parameter {', '.join(sorted(unknown))}")
        misplaced = set(record) & set(info.terms("Parameter"))
        if misplaced:
            raise ValueError(
                f"{info.label}: {', '.join(sorted(misplaced))} is a parameter, "
                "pass it in parameters, not in the record"
            )
        kwargs: dict[str, str | None] = {}
        for argument in info.arguments:
            if argument.role == "Parameter":
                value = given.get(argument.term)
                if value is not None and not is_empty(value):
                    kwargs[argument.name] = value
            else:
                kwargs[argument.name] = record.get(argument.term)
        return cast(DQResponse[Any], function(**kwargs))

    def run_measure(
        self,
        identifier: str,
        responses: Iterable[DQResponse[Any] | SourcedResponse],
    ) -> DQResponse[Any]:
        """Run a MultiRecord Measure on its typed record-level Responses.

        Bare Responses have the Measure's declared upstream as their implicit
        source. SourcedResponse envelopes additionally validate that source
        and can carry record identities for duplicate detection. Collection
        validation errors are caller/binding errors and raise
        ``ResponseCollectionError``; they are not scientific Measure results.
        """
        info = self.info(identifier)
        if info.resource_type != "MultiRecord" or info.kind != "Measure":
            raise TypeError(f"{info.label} is not a MultiRecord Measure")
        if len(info.arguments) != 1 or info.arguments[0].aggregates is None:
            raise ValueError(f"{info.label} has no single aggregated Response input")
        function = self.lookup(identifier)
        return cast(DQResponse[Any], function(**{info.arguments[0].name: responses}))

    def to_rdf(self) -> "Graph":
        """Describe the tests in the bdqffdq structure that bdq-generate reads.

        The graph holds, for each test, the term (typed, labelled, versioned,
        owl:sameAs its urn:uuid), its Method and Specification with the
        expected response, the Arguments carrying parameter defaults, and the
        ActedUpon and Consulted information elements. It describes what this
        framework knows; it is not the complete TDWG test graph.
        """
        from rdflib import Graph
        from rdflib.namespace import DCTERMS, OWL

        graph = Graph()
        graph.bind("bdqtest", BDQTEST_IRI)
        graph.bind("dcterms", DCTERMS)
        graph.bind("owl", OWL)
        for prefix, namespace in PREFIXES.items():
            graph.bind(prefix, namespace)
        for function in self:
            self._describe(graph, function)
        return graph

    @staticmethod
    def _term(term: str) -> "URIRef":
        from rdflib import URIRef

        prefix, separator, local = term.partition(":")
        if not separator or prefix not in PREFIXES:
            raise ValueError(f"No namespace known for term {term!r}")
        return URIRef(PREFIXES[prefix] + local)

    def _describe(self, graph: "Graph", function: Callable[..., Any]) -> None:
        from rdflib import RDF, RDFS, BNode, Literal, URIRef
        from rdflib.namespace import DCTERMS, OWL, Namespace

        FFDQ, BDQTEST = Namespace(FFDQ_IRI), Namespace(BDQTEST_IRI)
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
                aggregates = getattr(annotation, "aggregates", None)
                if aggregates:
                    graph.add((element, FFDQ.aggregatesResponsesFrom, BDQTEST[aggregates]))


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
        registry.update(published)
    return registry
