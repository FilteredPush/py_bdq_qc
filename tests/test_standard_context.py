"""Standard provider context and preflight: public-API tests with fake transports."""

import json
import subprocess
import sys
import threading
from pathlib import Path

import pytest

from bdq_qc.ffdq import ConfigurationError, Context, Request, Response, UnrecordedRequest, discover
from bdq_qc.metadata.vocabulary import GBIF_VOCABULARIES
from bdq_qc.providers import (
    HttpProvider,
    default_provider,
    default_providers_override,
    register_standard_provider,
    replay_context,
    standard_context,
    standard_provider_names,
)
from bdq_qc.providers import standard as standard_module

FIXTURE = Path(__file__).parent / "fixtures" / "gbif_vocabularies.json"
VOCAB_LABEL = "VALIDATION_ESTABLISHMENTMEANS_STANDARD"
LOCAL_LABEL = "VALIDATION_DCTYPE_STANDARD"
ALL_PROVIDERS = (
    "annosys",
    "catalogue-of-life",
    "gbif-occurrences",
    "gbif-rank-vocabulary",
    GBIF_VOCABULARIES,
    "getty-tgn",
    "web-annotation",
    "worms",
)


def refuse(request, timeout):
    raise AssertionError("no request may be sent here")


def test_standard_names_include_gbif_and_match_metadata():
    assert GBIF_VOCABULARIES in standard_provider_names()
    assert standard_module.GBIF_VOCABULARIES == GBIF_VOCABULARIES


def test_construction_and_discovery_do_no_io():
    context = standard_context(transport=refuse)
    registry = discover().bind(context)
    assert registry.missing_providers() == ()
    provider = context.provider(GBIF_VOCABULARIES)
    assert isinstance(provider, HttpProvider)


def test_each_context_owns_its_providers_and_caches():
    first, second = standard_context(), standard_context()
    assert first.provider(GBIF_VOCABULARIES) is not second.provider(GBIF_VOCABULARIES)
    assert first.provider(GBIF_VOCABULARIES).cache is not second.provider(GBIF_VOCABULARIES).cache


def test_unknown_standard_provider_is_a_configuration_error():
    with pytest.raises(ConfigurationError, match="nonesuch"):
        standard_context(["nonesuch"])


def test_factory_is_extensible_and_rejects_duplicates():
    name = "test-extension-provider"
    try:
        register_standard_provider(name)
        with pytest.raises(ValueError):
            register_standard_provider(name)
        context = standard_context([name], transport=refuse, retries=0)
        assert context.provider(name).authority == name
        assert tuple(context.providers) == (name,)
    finally:
        standard_module._builders.pop(name, None)


def test_extra_providers_override():
    sentinel = HttpProvider(GBIF_VOCABULARIES, "mine", transport=refuse)
    context = standard_context([], extra={GBIF_VOCABULARIES: sentinel})
    assert context.provider(GBIF_VOCABULARIES) is sentinel


def test_required_providers_are_public_metadata():
    registry = discover()
    info = registry.info(VOCAB_LABEL)
    assert info.providers == (GBIF_VOCABULARIES,)
    assert registry.info(LOCAL_LABEL).providers == ()
    assert registry.required_providers([LOCAL_LABEL]) == ()
    assert registry.required_providers([VOCAB_LABEL, LOCAL_LABEL]) == (GBIF_VOCABULARIES,)
    assert registry.required_providers() == ALL_PROVIDERS
    assert registry.bind(Context({})).info(VOCAB_LABEL).providers == (GBIF_VOCABULARIES,)
    with pytest.raises(KeyError):
        registry.required_providers(["NO_SUCH_TEST"])


def test_missing_provider_diagnostics():
    registry = discover()
    assert registry.missing_providers(Context({}), [VOCAB_LABEL]) == (GBIF_VOCABULARIES,)
    assert registry.missing_providers(Context({}), [LOCAL_LABEL]) == ()
    # unbound: the library supplies a live client for every provider it knows
    assert registry.missing_providers(Context.unbound()) == ()
    assert registry.missing_providers() == ()
    assert registry.missing_providers(standard_context(transport=refuse)) == ()
    with pytest.raises(ConfigurationError, match=GBIF_VOCABULARIES):
        registry.check_providers(Context({}))
    registry.check_providers(standard_context(transport=refuse))


