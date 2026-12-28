"""Audit of source authorities (#43): each one named in the TG2 validation data, and each
Test's default, reaches its own client through an unbound Test, with no caller configuration.

The rows are a snapshot of every TG2 validation row that names a ``bdqval:sourceAuthority``
plus one row per networked Test that leaves it empty (``tests/data/authority_audit_rows.csv``);
the test cross-checks the snapshot against the real files when the tdwg/bdq checkout exists.
All requests go to a fake transport: nothing here touches the network.
"""

import csv
from pathlib import Path

import pytest

from bdq_qc.ffdq import ConfigurationError, Response, discover
from bdq_qc.ffdq.registry import arguments
from bdq_qc.providers import default_providers_override, standard_provider_names
from bdq_qc.runner import run_row
from bdq_qc.sciname.authority import DEFAULT_AUTHORITY, Kind, parse_source

SNAPSHOT = Path(__file__).parent / "data" / "authority_audit_rows.csv"
IMPLEMENTERS = Path(__file__).resolve().parents[2] / "bdq/tg2/_review/docs/guide/implementers"
INVALID = "https://invalid/invalidservice"
COLUMN = "bdqval:sourceAuthority"

# Where each named authority is asked: (substring of the request URL)
NAMED = {
    "CatalogOfLife:Latest": "api.checklistbank.org/dataset/3LR/",
    "CatalogOfLife:317037": "api.checklistbank.org/dataset/317037/",
    "marinespecies.org": "www.marinespecies.org/rest/",
    "irmng.org": "www.irmng.org/rest/",
}
# The host asked when the parameter is empty, by the provider the Test requires.
DEFAULT_HOST = {
    "catalogue-of-life": "api.checklistbank.org/dataset/3LR/",
    "gbif-vocabularies": "api.gbif.org/v1/",
    "gbif-rank-vocabulary": "rs.gbif.org/vocabulary/gbif/rank.xml",
    "getty-tgn": "vocabsservices.getty.edu/TGNService.asmx/",
    "worms": "www.marinespecies.org/rest/",
}
# Tests with a default authority that no Python Test implements yet (recorded as gaps, #43).
GAPS = {"AMENDMENT_COUNTRYCODE_FROM_COORDINATES": "Step 16b"}


def _rows():
    with SNAPSHOT.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def _run_unbound(row):
    sent = []

    def transport(request, timeout):
        sent.append(request.url + "?" + "&".join(f"{k}={v}" for k, v in request.params))
        return Response(200, "{}")

    with default_providers_override(transport=transport, retries=0):
        outcome = run_row(row, discover())
    return outcome, sent


def test_every_required_provider_has_a_live_client():
    registry = discover()
    assert registry.missing_providers() == ()
    assert set(registry.required_providers()) <= set(standard_provider_names())


def test_authorities_in_the_validation_data_are_the_known_ones():
    named = {row[COLUMN] for row in _rows() if row[COLUMN]}
    assert named == set(NAMED) | {INVALID}


@pytest.mark.parametrize("row", [r for r in _rows() if r[COLUMN]], ids=lambda r: r["dataID"])
def test_named_authority_is_resolved_inside_the_test(row):
    outcome, sent = _run_unbound(row)
    if row["Label"] in GAPS:
        assert outcome["code"] == "no_implementation"
        return
    assert outcome["outcome"] != "unconfigured"
    if row[COLUMN] == INVALID:
        assert sent == []  # the Test itself reports the service as not available
        assert outcome["outcome"] == "pass", outcome
    elif outcome["outcome"] in ("pass", "fail", "error"):
        expected = NAMED[row[COLUMN]]
        assert sent and expected in sent[0], (row["Label"], sent[:1])


@pytest.mark.parametrize("row", [r for r in _rows() if not r[COLUMN]], ids=lambda r: r["Label"])
def test_empty_authority_uses_the_tests_default_client(row):
    provider = discover().required_providers([row["Label"]])[0]
    outcome, sent = _run_unbound(row)
    assert outcome["outcome"] != "unconfigured"
    assert any(DEFAULT_HOST[provider] in url for url in sent), (row["Label"], sent[:2])


def test_name_found_defaults_parse_to_the_catalogue_of_life():
    registry = discover()
    defaults = set()
    for function in registry:
        for argument, annotation in arguments(function):
            if getattr(annotation, "term", "") == COLUMN:
                from inspect import signature

                defaults.add(signature(function).parameters[argument].default)
    assert DEFAULT_AUTHORITY in defaults
    source = parse_source(None)
    assert (source.kind, source.key) == (Kind.COL, "3LR")
    assert parse_source("").provider == "catalogue-of-life"


def test_unknown_authority_is_not_a_missing_client():
    with pytest.raises(Exception, match="unsupported"):
        parse_source("Nonesuch Authority")
    assert "nonesuch" not in standard_provider_names()
    with pytest.raises(ConfigurationError):
        from bdq_qc.providers import default_provider

        default_provider("nonesuch")


def test_snapshot_matches_the_real_validation_files():
    main = IMPLEMENTERS / "TG2_test_validation_data.csv"
    if not main.exists():
        pytest.skip("tdwg/bdq checkout not available")
    snapshot = {r["dataID"]: r for r in _rows() if r[COLUMN]}
    real = {}
    for name in (main.name, "TG2_test_validation_data_nonprintingchars.csv"):
        with (IMPLEMENTERS / name).open(newline="", encoding="utf-8") as handle:
            real.update({r["dataID"]: r for r in csv.DictReader(handle) if r[COLUMN]})
    assert {k: (v["Label"], v[COLUMN]) for k, v in snapshot.items()} == {
        k: (v["Label"], v[COLUMN]) for k, v in real.items()
    }
