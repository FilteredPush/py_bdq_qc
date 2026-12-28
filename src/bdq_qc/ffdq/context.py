"""Execution context: the providers a Test may consult.

The standard's Test signature carries only Information Elements and
Parameters, so authority clients, vocabularies and caches reach a Test through
a :class:`Context` that is fixed when a registry is bound
(:meth:`bdq_qc.ffdq.Registry.bind`). A context is immutable and holds no
mutable state itself; providers own their caches and document their thread
safety. There is no module-level context.

A Test that is not bound to a context is not unconfigured: it resolves its own
cached live provider on first use (:func:`bdq_qc.providers.default_provider`).
Binding a context is a strict override for development and embedding.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any, Protocol, runtime_checkable


class ConfigurationError(Exception):
    """Invalid library configuration (for example a missing provider).

    Raised, never converted to a Response: it is detected before a Test can
    give a meaningful answer and must be fixed by whoever builds the context.
    """


class ServiceUnavailable(Exception):
    """An external resource could not be reached or answered with a failure.

    Tests turn this into ``EXTERNAL_PREREQUISITES_NOT_MET``; a service failure
    is never a scientific negative.
    """


class UnrecordedRequest(LookupError):
    """A replay provider was asked for a request that was not recorded.

    Deliberately not a :class:`ServiceUnavailable`: replay must fail loudly,
    never fall back to the network or look like an outage.
    """


@dataclass(frozen=True)
class Request:
    """A provider request: a method, an address and sorted query parameters."""

    url: str
    params: tuple[tuple[str, str], ...] = ()
    method: str = "GET"

    @classmethod
    def of(
        cls, url: str, params: Mapping[str, str] | None = None, method: str = "GET"
    ) -> "Request":
        return cls(url, tuple(sorted((params or {}).items())), method)

    @property
    def key(self) -> str:
        """A stable text key for fixtures and caches."""
        query = "&".join(f"{name}={value}" for name, value in self.params)
        return f"{self.method} {self.url}" + (f"?{query}" if query else "")


@dataclass(frozen=True)
class Response:
    """A provider answer: an HTTP-style status and a text body."""

    status: int
    body: str = ""

    def json(self) -> Any:
        import json

        return json.loads(self.body)


@runtime_checkable
class Provider(Protocol):
    """The interface of an authority provider.

    ``authority`` and ``dataset`` identify the source and its version or
    dataset key (for example a ChecklistBank key); they are part of every
    cache key. ``fetch`` returns a :class:`Response` for any answer the
    service gave, including "not found", and raises :class:`ServiceUnavailable`
    when no answer could be obtained. Implementations must be thread-safe and
    constructible independently in every worker process. ``fetch_many`` is an
    optional bulk capability for cache warming; the default fetches one by one.
    """

    authority: str
    dataset: str

    def fetch(self, request: Request) -> Response: ...


@dataclass(frozen=True)
class Context:
    """The providers available to Tests, by name.

    A bound context (the default) supplies exactly its ``providers``: a name it
    lacks raises :class:`ConfigurationError`, with no fallback to the network.
    The unbound context supplies each name from the library's own cached live
    providers, built lazily and shared by the process.
    """

    providers: Mapping[str, Provider] = field(default_factory=dict)
    bound: bool = True

    @classmethod
    def unbound(cls) -> "Context":
        """The context of a Test nobody bound: it resolves its own live providers."""
        return cls({}, bound=False)

    def provider(self, name: str) -> Provider:
        if not self.bound:
            from bdq_qc.providers.standard import default_provider

            return default_provider(name)
        try:
            return self.providers[name]
        except KeyError:
            known = ", ".join(sorted(self.providers)) or "none"
            raise ConfigurationError(
                f"no provider {name!r} in the context (configured: {known})"
            ) from None
