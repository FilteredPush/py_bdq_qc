"""An HTTP provider with timeouts, bounded retries and a cache."""

import logging
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable

from bdq_qc.ffdq.context import Request, Response, ServiceUnavailable

from .cache import LRUCache

logger = logging.getLogger(__name__)

Transport = Callable[[Request, float], Response]
_SECRET = ("key", "token", "secret", "password", "auth")


def urllib_transport(request: Request, timeout: float) -> Response:
    """Send a request with urllib. 4xx/5xx statuses are returned, not raised."""
    return _send(request, timeout, {})


def accepting(accept: str, user_agent: str | None = None) -> Transport:
    """A urllib transport that sends ``Accept: accept`` (for services that negotiate content).

    ``user_agent`` names the client for services that refuse urllib's default.
    """
    headers = {"Accept": accept}
    if user_agent:
        headers["User-Agent"] = user_agent

    def transport(request: Request, timeout: float) -> Response:
        return _send(request, timeout, headers)

    return transport


def _send(request: Request, timeout: float, headers: dict[str, str]) -> Response:
    url = request.url
    if request.params:
        url += "?" + urllib.parse.urlencode(request.params)
    http_request = urllib.request.Request(url, method=request.method, headers=headers)
    try:
        with urllib.request.urlopen(http_request, timeout=timeout) as reply:
            return Response(reply.status, reply.read().decode("utf-8", "replace"))
    except urllib.error.HTTPError as error:
        return Response(error.code, error.read().decode("utf-8", "replace"))


def redacted(request: Request) -> str:
    """The request as text for logs, with credential-like parameter values hidden."""
    params = tuple(
        (n, "***" if any(s in n.lower() for s in _SECRET) else v) for n, v in request.params
    )
    return Request(request.url, params, request.method).key


class HttpProvider:
    """Fetch requests over HTTP for one authority and dataset.

    Thread-safe; construct one per process. Connection errors, timeouts, 429
    and 5xx statuses are retried up to ``retries`` times with exponential
    ``backoff`` and then raise :class:`ServiceUnavailable`. Other statuses,
    including 404, are answers and are returned. Successful answers (any
    status below 500 except 429) are cached; failures only briefly. A positive
    ``min_interval`` spaces the requests that actually leave the process (for
    services that ask for slow crawling). Logs show
    the request with credentials hidden and never the body.
    """

    def __init__(
        self,
        authority: str,
        dataset: str,
        *,
        timeout: float = 10.0,
        retries: int = 2,
        backoff: float = 0.5,
        cache: LRUCache | None = None,
        transport: Transport = urllib_transport,
        sleep: Callable[[float], None] = time.sleep,
        min_interval: float = 0.0,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if timeout <= 0 or retries < 0 or min_interval < 0:
            raise ValueError("timeout must be positive; retries and min_interval not negative")
        self.authority, self.dataset = authority, dataset
        self.timeout, self.retries, self.backoff = timeout, retries, backoff
        self.cache = cache if cache is not None else LRUCache()
        self._transport, self._sleep = transport, sleep
        self._min_interval, self._clock = min_interval, clock
        self._next_send = 0.0
        self._pace_lock = threading.Lock()

    def fetch(self, request: Request) -> Response:
        response: Response = self.cache.get_or_compute(
            (self.authority, self.dataset, request.key), lambda: self._fetch(request)
        )
        return response

    def _pace(self) -> None:
        """Wait so that requests leave at least ``min_interval`` seconds apart."""
        if not self._min_interval:
            return
        with self._pace_lock:
            wait = self._next_send - self._clock()
            if wait > 0:
                self._sleep(wait)
            self._next_send = max(self._clock(), self._next_send) + self._min_interval

    def _fetch(self, request: Request) -> Response:
        failure = "no attempt"
        for attempt in range(self.retries + 1):
            if attempt:
                self._sleep(self.backoff * 2 ** (attempt - 1))
            self._pace()
            try:
                response = self._transport(request, self.timeout)
            except (OSError, TimeoutError) as error:
                failure = f"{type(error).__name__}: {error}"
            else:
                if response.status < 500 and response.status != 429:
                    return response
                failure = f"status {response.status}"
            logger.warning("%s failed (%s), attempt %d", redacted(request), failure, attempt + 1)
        raise ServiceUnavailable(f"{self.authority} unavailable: {failure}")
