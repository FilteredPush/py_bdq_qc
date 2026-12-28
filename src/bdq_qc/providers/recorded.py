"""Recorded service responses: a recording wrapper and a replay provider.

Fixture files are JSON, versioned, and written with sorted keys so that a
re-recording gives a reviewable diff. They hold request/response pairs only.
"""

import json
import threading
from collections.abc import Iterable
from pathlib import Path

from bdq_qc.ffdq.context import Provider, Request, Response, ServiceUnavailable, UnrecordedRequest

FORMAT = "bdq-qc-fixture"
VERSION = 1


def _request_dict(request: Request) -> dict[str, object]:
    return {
        "method": request.method,
        "url": request.url,
        "params": [list(p) for p in request.params],
    }


class ReplayProvider:
    """Answer from recorded pairs; an unrecorded request raises ``UnrecordedRequest``.

    A recorded ``ServiceUnavailable`` (status 0) is replayed as that failure,
    so outage handling can be tested from a fixture. Read-only and thread-safe.
    """

    def __init__(self, authority: str, dataset: str, entries: Iterable[tuple[Request, Response]]):
        self.authority, self.dataset = authority, dataset
        self._entries = {request.key: response for request, response in entries}

    @classmethod
    def from_file(cls, path: str | Path) -> "ReplayProvider":
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        if data.get("format") != FORMAT or data.get("version") != VERSION:
            raise ValueError(f"{path} is not a {FORMAT} version {VERSION} fixture")
        entries = [
            (
                Request(
                    e["request"]["url"],
                    tuple(map(tuple, e["request"]["params"])),
                    e["request"]["method"],
                ),
                Response(e["response"]["status"], e["response"]["body"]),
            )
            for e in data["entries"]
        ]
        return cls(data["authority"], data["dataset"], entries)

    def fetch(self, request: Request) -> Response:
        try:
            response = self._entries[request.key]
        except KeyError:
            raise UnrecordedRequest(
                f"{self.authority}/{self.dataset}: no recorded response for {request.key}"
            ) from None
        if response.status == 0:
            raise ServiceUnavailable(f"{self.authority}: recorded outage")
        return response


class RecordingProvider:
    """Wrap a live provider and capture its request/response pairs.

    Call :meth:`save` after a run to write the fixture. Thread-safe.
    """

    def __init__(self, inner: Provider, recorded_on: str = ""):
        self.authority, self.dataset = inner.authority, inner.dataset
        self.recorded_on = recorded_on
        self._inner = inner
        self._pairs: dict[str, tuple[Request, Response]] = {}
        self._lock = threading.Lock()

    def fetch(self, request: Request) -> Response:
        try:
            response = self._inner.fetch(request)
        except ServiceUnavailable:
            response = Response(0, "")
            with self._lock:
                self._pairs.setdefault(request.key, (request, response))
            raise
        with self._lock:
            self._pairs.setdefault(request.key, (request, response))
        return response

    def save(self, path: str | Path) -> None:
        with self._lock:
            pairs = sorted(self._pairs.items())
        data = {
            "format": FORMAT,
            "version": VERSION,
            "authority": self.authority,
            "dataset": self.dataset,
            "recorded_on": self.recorded_on,
            "entries": [
                {
                    "request": _request_dict(request),
                    "response": {"status": response.status, "body": response.body},
                }
                for _, (request, response) in pairs
            ],
        }
        Path(path).write_text(json.dumps(data, indent=1, sort_keys=True) + "\n", encoding="utf-8")


class CachedProvider:
    """Add a thread-safe single-flight cache in front of any provider."""

    def __init__(self, inner: Provider, cache: "object | None" = None):
        from .cache import LRUCache

        self.authority, self.dataset = inner.authority, inner.dataset
        self._inner = inner
        self.cache = cache if isinstance(cache, LRUCache) else LRUCache()

    def fetch(self, request: Request) -> Response:
        key = (self.authority, self.dataset, request.key)
        result: Response = self.cache.get_or_compute(key, lambda: self._inner.fetch(request))
        return result
