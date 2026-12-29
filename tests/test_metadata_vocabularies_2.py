"""Step 3b: licence, pathway, sex and type status."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from bdq_qc.ffdq import ComplianceValue, Context, Request, ResultState, ServiceUnavailable
from bdq_qc.ffdq.standard import standard_tests
from bdq_qc.metadata import registry
from bdq_qc.metadata.vocabulary import Match
from bdq_qc.providers import ReplayProvider

FIXTURE = Path(__file__).parent / "fixtures" / "gbif_vocabularies.json"
TERMS = ("LICENSE", "PATHWAY", "SEX", "TYPESTATUS")
LABELS = [
    f"{kind}_{term}_{suffix}"
    for term in TERMS
    for kind, suffix in (("VALIDATION", "STANDARD"), ("AMENDMENT", "STANDARDIZED"))
]
INVALID = "https://invalid/invalidservice"
LICENSE = "dcterms:license"


class Down:
    def fetch(self, request: Request):
        raise ServiceUnavailable("GBIF is down")


@pytest.fixture(scope="module")
def bound():
    return registry.bind(Context({"gbif-vocabularies": ReplayProvider.from_file(FIXTURE)}))


@pytest.fixture(scope="module")
def down():
    return registry.bind(Context({"gbif-vocabularies": Down()}))


def run(reg, label, *args):
    return reg.get(label)(*args)


def amended(reg, label, value, term):
    response = run(reg, label, value)
    assert response.status is ResultState.AMENDED, (value, response)
    return response.result[term]


@pytest.mark.parametrize(
    "value, compliant",
    [
        ("https://creativecommons.org/licenses/by-sa/4.0/", True),
        ("https://creativecommons.org/licenses/by-sa/4.0", False),
        ("https://creativecommons.org/licenses/by-sa/4.0/deed", True),
        ("https://creativecommons.org/licenses/by-sa/4.0/legalcode.es", True),
        ("http://creativecommons.org/licenses/by/4.0/deed.zh-hans", True),
        ("https://creativecommons.org/publicdomain/zero/1.0/", True),
        ("https://creativecommons.org/publicdomain/zero/1.0/deed.en", True),
        ("https://creativecommons.org/publicdomain/zero/1.0/legalcode.es", True),
        ("https://creativecommons.org/licenses/by-sa/4.0/deed.zz", False),
        ("https//creativecommons.org/licenses/by-sa/4.0/deed.cy", False),
        ("https://creativecommons.org/licenses/by-sa/4.0/ and more", False),
        ("CC BY-SA", False),
        ("CC_BY_SA_4_0", False),
        ("foo", False),
        ("null", False),
    ],
)
def test_license_validation(value, compliant):
    response = registry.get("VALIDATION_LICENSE_STANDARD")(value)
    assert response.status is ResultState.RUN_HAS_RESULT
    assert response.result is (
        ComplianceValue.COMPLIANT if compliant else ComplianceValue.NOT_COMPLIANT
    )


def test_license_empty_and_authority():
    validate = registry.get("VALIDATION_LICENSE_STANDARD")
    for value in (None, "", "  ", "\x00", "\x0e\x0f"):
        assert validate(value).status is ResultState.INTERNAL_PREREQUISITES_NOT_MET
    good = "https://creativecommons.org/licenses/by/4.0/"
    assert validate(good, "Creative Commons 4.0 Licenses or CC0").result is (
        ComplianceValue.COMPLIANT
    )
    for authority in (INVALID, "GBIF Sex Vocabulary"):
        assert validate(good, authority).status is ResultState.EXTERNAL_PREREQUISITES_NOT_MET
    # Empty is checked before the authority
    assert validate("", INVALID).status is ResultState.INTERNAL_PREREQUISITES_NOT_MET


@pytest.mark.parametrize(
    "value, expected",
    [
        ("CC0", "https://creativecommons.org/publicdomain/zero/1.0/legalcode"),
        ("cc by", "https://creativecommons.org/licenses/by/4.0/legalcode"),
        (" CC-BY-SA ", "https://creativecommons.org/licenses/by-sa/4.0/legalcode"),
        ("CC BY-NC-SA", "https://creativecommons.org/licenses/by-nc-sa/4.0/legalcode"),
        ("CC BY-ND", "https://creativecommons.org/licenses/by-nd/4.0/legalcode"),
        ("CC BY-NC-ND", "https://creativecommons.org/licenses/by-nc-nd/4.0/legalcode"),
    ],
)
def test_license_amendment(value, expected):
    response = registry.get("AMENDMENT_LICENSE_STANDARDIZED")(value)
    assert response.status is ResultState.AMENDED
    assert response.result == {LICENSE: expected}


@pytest.mark.parametrize(
    "value",
    ["X", "no license", "", "  ", "\x00", "https://creativecommons.org/licenses/by/4.0/deed"],
)
def test_license_not_amended(value):
    assert registry.get("AMENDMENT_LICENSE_STANDARDIZED")(value).status is ResultState.NOT_AMENDED


def test_license_amendment_authority():
    amend = registry.get("AMENDMENT_LICENSE_STANDARDIZED")
    assert amend("CC0", INVALID).status is ResultState.EXTERNAL_PREREQUISITES_NOT_MET
    assert amend("CC0", "Creative Commons").status is ResultState.AMENDED


@pytest.mark.parametrize(
    "label, value, result",
    [
        ("VALIDATION_PATHWAY_STANDARD", "hullFouling", ComplianceValue.COMPLIANT),
        ("VALIDATION_PATHWAY_STANDARD", "hullfouling", ComplianceValue.NOT_COMPLIANT),
        ("VALIDATION_PATHWAY_STANDARD", "null", ComplianceValue.NOT_COMPLIANT),
        ("VALIDATION_SEX_STANDARD", "Female", ComplianceValue.COMPLIANT),
        ("VALIDATION_SEX_STANDARD", "female", ComplianceValue.NOT_COMPLIANT),
        ("VALIDATION_SEX_STANDARD", "?", ComplianceValue.NOT_COMPLIANT),
        ("VALIDATION_TYPESTATUS_STANDARD", "Holotype", ComplianceValue.COMPLIANT),
        ("VALIDATION_TYPESTATUS_STANDARD", "Holotype of Foo bar", ComplianceValue.COMPLIANT),
        ("VALIDATION_TYPESTATUS_STANDARD", "Holotype | Paratype", ComplianceValue.COMPLIANT),
        ("VALIDATION_TYPESTATUS_STANDARD", "Holotype | cleptotype", ComplianceValue.NOT_COMPLIANT),
        ("VALIDATION_TYPESTATUS_STANDARD", "cleptotype", ComplianceValue.NOT_COMPLIANT),
    ],
)
def test_validations(bound, label, value, result):
    response = run(bound, label, value)
    assert (response.status, response.result) == (ResultState.RUN_HAS_RESULT, result)


@pytest.mark.parametrize(
    "label, value, expected",
    [
        ("AMENDMENT_PATHWAY_STANDARDIZED", "Stowaway", "transportStowaway"),
        ("AMENDMENT_PATHWAY_STANDARDIZED", "Fouling", "hullFouling"),
        ("AMENDMENT_PATHWAY_STANDARDIZED", "transport stowaway", "transportStowaway"),
        ("AMENDMENT_SEX_STANDARDIZED", "f", "Female"),
        ("AMENDMENT_SEX_STANDARDIZED", "indet.", "Indeterminate"),
        ("AMENDMENT_SEX_STANDARDIZED", "o", "Other"),
    ],
)
def test_amendments(bound, label, value, expected):
    term = "dwc:pathway" if "PATHWAY" in label else "dwc:sex"
    assert amended(bound, label, value, term) == expected
    assert f"[{expected}]" in run(bound, label, value).comment


@pytest.mark.parametrize(
    "label, value",
    [
        ("AMENDMENT_PATHWAY_STANDARDIZED", "escapee"),
        ("AMENDMENT_PATHWAY_STANDARDIZED", "escapeee"),
        ("AMENDMENT_PATHWAY_STANDARDIZED", "hullFouling"),
        ("AMENDMENT_PATHWAY_STANDARDIZED", "?"),
        ("AMENDMENT_SEX_STANDARDIZED", "Female"),
        ("AMENDMENT_SEX_STANDARDIZED", "m"),  # Male or Mixed
        ("AMENDMENT_SEX_STANDARDIZED", "x"),
        ("AMENDMENT_SEX_STANDARDIZED", "null"),
        ("AMENDMENT_TYPESTATUS_STANDARDIZED", "Holotype"),
        ("AMENDMENT_TYPESTATUS_STANDARDIZED", "x"),
        ("AMENDMENT_TYPESTATUS_STANDARDIZED", "?"),
        ("AMENDMENT_TYPESTATUS_STANDARDIZED", "null"),
    ],
)
def test_not_amended(bound, label, value):
    assert run(bound, label, value).status is ResultState.NOT_AMENDED


def test_typestatus_amendment(bound):
    label = "AMENDMENT_TYPESTATUS_STANDARDIZED"
    assert amended(bound, label, "Holo.", "dwc:typeStatus") == "Holotype"
    assert amended(bound, label, "Epi.", "dwc:typeStatus") == "Epitype"
    assert (
        amended(bound, label, "Holo. of Foo bar | Paratype", "dwc:typeStatus")
        == "Holotype of Foo bar | Paratype"
    )


def test_prefix_matching(bound):
    sex = bound.get("VALIDATION_SEX_STANDARD")  # force binding
    assert sex("Male").result is ComplianceValue.COMPLIANT
    from bdq_qc.metadata.vocabulary import VocabularySource

    vocabulary = VocabularySource(
        Context({"gbif-vocabularies": ReplayProvider.from_file(FIXTURE)})
    ).get("Sex")
    assert vocabulary.fragment("m", prefix=True).match is Match.AMBIGUOUS
    assert vocabulary.fragment("fem.", prefix=True).term == "Female"
    assert vocabulary.fragment("ale", prefix=True).match is Match.NONE
    assert vocabulary.fragment("", prefix=True).match is Match.NONE


VOCAB_CALLS = [
    ("VALIDATION_PATHWAY_STANDARD", "hullFouling"),
    ("AMENDMENT_PATHWAY_STANDARDIZED", "Fouling"),
    ("VALIDATION_SEX_STANDARD", "Male"),
    ("AMENDMENT_SEX_STANDARDIZED", "f"),
    ("VALIDATION_TYPESTATUS_STANDARD", "Holotype"),
    ("AMENDMENT_TYPESTATUS_STANDARDIZED", "Holo."),
]


@pytest.mark.parametrize("label, value", VOCAB_CALLS)
def test_vocabulary_unavailable_is_external(down, label, value):
    assert run(down, label, value).status is ResultState.EXTERNAL_PREREQUISITES_NOT_MET
    assert run(down, label, "").status is ResultState.INTERNAL_PREREQUISITES_NOT_MET


@pytest.mark.parametrize("label, value", VOCAB_CALLS)
def test_authority_must_apply_to_the_term(bound, label, value):
    for authority in (INVALID, "Creative Commons"):
        assert run(bound, label, value, authority).status is (
            ResultState.EXTERNAL_PREREQUISITES_NOT_MET
        )


def test_parallel_equals_sequential(bound):
    calls = VOCAB_CALLS * 20 + [("VALIDATION_LICENSE_STANDARD", "CC0")] * 5
    sequential = [run(bound, *c) for c in calls]
    with ThreadPoolExecutor(8) as pool:
        parallel = list(pool.map(lambda c: run(bound, *c), calls))
    assert parallel == sequential


def test_registered_and_reconciled_with_the_standard():
    standard = {t.label: t for t in standard_tests()}
    for label in LABELS:
        info = registry.info(label)
        assert (info.guid, info.version, info.kind) == (
            standard[label].guid,
            standard[label].version,
            standard[label].kind,
        )


def test_specifications_and_arguments_match_the_pinned_rdf():
    pytest.importorskip("rdflib")
    from rdflib import Graph

    from bdq_qc.generator import read_tests

    ttl = Path(__file__).resolve().parents[2] / "bdq/tg2/_review/dist/bdqtest.ttl"
    if not ttl.exists():
        pytest.skip("tdwg/bdq checkout not available")
    graph = Graph()
    graph.parse(ttl)
    found = {t["label"]: t for t in read_tests(graph) if t["label"] in LABELS}
    assert set(found) == set(LABELS)
    for label, expected in found.items():
        info = registry.info(label)
        assert info.specification == expected["specification"], label
        rdf_terms = [a["term"] if isinstance(a, dict) else a.term for a in expected["arguments"]]
        assert sorted(a.term for a in info.arguments) == sorted(rdf_terms), label
