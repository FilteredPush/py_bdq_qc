"""Step 1b: an external consumer drives a provider-dependent stub Test through a bound registry."""

import json
import multiprocessing

import pytest

import mini_runner
import stub_provider_tests as stub
from bdq_qc.ffdq import (
    ComplianceValue,
    ConfigurationError,
    Context,
    Request,
    Response,
    ResultState,
    ServiceUnavailable,
)
from bdq_qc.providers import RecordingProvider

NAMES = ["Puma concolor", "Nonesuch name", "", "Puma concolor", " ", None, "Nonesuch name"]
RECORDS = [{"dwc:scientificName": n, "dwc:kingdom": "ignored"} for n in NAMES]


class FakeAuthority:
    authority, dataset = "stub", "2026"

    def fetch(self, request):
        known = dict(request.params)["name"] == "Puma concolor"
        return Response(200, json.dumps({"found": known}))


@pytest.fixture(scope="module")
def fixture(tmp_path_factory):
    recorder = RecordingProvider(FakeAuthority())
    for name in ("Puma concolor", "Nonesuch name"):
        recorder.fetch(Request.of(stub.LOOKUP_URL, {"name": name}))
    path = tmp_path_factory.mktemp("fixtures") / "stub.json"
    recorder.save(path)
    return str(path)


SPEC = "stub_provider_tests:bound_registry"


def test_unbound_registry_has_metadata_but_no_provider():
    registry = stub.unbound_registry()
    assert registry.info(stub.LABEL).terms("ActedUpon") == ("dwc:scientificName",)
    with pytest.raises(ConfigurationError):
        registry.run_test(stub.LABEL, {"dwc:scientificName": "Puma concolor"})


def test_bound_registry_keeps_the_signature_and_leaves_the_original_unbound(fixture):
    unbound = stub.unbound_registry()
    bound = stub.bound_registry(fixture)
    assert bound.info(stub.LABEL) == unbound.info(stub.LABEL)
    assert bound.context is not None and unbound.context is None
    assert bound.find(stub.LABEL) is not unbound.find(stub.LABEL)


def test_responses_by_status(fixture):
    registry = stub.bound_registry(fixture)

    def run(name):
        return registry.run_test(stub.LABEL, {"dwc:scientificName": name})

    assert run("Puma concolor").result is ComplianceValue.COMPLIANT
    assert run("Nonesuch name").result is ComplianceValue.NOT_COMPLIANT
    assert run("\x00 ").status is ResultState.INTERNAL_PREREQUISITES_NOT_MET


def test_service_outage_gives_external_prerequisites_not_met():
    class Down(FakeAuthority):
        def fetch(self, request):
            raise ServiceUnavailable("connection refused")

    registry = stub.unbound_registry().bind(Context({"authority": Down()}))
    response = registry.run_test(stub.LABEL, {"dwc:scientificName": "Puma concolor"})
    assert response.status is ResultState.EXTERNAL_PREREQUISITES_NOT_MET
    assert response.result is None and "connection refused" in response.comment


def test_fault_injection_gives_a_diagnostic_not_a_result(fixture):
    class Broken(FakeAuthority):
        def fetch(self, request):
            raise ValueError("garbage")

    registry = stub.unbound_registry().bind(Context({"authority": Broken()}))
    response = registry.run_test(stub.LABEL, {"dwc:scientificName": "x"})
    assert response.status is ResultState.INTERNAL_PREREQUISITES_NOT_MET and response.result is None
    assert "garbage" in response.comment
    # An unrecorded request through replay is loud, not an outage.
    replay = stub.bound_registry(fixture).run_test(stub.LABEL, {"dwc:scientificName": "Unseen"})
    assert replay.status is ResultState.INTERNAL_PREREQUISITES_NOT_MET
    assert "no recorded response" in replay.comment


def test_missing_provider_is_a_configuration_error():
    registry = stub.unbound_registry().bind(Context({}))
    with pytest.raises(ConfigurationError, match="no provider 'authority'"):
        registry.run_test(stub.LABEL, {"dwc:scientificName": "x"})


def test_undeclared_record_fields_never_change_the_response(fixture):
    registry = stub.bound_registry(fixture)
    base = registry.run_test(stub.LABEL, {"dwc:scientificName": "Puma concolor"})
    for extra in ({"dwc:kingdom": "Animalia"}, {"dwc:year": "1999", "dwc:country": "AU"}):
        assert (
            registry.run_test(stub.LABEL, {"dwc:scientificName": "Puma concolor", **extra}) == base
        )


@pytest.mark.parametrize("distinct", [False, True])
def test_parallel_modes_equal_sequential(fixture, distinct):
    expected = mini_runner.run(stub.LABEL, RECORDS, SPEC, fixture)
    assert [r.result for r in expected][:2] == [
        ComplianceValue.COMPLIANT,
        ComplianceValue.NOT_COMPLIANT,
    ]
    assert mini_runner.run(stub.LABEL, RECORDS, SPEC, fixture, distinct=distinct) == expected
    assert (
        mini_runner.run(stub.LABEL, RECORDS, SPEC, fixture, "threads", distinct=distinct, workers=4)
        == expected
    )
    for method in ("spawn", "fork"):
        if method not in multiprocessing.get_all_start_methods():
            continue
        got = mini_runner.run(
            stub.LABEL, RECORDS, SPEC, fixture, "processes", method, distinct=distinct
        )
        assert got == expected, method
