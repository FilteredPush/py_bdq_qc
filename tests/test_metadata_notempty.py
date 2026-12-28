"""Step 2: the NotEmpty Validations and Issues, with cases from DwCMetadataDQTest."""

import pytest

from bdq_qc.ffdq import ComplianceValue, IssueValue, ResultState
from bdq_qc.ffdq.standard import standard_tests
from bdq_qc.metadata import notempty, registry

VALIDATIONS = {
    "VALIDATION_OCCURRENCEID_NOTEMPTY": notempty.validation_occurrenceid_notempty,
    "VALIDATION_BASISOFRECORD_NOTEMPTY": notempty.validation_basisofrecord_notempty,
    "VALIDATION_LICENSE_NOTEMPTY": notempty.validation_license_notempty,
    "VALIDATION_DCTYPE_NOTEMPTY": notempty.validation_dctype_notempty,
    "VALIDATION_OCCURRENCESTATUS_NOTEMPTY": notempty.validation_occurrencestatus_notempty,
}
ISSUES = {
    "ISSUE_DATAGENERALIZATIONS_NOTEMPTY": notempty.issue_datageneralizations_notempty,
    "ISSUE_ESTABLISHMENTMEANS_NOTEMPTY": notempty.issue_establishmentmeans_notempty,
}

EMPTY = [None, "", " ", "\t", "\x00", "\x0e\x0f", "  \n "]
NOT_EMPTY = ["foo", "placed on quarter degree grid", "none", "null", "None", "NULL", ".", "0", "-"]


@pytest.mark.parametrize("function", VALIDATIONS.values())
@pytest.mark.parametrize("value", EMPTY)
def test_validation_empty_is_not_compliant(function, value):
    response = function(value)
    assert response.status is ResultState.RUN_HAS_RESULT
    assert response.result is ComplianceValue.NOT_COMPLIANT
    assert response.comment.startswith("No value provided for")


@pytest.mark.parametrize("function", VALIDATIONS.values())
@pytest.mark.parametrize("value", NOT_EMPTY)
def test_validation_not_empty_is_compliant(function, value):
    response = function(value)
    assert response.status is ResultState.RUN_HAS_RESULT
    assert response.result is ComplianceValue.COMPLIANT
    assert response.comment.startswith("Some value provided for")


@pytest.mark.parametrize("function", ISSUES.values())
@pytest.mark.parametrize("value", EMPTY)
def test_issue_empty_is_not_issue(function, value):
    response = function(value)
    assert response.status is ResultState.RUN_HAS_RESULT
    assert response.result is IssueValue.NOT_ISSUE


@pytest.mark.parametrize("function", ISSUES.values())
@pytest.mark.parametrize("value", NOT_EMPTY)
def test_issue_not_empty_is_potential_issue(function, value):
    assert function(value).result is IssueValue.POTENTIAL_ISSUE


def test_data_generalizations_comment_carries_the_note():
    response = notempty.issue_datageneralizations_notempty("obfuscated")
    assert notempty.NOTE_DATAGENERALIZATIONS in response.comment


def test_registered_and_reconciled_with_the_standard():
    standard = {t.label: t for t in standard_tests()}
    for label in {**VALIDATIONS, **ISSUES}:
        info = registry.info(label)
        assert info.guid == standard[label].guid
        assert info.version == standard[label].version
        assert info.kind == standard[label].kind
        assert len(info.arguments) == 1
        assert info.arguments[0].role == "ActedUpon"


def test_specifications_and_terms_match_the_pinned_rdf():
    from pathlib import Path

    pytest.importorskip("rdflib")
    from rdflib import Graph

    from bdq_qc.generator import read_tests

    ttl = Path(__file__).resolve().parents[2] / "bdq/tg2/_review/dist/bdqtest.ttl"
    if not ttl.exists():
        pytest.skip("tdwg/bdq checkout not available")
    graph = Graph()
    graph.parse(ttl)
    wanted = {**VALIDATIONS, **ISSUES}
    found = {t["label"]: t for t in read_tests(graph) if t["label"] in wanted}
    assert set(found) == set(wanted)
    for label, expected in found.items():
        info = registry.info(label)
        assert info.specification == expected["specification"], label
        terms = [a["term"] if isinstance(a, dict) else a.term for a in expected["arguments"]]
        assert list(info.terms("ActedUpon")) == [t for t in terms if t in info.terms("ActedUpon")]
