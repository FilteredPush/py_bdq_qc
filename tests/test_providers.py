"""Step 1b: context binding, providers, cache and single flight, recording and replay."""

import json
import threading
import time

import pytest

from bdq_qc.ffdq import (
    ConfigurationError,
    Context,
    Request,
    Response,
    ServiceUnavailable,
    UnrecordedRequest,
)
from bdq_qc.providers import (
    CachedProvider,
    HttpProvider,
    LRUCache,
    RecordingProvider,
    ReplayProvider,
    redacted,
)

# --- cache ---------------------------------------------------------------------------------


def test_lru_evicts_least_recently_used():
    cache = LRUCache(maxsize=2)
    for key in "ab":
        cache.get_or_compute(key, lambda key=key: key.upper())
    cache.get_or_compute("a", lambda: "never")  # a is now most recent
    cache.get_or_compute("c", lambda: "C")
    assert len(cache) == 2
    assert cache.get_or_compute("a", lambda: "recomputed") == "A"
    assert cache.get_or_compute("b", lambda: "recomputed") == "recomputed"
    with pytest.raises(ValueError):
        LRUCache(maxsize=0)


def test_single_flight_runs_one_computation_under_concurrency():
    cache = LRUCache()
    calls, release = [], threading.Event()

    def slow():
        calls.append(1)
        release.wait(5)
        return "answer"

    results = []
    threads = [
        threading.Thread(target=lambda: results.append(cache.get_or_compute("k", slow)))
        for _ in range(16)
    ]
    for thread in threads:
        thread.start()
    time.sleep(0.2)
    release.set()
    for thread in threads:
        thread.join(5)
    assert results == ["answer"] * 16 and len(calls) == 1


def test_service_failure_is_cached_briefly_and_other_errors_are_not():
    now = [0.0]
    cache = LRUCache(failure_ttl=10, clock=lambda: now[0])
    attempts = []

    def failing():
        attempts.append(1)
        raise ServiceUnavailable("down")

    for _ in range(3):
        with pytest.raises(ServiceUnavailable):
            cache.get_or_compute("k", failing)
    assert len(attempts) == 1
    now[0] = 11.0
    with pytest.raises(ServiceUnavailable):
        cache.get_or_compute("k", failing)
    assert len(attempts) == 2

    def broken():
        attempts.append(1)
        raise RuntimeError("defect")

    for _ in range(2):
        with pytest.raises(RuntimeError):
            cache.get_or_compute("x", broken)
    assert len(attempts) == 4


def test_waiting_threads_see_the_leaders_failure():
    cache = LRUCache()
    release, errors = threading.Event(), []

    def failing():
        release.wait(5)
        raise ServiceUnavailable("down")

    def ask():
        try:
            cache.get_or_compute("k", failing)
        except ServiceUnavailable as error:
            errors.append(error)

    threads = [threading.Thread(target=ask) for _ in range(5)]
    for thread in threads:
        thread.start()
    time.sleep(0.2)
    release.set()
    for thread in threads:
        thread.join(5)
    assert len(errors) == 5


# --- HTTP provider -------------------------------------------------------------------------

REQUEST = Request.of(
    "https://authority.example.org/x", {"name": "Puma concolor", "apikey": "SECRET"}
)


def _http(responses, **options):
    sequence, sleeps = list(responses), []

    def transport(request, timeout):
        assert timeout == options.get("timeout", 10.0)
        item = sequence.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    provider = HttpProvider("A", "d1", transport=transport, sleep=sleeps.append, **options)
    return provider, sequence, sleeps


def test_http_retries_then_succeeds_with_backoff():
    provider, left, sleeps = _http([TimeoutError("slow"), Response(503), Response(200, "{}")])
    assert provider.fetch(REQUEST) == Response(200, "{}")
    assert left == [] and sleeps == [0.5, 1.0]


def test_http_gives_up_after_bounded_retries():
    provider, left, _ = _http([Response(500)] * 5, retries=2)
    with pytest.raises(ServiceUnavailable, match="status 500"):
        provider.fetch(REQUEST)
    assert len(left) == 2  # three attempts only
    with pytest.raises(ServiceUnavailable):  # the failure is cached, no new attempts
        provider.fetch(REQUEST)
    assert len(left) == 2


def test_http_not_found_is_an_answer_and_answers_are_cached():
    provider, left, _ = _http([Response(404, "no")])
    assert provider.fetch(REQUEST).status == 404
    assert provider.fetch(REQUEST).status == 404 and left == []


def test_http_options_are_validated_and_secrets_are_redacted():
    with pytest.raises(ValueError):
        HttpProvider("A", "d", timeout=0)
    assert "SECRET" not in redacted(REQUEST) and "Puma concolor" in redacted(REQUEST)


# --- recording and replay ------------------------------------------------------------------


class Live:
    authority, dataset = "A", "d1"

    def fetch(self, request):
        if "down" in request.key:
            raise ServiceUnavailable("down")
        return Response(200, json.dumps({"key": request.key}))


def test_recording_round_trips_through_replay(tmp_path):
    recorder = RecordingProvider(Live(), recorded_on="2026-12-28")
    ok, down = Request.of("https://x/y", {"q": "a"}), Request.of("https://x/down")
    answer = recorder.fetch(ok)
    with pytest.raises(ServiceUnavailable):
        recorder.fetch(down)
    path = tmp_path / "fixture.json"
    recorder.save(path)
    assert json.loads(path.read_text(encoding="utf-8"))["version"] == 1
    replay = ReplayProvider.from_file(path)
    assert (replay.authority, replay.dataset) == ("A", "d1")
    assert replay.fetch(ok) == answer
    with pytest.raises(ServiceUnavailable):
        replay.fetch(down)


def test_replay_fails_loudly_on_an_unrecorded_request(tmp_path):
    path = tmp_path / "fixture.json"
    RecordingProvider(Live()).save(path)
    with pytest.raises(UnrecordedRequest, match="no recorded response"):
        ReplayProvider.from_file(path).fetch(Request.of("https://x/new"))
    assert not issubclass(UnrecordedRequest, ServiceUnavailable)


def test_replay_rejects_a_foreign_file(tmp_path):
    path = tmp_path / "other.json"
    path.write_text('{"format": "other"}', encoding="utf-8")
    with pytest.raises(ValueError, match="not a bdq-qc-fixture"):
        ReplayProvider.from_file(path)


def test_cached_provider_asks_the_inner_provider_once():
    calls = []

    class Counting(Live):
        def fetch(self, request):
            calls.append(request.key)
            return super().fetch(request)

    provider = CachedProvider(Counting())
    for _ in range(3):
        provider.fetch(Request.of("https://x/y"))
    assert len(calls) == 1


# --- context -------------------------------------------------------------------------------


def test_context_errors_are_configuration_errors():
    with pytest.raises(ConfigurationError, match="no client"):
        Context.unbound().provider("authority")  # the library has no such client
    with pytest.raises(ConfigurationError, match=r"configured: other"):
        Context({"other": Live()}).provider("authority")
    assert Context({"authority": Live()}).provider("authority").authority == "A"