def test_unbound_tests_use_default_providers_and_bound_ones_are_strict():
    registry = discover()
    sent = []

    def transport(request, timeout):
        sent.append(request)
        return Response(200, "{}")

    with default_providers_override(transport=transport, retries=0):
        assert default_provider(GBIF_VOCABULARIES) is default_provider(GBIF_VOCABULARIES)
        assert sent == []
        registry.run_test(VOCAB_LABEL, {"dwc:establishmentMeans": "native"})
        assert sent
    with pytest.raises(ConfigurationError, match="no provider"):
        registry.bind(Context({})).run_test(VOCAB_LABEL, {"dwc:establishmentMeans": "native"})


def concept_page(names):
    body = {
        "offset": 0,
        "limit": 1000,
        "endOfRecords": True,
        "results": [{"name": n, "deprecated": None, "labels": {}} for n in names],
    }
    return Response(200, json.dumps(body))


def test_duplicate_requests_coalesce_across_threads():
    calls, gate, started = [], threading.Event(), threading.Event()

    def transport(request, timeout):
        calls.append(request.key)
        started.set()
        gate.wait(5)
        return Response(200, "{}")

    provider = standard_context(transport=transport).provider(GBIF_VOCABULARIES)
    request = Request.of("https://api.gbif.org/v1/vocabularies/X/concepts", {"limit": "1000"})
    results = []
    threads = [
        threading.Thread(target=lambda: results.append(provider.fetch(request))) for _ in range(8)
    ]
    for t in threads:
        t.start()
    assert started.wait(5)
    gate.set()
    for t in threads:
        t.join()
    assert len(calls) == 1 and len(results) == 8
    provider.fetch(request)
    assert len(calls) == 1  # the answer stays cached


def test_failures_are_not_scientific_negatives_and_retry_after_backoff():
    clock = [0.0]
    attempts = []

    def transport(request, timeout):
        attempts.append(1)
        return Response(503, "")

    from bdq_qc.ffdq import ServiceUnavailable
    from bdq_qc.providers import LRUCache

    cache = LRUCache(failure_ttl=30, clock=lambda: clock[0])
    provider = standard_context(
        transport=transport, retries=1, sleep=lambda s: None, cache=cache
    ).provider(GBIF_VOCABULARIES)
    request = Request.of("https://example.org/x")
    for _ in range(2):
        with pytest.raises(ServiceUnavailable):
            provider.fetch(request)
    assert len(attempts) == 2  # second call served from the short failure cache
    clock[0] = 31
    with pytest.raises(ServiceUnavailable):
        provider.fetch(request)
    assert len(attempts) == 4


def test_live_context_runs_a_test_over_a_fake_transport():
    sent = []

    def transport(request, timeout):
        sent.append(request.key)
        return concept_page(["native", "introduced"])

    registry = discover().bind(standard_context(transport=transport))
    first = registry.run_test(VOCAB_LABEL, {"dwc:establishmentMeans": "native"})
    second = registry.run_test(VOCAB_LABEL, {"dwc:establishmentMeans": "introduced"})
    assert first.status.name == second.status.name == "RUN_HAS_RESULT"
    assert first.result.value == "COMPLIANT"
    assert len(sent) == 1  # the vocabulary is fetched once and shared


def test_replay_is_strict_and_isolated_from_live_contexts():
    replay = replay_context({GBIF_VOCABULARIES: FIXTURE})
    registry = discover().bind(replay)
    assert registry.missing_providers() == (
        "annosys",
        "catalogue-of-life",
        "gbif-occurrences",
        "gbif-rank-vocabulary",
        "getty-tgn",
        "web-annotation",
        "worms",
    )
    assert registry.missing_providers(labels=[VOCAB_LABEL]) == ()
    provider = replay.provider(GBIF_VOCABULARIES)
    with pytest.raises(UnrecordedRequest):
        provider.fetch(Request.of("https://example.org/not-recorded"))
    live = standard_context(transport=refuse, retries=0)
    assert live.provider(GBIF_VOCABULARIES) is not provider
    assert not hasattr(live.provider(GBIF_VOCABULARIES), "_entries")


def test_wheel_style_imports_need_no_extras_and_no_network():
    code = (
        "import sys, socket\n"
        "def deny(*a, **k): raise AssertionError('network use')\n"
        "socket.socket.connect = deny\n"
        "from bdq_qc.providers import standard_context, replay_context\n"
        "from bdq_qc.ffdq import discover\n"
        "r = discover().bind(standard_context())\n"
        "assert r.missing_providers() == ()\n"
        "assert 'rdflib' not in sys.modules\n"
    )
    done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
