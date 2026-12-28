"""A bounded, thread-safe cache with single-flight lookups."""

import os
import threading
import time
import weakref
from collections import OrderedDict
from collections.abc import Callable, Hashable
from typing import Any

from bdq_qc.ffdq.context import ServiceUnavailable

_caches: "weakref.WeakSet[LRUCache]" = weakref.WeakSet()


class _Flight:
    def __init__(self) -> None:
        self.done = threading.Event()
        self.value: Any = None
        self.error: BaseException | None = None


class LRUCache:
    """Least-recently-used cache; concurrent identical lookups run once.

    ``get_or_compute(key, compute)`` returns a cached value or calls
    ``compute()`` exactly once however many threads ask for the same key at
    once. Successful values are kept (bounded by ``maxsize``). A
    :class:`ServiceUnavailable` failure is kept for only ``failure_ttl``
    seconds, so a dead service is not hammered but is retried soon; any other
    exception is passed to the callers waiting on that lookup and not kept.
    A cache is owned by one provider or context; it is re-initialised in a
    forked child, and nothing in it needs pickling.
    """

    def __init__(
        self,
        maxsize: int = 100_000,
        failure_ttl: float = 30.0,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if maxsize < 1:
            raise ValueError("maxsize must be at least 1")
        self.maxsize, self.failure_ttl, self._clock = maxsize, failure_ttl, clock
        self.hits = self.misses = 0
        self._reset()
        _caches.add(self)

    def _reset(self) -> None:
        self._lock = threading.Lock()
        self._values: OrderedDict[Hashable, Any] = OrderedDict()
        self._failures: dict[Hashable, tuple[float, ServiceUnavailable]] = {}
        self._flights: dict[Hashable, _Flight] = {}

    def __len__(self) -> int:
        with self._lock:
            return len(self._values)

    def get_or_compute(self, key: Hashable, compute: Callable[[], Any]) -> Any:
        with self._lock:
            if key in self._values:
                self._values.move_to_end(key)
                self.hits += 1
                return self._values[key]
            failure = self._failures.get(key)
            if failure is not None:
                if self._clock() < failure[0]:
                    self.hits += 1
                    raise failure[1]
                del self._failures[key]
            flight = self._flights.get(key)
            leader = flight is None
            if flight is None:
                flight = self._flights[key] = _Flight()
                self.misses += 1
        if not leader:
            flight.done.wait()
            if flight.error is not None:
                raise flight.error
            return flight.value
        try:
            value = compute()
        except BaseException as error:
            flight.error = error
            with self._lock:
                if isinstance(error, ServiceUnavailable):
                    self._failures[key] = (self._clock() + self.failure_ttl, error)
                del self._flights[key]
            flight.done.set()
            raise
        flight.value = value
        with self._lock:
            self._values[key] = value
            while len(self._values) > self.maxsize:
                self._values.popitem(last=False)
            del self._flights[key]
        flight.done.set()
        return value


def _after_fork() -> None:
    for cache in list(_caches):
        cache._reset()


if hasattr(os, "register_at_fork"):
    os.register_at_fork(after_in_child=_after_fork)
