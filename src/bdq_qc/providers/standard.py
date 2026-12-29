"""The standard execution context: known cached live providers, by name.

Arbitrary-dataset evaluation uses live source authorities. :func:`standard_context`
builds a :class:`~bdq_qc.ffdq.Context` of :class:`HttpProvider` objects, each
owning one bounded single-flight cache (never wrapped in another cache).
Construction performs no network I/O. Domain steps add their providers with
:func:`register_standard_provider`. Build one context per worker process.

A Test that is not bound to a context needs none of this: it calls
:func:`default_provider`, which builds the named provider on first use and
shares it for the life of the process. No request is sent until a Test needs one.

Development validation uses :func:`replay_context` instead: strict recorded
responses with no network fallback. It is not an offline mode for datasets.
"""

import contextlib
import threading
from collections.abc import Callable, Iterable, Iterator, Mapping
from pathlib import Path
from typing import Any

from bdq_qc.ffdq.context import ConfigurationError, Context, Provider

from .http import HttpProvider, accepting
from .recorded import ReplayProvider

GBIF_VOCABULARIES = "gbif-vocabularies"
GBIF_RANK_VOCABULARY = "gbif-rank-vocabulary"
CATALOGUE_OF_LIFE = "catalogue-of-life"
GBIF_SPECIES = "gbif-species"
WORMS = "worms"
IRMNG = "irmng"
GETTY_TGN = "getty-tgn"
IPNI = "ipni"
GLOBAL_NAMES_PARSER = "global-names-parser"
ANNOSYS = "annosys"
GBIF_OCCURRENCES = "gbif-occurrences"
WEB_ANNOTATION = "web-annotation"

_USER_AGENT = "py_bdq_qc (https://github.com/FilteredPush/py_bdq_qc)"

_WEB_ANNOTATION_ACCEPT = (
    'application/ld+json; profile="http://www.w3.org/ns/anno.jsonld", '
    "application/ld+json, application/json"
)

# A builder receives the provider name and the HttpProvider options given to
# standard_context (transport, timeout, retries, backoff, sleep, cache).
ProviderBuilder = Callable[..., Provider]

_lock = threading.Lock()
_builders: dict[str, ProviderBuilder] = {}


def _http_builder(name: str, **options: Any) -> Provider:
    return HttpProvider(name, "live", **options)


def _col_builder(name: str, **options: Any) -> Provider:
    # ChecklistBank asks for slow crawling: at most one request a second
    options.setdefault("min_interval", 1.0)
    return HttpProvider(name, "live", **options)


def _getty_builder(name: str, **options: Any) -> Provider:
    # Java's client starts at most ten requests a second
    options.setdefault("min_interval", 0.1)
    return HttpProvider(name, "live", **options)


def _json_builder(timeout: float, accept: str, user_agent: str | None = None) -> ProviderBuilder:
    # Java's clients wait 30 s (AnnoSys, GBIF) or 15 s (Web Annotation) and ask for JSON
    def build(name: str, **options: Any) -> Provider:
        options.setdefault("timeout", timeout)
        options.setdefault("transport", accepting(accept, user_agent))
        return HttpProvider(name, "live", **options)

    return build


def register_standard_provider(
    name: str, builder: ProviderBuilder | None = None, *, replace: bool = False
) -> None:
    """Make ``name`` available to :func:`standard_context`.

    ``builder(name, **options)`` returns a provider and must not contact any
    service. The default builder makes an :class:`HttpProvider` with dataset
    ``"live"``. Registering a name twice is an error unless ``replace`` is true.
    """
    if not name:
        raise ValueError("a provider name is required")
    with _lock:
        if name in _builders and not replace:
            raise ValueError(f"standard provider {name!r} is already registered")
        _builders[name] = builder if builder is not None else _http_builder


def standard_provider_names() -> tuple[str, ...]:
    """The sorted names :func:`standard_context` can build."""
    with _lock:
        return tuple(sorted(_builders))


def standard_context(
    providers: Iterable[str] | None = None,
    *,
    extra: Mapping[str, Provider] | None = None,
    **options: Any,
) -> Context:
    """A context of cached live providers for arbitrary-dataset execution.

    ``providers`` selects registered names (all of them if omitted); an
    unknown name raises :class:`ConfigurationError`. ``extra`` adds or
    overrides providers you built yourself. The remaining keyword options go
    to each :class:`HttpProvider` (``transport``, ``timeout``, ``retries``,
    ``backoff``, ``sleep``, ``cache``); pass ``transport=`` a fake in tests.
    No request is sent here. To check that a set of Tests is covered, use
    ``Registry.missing_providers(context, labels)``.
    """
    with _lock:
        known = dict(_builders)
    names = list(known) if providers is None else list(dict.fromkeys(providers))
    unknown = [n for n in names if n not in known]
    if unknown:
        raise ConfigurationError(
            f"unknown standard provider(s): {', '.join(unknown)} "
            f"(known: {', '.join(sorted(known)) or 'none'})"
        )
    built: dict[str, Provider] = {n: known[n](n, **options) for n in names}
    built.update(extra or {})
    return Context(built)


_defaults: dict[str, Provider] = {}
_default_options: dict[str, Any] = {}


def default_provider(name: str) -> Provider:
    """The process-wide cached live provider ``name`` (built on first use, no I/O).

    This is what a Test not bound to a context consults. It raises
    :class:`ConfigurationError` only for a name with no registered client.
    """
    with _lock:
        found = _defaults.get(name)
        if found is not None:
            return found
        builder = _builders.get(name)
        if builder is None:
            known = ", ".join(sorted(_builders)) or "none"
            raise ConfigurationError(
                f"no client for provider {name!r} in this library (known: {known})"
            )
        built = _defaults[name] = builder(name, **_default_options)
        return built


@contextlib.contextmanager
def default_providers_override(**options: Any) -> Iterator[None]:
    """Build the default providers with ``options`` (such as ``transport=``) inside the block.

    For tests that exercise the unbound path without a network; the default
    providers are discarded on entry and exit. Not for production use.
    """
    global _default_options
    with _lock:
        saved = _default_options
        _default_options = dict(options)
        _defaults.clear()
    try:
        yield
    finally:
        with _lock:
            _default_options = saved
            _defaults.clear()


def replay_context(fixtures: Mapping[str, str | Path]) -> Context:
    """A strict replay context for development validation: ``{name: fixture file}``.

    An unrecorded request raises ``UnrecordedRequest``; there is no fallback.
    """
    return Context({name: ReplayProvider.from_file(path) for name, path in fixtures.items()})


register_standard_provider(GBIF_VOCABULARIES)
register_standard_provider(GBIF_RANK_VOCABULARY)
register_standard_provider(CATALOGUE_OF_LIFE, _col_builder)
register_standard_provider(GBIF_SPECIES)
register_standard_provider(WORMS)
register_standard_provider(IRMNG)
register_standard_provider(GETTY_TGN, _getty_builder)
register_standard_provider(IPNI, _json_builder(15.0, "application/json", _USER_AGENT))
register_standard_provider(
    GLOBAL_NAMES_PARSER, _json_builder(15.0, "application/json", _USER_AGENT)
)
register_standard_provider(ANNOSYS, _json_builder(30.0, "application/json"))
register_standard_provider(GBIF_OCCURRENCES, _json_builder(30.0, "application/json"))
register_standard_provider(WEB_ANNOTATION, _json_builder(15.0, _WEB_ANNOTATION_ACCEPT))
