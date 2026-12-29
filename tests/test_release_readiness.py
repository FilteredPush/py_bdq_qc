"""Step 19: the discovered registry agrees with the pinned RDF and the manifests."""

import csv
from collections import Counter
from pathlib import Path

import pytest

from bdq_qc.ffdq import discover, multirecord_measures, standard_tests

ROOT = Path(__file__).resolve().parent.parent
BDQ = ROOT.parent / "bdq"
RDF = BDQ / "tg2/_review/dist/bdqtest.ttl"
needs_baseline = pytest.mark.skipif(not RDF.exists(), reason="no tdwg/bdq checkout")


def _manifest() -> list[dict[str, str]]:
    with (ROOT / "tests/manifests/test_coverage.csv").open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def test_discovered_registry_has_exactly_the_254_standard_tests() -> None:
    registry = discover()
    assert len(registry) == 254
    assert registry.unimplemented() == []
    infos = [registry.info(label) for label in registry.labels()]
    assert len({i.guid for i in infos}) == 254
    assert len({i.version for i in infos}) == 254
    assert Counter(i.resource_type for i in infos) == {"SingleRecord": 110, "MultiRecord": 144}
    assert {t.guid for t in standard_tests()} == {i.guid for i in infos}


def test_manifest_and_registry_agree_on_every_test() -> None:
    registry = discover()
    rows = {row["label"]: row for row in _manifest()}
    assert set(rows) == set(registry.labels())
    for label, row in rows.items():
        info = registry.info(label)
        assert (info.guid, info.version, info.resource_type) == (
            row["guid"],
            row["version_iri"],
            row["resource_type"],
        )
        assert info.kind.lower() == row["type"].lower()
        assert row["status"] == "implemented"
        if row["resource_type"] == "MultiRecord":
            (acted,) = [a for a in info.arguments if a.role == "ActedUpon"]
            assert acted.aggregates == row["upstream_guid"]


def test_supplementary_tests_are_not_registered() -> None:
    registry = discover()
    standard = {t.label for t in standard_tests()}
    assert set(registry.labels()) == standard
    assert {m.label for m in multirecord_measures()} <= standard


def test_java_case_manifest_is_completely_reviewed() -> None:
    with (ROOT / "tests/manifests/java_case_manifest.csv").open(
        newline="", encoding="utf-8"
    ) as handle:
        rows = list(csv.DictReader(handle))
    assert len(rows) == 480
    for row in rows:
        disposition = row["disposition"]
        assert disposition, (row["test_class"], row["test_method"])
        kind, _, reason = disposition.partition(":")
        assert kind in {"ported", "adapted", "excluded"}
        if kind == "adapted":
            assert reason.strip(), (row["test_class"], row["test_method"])
        if kind != "excluded":
            assert row["python_test"], (row["test_class"], row["test_method"])
            for path in row["python_test"].split(";"):
                assert (ROOT / path).is_file(), path


@needs_baseline
def test_registry_matches_the_pinned_rdf_exactly() -> None:
    from rdflib import Graph

    from bdq_qc.generator import read_tests

    graph = Graph()
    graph.parse(str(RDF))
    expected = {t["label"]: t for t in read_tests(graph, None)}
    assert len(expected) == 254
    assert Counter(t["resource_type"] for t in expected.values()) == {
        "SingleRecord": 110,
        "MultiRecord": 144,
    }
    registry = discover()
    assert set(registry.labels()) == set(expected)
    for label, test in expected.items():
        info = registry.info(label)
        assert info.guid == test["guid"], label
        assert info.version == test["version"], label
        assert info.kind.lower() == test["kind"], label
        assert info.resource_type == test["resource_type"], label
        assert info.specification == test["specification"], label
        for role in ("ActedUpon", "Consulted", "Parameter"):
            assert sorted(info.terms(role)) == sorted(
                a["term"] for a in test["arguments"] if a["role"] == role
            ), (label, role)
        defaults = {a["term"]: a["default"] for a in test["arguments"] if a["role"] == "Parameter"}
        for argument in info.arguments:
            if argument.role == "Parameter":
                assert argument.default == defaults[argument.term], (label, argument.term)
                assert not argument.required
            else:
                assert argument.required
