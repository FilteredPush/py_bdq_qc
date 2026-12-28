"""An HTTP provider with timeouts, bounded retries and a cache."""

import logging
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
    url = request.url
    if request.params:
        url += "?" + urllib.parse.urlencode(request.params)
    http_request = urllib.request.Request(url, method=request.method)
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
    status below 500 except 429) are cached; failures only briefly. Logs show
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
    ) -> None:
        if timeout <= 0 or retries < 0:
            raise ValueError("timeout must be positive and retries not negative")
        self.authority, self.dataset = authority, dataset
        self.timeout, self.retries, self.backoff = timeout, retries, backoff
        self.cache = cache if cache is not None else LRUCache()
        self._transport, self._sleep = transport, sleep

    def fetch(self, request: Request) -> Response:
        response: Response = self.cache.get_or_compute(
            (self.authority, self.dataset, request.key), lambda: self._fetch(request)
        )
        return response

    def _fetch(self, request: Request) -> Response:
        failure = "no attempt"
        for attempt in range(self.retries + 1):
            if attempt:
                self._sleep(self.backoff * 2 ** (attempt - 1))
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
