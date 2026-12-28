"""Step 11: taxonRank against the GBIF rank vocabulary and the *_FOUND authority Tests.

Rank cases are ported from the Java TestDwCSciNameDQ; lookups use fake
transports behind real HttpProviders, plus the recorded fixtures for strict
replay (an unrecorded request raises, there is no network fallback).
"""

import json
from pathlib import Path

import pytest

from bdq_qc.ffdq import (
    ComplianceValue,
    ConfigurationError,
    Context,
    Request,
    Response,
    ResultState,
    UnrecordedRequest,
)
from bdq_qc.providers import (
    CATALOGUE_OF_LIFE,
    GBIF_RANK_VOCABULARY,
    GBIF_SPECIES,
    IRMNG,
    WORMS,
    HttpProvider,
    replay_context,
    standard_context,
)
from bdq_qc.sciname import registry
from bdq_qc.sciname.authority import UnsupportedAuthority, parse_source
from bdq_qc.sciname.rank_vocabulary import parse_rank_xml

FIXTURES = Path(__file__).parent / "fixtures"
FOUND = {
    "kingdom": "VALIDATION_KINGDOM_FOUND",
    "phylum": "VALIDATION_PHYLUM_FOUND",
    "class": "VALIDATION_CLASS_FOUND",
    "order": "VALIDATION_ORDER_FOUND",
    "family": "VALIDATION_FAMILY_FOUND",
    "genus": "VALIDATION_GENUS_FOUND",
}
RANK_XML = """<?xml version="1.0" encoding="UTF-8"?>
<thesaurus xmlns="http://rs.gbif.org/thesaurus/" xmlns:dc="http://purl.org/dc/terms/">
 <concept dc:identifier="species"><preferred>
   <term dc:title="species"/><term dc:title="especie"/><term dc:title="Art"/></preferred>
  <alternative><term dc:title="sp."/><term dc:title="shared"/></alternative></concept>
 <concept dc:identifier="family"><preferred><term dc:title="family"/>
   <term dc:title="familia"/></preferred><alternative><term dc:title="shared"/></alternative>
 </concept>
 <concept dc:identifier="variety"><preferred><term dc:title="variety"/></preferred></concept>
</thesaurus>
"""


def replay(name):
    return {
        name: FIXTURES
        / {
            GBIF_RANK_VOCABULARY: "gbif_rank_vocabulary.json",
            CATALOGUE_OF_LIFE: "name_catalogue_of_life.json",
        }[name]
    }


@pytest.fixture(scope="module")
def rank_tests():
    return registry.bind(replay_context(replay(GBIF_RANK_VOCABULARY)))


@pytest.fixture(scope="module")
def col_tests():
    return registry.bind(replay_context(replay(CATALOGUE_OF_LIFE)))


def fake(answers):
    """A transport answering by URL (without the query) from a dict of bodies or statuses."""
    seen = []

    def transport(request, timeout):
        seen.append(request)
        answer = answers[request.url] if request.url in answers else answers["*"]
        if isinstance(answer, Exception):
            raise answer
        return answer if isinstance(answer, Response) else Response(200, json.dumps(answer))

    transport.seen = seen
    return transport


def bound(transport, **options):
    context = standard_context(transport=transport, retries=0, sleep=lambda s: None, **options)
    return registry.bind(context)


def run(tests, label, *args):
    return tests.lookup(label)(*args)


# --- rank vocabulary ---


@pytest.mark.parametrize(
    ("value", "state", "result"),
    [
        ("kingdom", ResultState.RUN_HAS_RESULT, ComplianceValue.COMPLIANT),
        ("subspecies", ResultState.RUN_HAS_RESULT, ComplianceValue.COMPLIANT),
        ("especie", ResultState.RUN_HAS_RESULT, ComplianceValue.COMPLIANT),
        ("invalidvalue", ResultState.RUN_HAS_RESULT, ComplianceValue.NOT_COMPLIANT),
        ("sp.", ResultState.RUN_HAS_RESULT, ComplianceValue.NOT_COMPLIANT),
        ("", ResultState.INTERNAL_PREREQUISITES_NOT_MET, None),
        ("  ", ResultState.INTERNAL_PREREQUISITES_NOT_MET, None),
    ],
)
def test_taxonrank_standard_recorded(rank_tests, value, state, result):
    response = run(rank_tests, "VALIDATION_TAXONRANK_STANDARD", value, None)
    assert (response.status, response.result) == (state, result)
    assert response.comment


@pytest.mark.parametrize(
    "authority",
    [
        "GBIF Vocabulary: Taxonomic Rank",
        " gbif vocabulary: taxonomic rank ",
        "https://rs.gbif.org/vocabulary/gbif/rank.xml",
        "Taxonomic Rank GBIF Vocabulary",
        "",
    ],
)
def test_taxonrank_accepted_authorities(rank_tests, authority):
    response = run(rank_tests, "VALIDATION_TAXONRANK_STANDARD", "kingdom", authority)
    assert response.result == ComplianceValue.COMPLIANT


@pytest.mark.parametrize(
    "label", ["VALIDATION_TAXONRANK_STANDARD", "AMENDMENT_TAXONRANK_STANDARDIZED"]
)
def test_taxonrank_other_authority_is_external(rank_tests, label):
    response = run(rank_tests, label, "kingdom", "https://example.com/example")
    assert response.status == ResultState.EXTERNAL_PREREQUISITES_NOT_MET


@pytest.mark.parametrize(
    ("value", "state", "amended"),
    [
        ("species", ResultState.NOT_AMENDED, None),
        ("Species", ResultState.AMENDED, "species"),
        ("familia", ResultState.AMENDED, "family"),
        ("Familia ", ResultState.AMENDED, "family"),
        ("sp.", ResultState.AMENDED, "species"),
        ("especie", ResultState.AMENDED, "species"),
        ("var.", ResultState.AMENDED, "variety"),
        ("not a rank string", ResultState.NOT_AMENDED, None),
        ("sic.", ResultState.NOT_AMENDED, None),
        ("", ResultState.INTERNAL_PREREQUISITES_NOT_MET, None),
    ],
)
def test_taxonrank_amendment_recorded(rank_tests, value, state, amended):
    response = run(rank_tests, "AMENDMENT_TAXONRANK_STANDARDIZED", value, None)
    assert response.status == state
    assert response.result == ({"dwc:taxonRank": amended} if amended else None)


def test_rank_vocabulary_matches_the_java_identifier_list():
    entry = json.loads((FIXTURES / "gbif_rank_vocabulary.json").read_text())["entries"][0]
    vocabulary = parse_rank_xml(entry["response"]["body"])
    assert len(vocabulary.terms) == 38
    assert {"kingdom", "species", "cultivar", "cultivarGroup", "speciesAggregate"} <= set(
        vocabulary.terms
    )


def test_rank_vocabulary_ambiguous_title_is_not_amended_and_all_titles_load():
    vocabulary = parse_rank_xml(RANK_XML)
    assert vocabulary.standardize("shared") is None
    assert vocabulary.standardize("ART") == "species"  # the third preferred title loads
    assert vocabulary.is_standard("Art") and not vocabulary.is_standard("art")


@pytest.mark.parametrize(
    "text",
    ["<thesaurus", "<!DOCTYPE x [<!ENTITY a 'b'>]><thesaurus/>", "<a/>", ""],
)
def test_malformed_rank_vocabulary_is_unavailable(text):
    from bdq_qc.ffdq import ServiceUnavailable

    with pytest.raises(ServiceUnavailable):
        parse_rank_xml(text)


@pytest.mark.parametrize(
    "body", [Response(200, "<thesaurus"), Response(404, ""), Response(503, "")]
)
def test_rank_vocabulary_failures_are_external(body):
    tests = bound(fake({"*": body}))
    for label in ("VALIDATION_TAXONRANK_STANDARD", "AMENDMENT_TAXONRANK_STANDARDIZED"):
        assert (
            run(tests, label, "kingdom", None).status == ResultState.EXTERNAL_PREREQUISITES_NOT_MET
        )


def test_rank_vocabulary_is_loaded_once_per_context():
    transport = fake({"*": Response(200, RANK_XML)})
    tests = bound(transport)
    for _ in range(3):
        run(tests, "VALIDATION_TAXONRANK_STANDARD", "species", None)
        run(tests, "AMENDMENT_TAXONRANK_STANDARDIZED", "sp.", None)
    assert len(transport.seen) == 1


# --- authority parsing ---


@pytest.mark.parametrize(
    ("text", "kind", "key"),
    [
        (None, "col", "3LR"),
        ("", "col", "3LR"),
        ("CatalogOfLife:Latest", "col", "3LR"),
        ("CatalogOfLife:COL25", "col", "COL25"),
        ("CatalogOfLife:317037", "col", "317037"),
        ("Catalogue of Life", "col", "3LR"),
        ("https://www.catalogueoflife.org/", "col", "3LR"),
        ("https://api.checklistbank.org/dataset/3lr", "col", "3LR"),
        ("GBIF_BACKBONE_TAXONOMY", "gbif", "d7dddbf4-2cf0-4f39-9b2a-bb099caae36c"),
        ("https://doi.org/10.15468/39omei", "gbif", "d7dddbf4-2cf0-4f39-9b2a-bb099caae36c"),
        ("gbif_uksi", "gbif", "dbaa27eb-29e7-4cbb-8eab-3f689cfce116"),
        ("WoRMS", "worms", ""),
        ("irmng", "irmng", ""),
    ],
)
def test_parse_source(text, kind, key):
    source = parse_source(text)
    assert (source.kind.value, source.key) == (kind, key)


@pytest.mark.parametrize(
    "text", ["https://invalid/invalidservice", "APNI", "GBIF_ARBITRARY", "CatalogOfLife:", "x"]
)
def test_parse_source_unsupported(text):
    with pytest.raises(UnsupportedAuthority):
        parse_source(text)


# --- the Found Tests, recorded Catalogue of Life ---


@pytest.mark.parametrize(
    ("rank", "value", "expected"),
    [
        ("kingdom", "Animalia", ComplianceValue.COMPLIANT),
        ("kingdom", "Metazoa", ComplianceValue.NOT_COMPLIANT),
        ("kingdom", "null", ComplianceValue.NOT_COMPLIANT),
        ("phylum", "Tracheophyta", ComplianceValue.COMPLIANT),
        ("phylum", "chordate", ComplianceValue.NOT_COMPLIANT),
        ("class", "Magnoliopsida", ComplianceValue.COMPLIANT),  # accepted and synonym records
        ("class", "Magnoliophyta", ComplianceValue.NOT_COMPLIANT),
        ("order", "Nymphalidae", ComplianceValue.NOT_COMPLIANT),  # a family
        ("family", "Macropodidae", ComplianceValue.COMPLIANT),
        ("genus", "Scincidae", ComplianceValue.NOT_COMPLIANT),  # a family
    ],
)
def test_found_recorded(col_tests, rank, value, expected):
    response = run(col_tests, FOUND[rank], value, None)
    assert (response.status, response.result) == (ResultState.RUN_HAS_RESULT, expected)


@pytest.mark.parametrize("rank", list(FOUND))
def test_found_empty_and_invalid_authority_need_no_service(rank):
    tests = bound(fake({"*": AssertionError("no request may be sent")}))
    for value in ("", "  ", "\x00\x1f"):
        assert (
            run(tests, FOUND[rank], value, None).status
            == ResultState.INTERNAL_PREREQUISITES_NOT_MET
        )
    for authority in ("https://invalid/invalidservice", "APNI", "no such authority"):
        response = run(tests, FOUND[rank], "Anything", authority)
        assert response.status == ResultState.EXTERNAL_PREREQUISITES_NOT_MET


def test_found_unrecorded_request_has_no_network_fallback(col_tests):
    response = run(col_tests, "VALIDATION_PHYLUM_FOUND", "Metazoa", None)
    assert response.status == ResultState.INTERNAL_PREREQUISITES_NOT_MET  # guarded, never a result
    assert "UnrecordedRequest" in response.comment
    assert issubclass(UnrecordedRequest, Exception)


# --- Catalogue of Life with fake services ---

COL_URL = "https://api.checklistbank.org/dataset/{}/nameusage/search"


def col_result(name, rank):
    return {"usage": {"name": {"scientificName": name, "rank": rank}}}


def test_col_matches_name_and_rank_ignoring_case_and_markers():
    transport = fake(
        {
            "*": {
                "result": [
                    col_result("Murex", "species"),
                    col_result("murex", "genus"),
                ]
            }
        }
    )
    tests = bound(transport)
    assert run(tests, "VALIDATION_GENUS_FOUND", " MUREX ", None).result == ComplianceValue.COMPLIANT
    request = transport.seen[0]
    assert dict(request.params) == {
        "q": "MUREX",
        "type": "EXACT",
        "content": "SCIENTIFIC_NAME",
        "limit": "100",
        "rank": "genus",
    }
    assert request.url == COL_URL.format("3LR")


def test_col_homonym_at_another_rank_and_different_name_are_not_found():
    tests = bound(
        fake({"*": {"result": [col_result("Murex", "family"), col_result("Murexx", "genus")]}})
    )
    assert (
        run(tests, "VALIDATION_GENUS_FOUND", "Murex", None).result == ComplianceValue.NOT_COMPLIANT
    )


def test_col_pin_selects_the_dataset():
    transport = fake({"*": {"total": 0}})
    tests = bound(transport)
    response = run(tests, "VALIDATION_PHYLUM_FOUND", "Magnoliophyta", "CatalogOfLife:COL25")
    assert response.result == ComplianceValue.NOT_COMPLIANT
    assert transport.seen[0].url == COL_URL.format("COL25")


@pytest.mark.parametrize(
    "answer",
    [
        Response(200, "not json"),
        Response(200, "[]"),
        Response(200, '{"result": "x"}'),
        Response(200, '{"result": [1]}'),
        Response(200, '{"result": [{"usage": 1}]}'),
        Response(200, ""),
        Response(400, "bad"),
        Response(503, ""),
        Response(429, ""),
        TimeoutError("timed out"),
        ConnectionRefusedError("refused"),
    ],
)
def test_col_failures_and_malformed_answers_are_external_not_scientific(answer):
    tests = bound(fake({"*": answer}))
    response = run(tests, "VALIDATION_FAMILY_FOUND", "Macropodidae", None)
    assert response.status == ResultState.EXTERNAL_PREREQUISITES_NOT_MET
    assert response.result is None


def test_col_404_is_no_result():
    tests = bound(fake({"*": Response(404, "")}))
    assert run(tests, "VALIDATION_FAMILY_FOUND", "Macropodidae", None).result == (
        ComplianceValue.NOT_COMPLIANT
    )


def test_col_requests_are_cached_and_throttled():
    delays = []
    now = [0.0]
    transport = fake({"*": {"total": 0}})
    context = standard_context(
        [CATALOGUE_OF_LIFE],
        transport=transport,
        sleep=delays.append,
        clock=lambda: now[0],
    )
    provider = context.provider(CATALOGUE_OF_LIFE)
    for name in ("A", "B", "A"):
        provider.fetch(Request.of(COL_URL.format("3LR"), {"q": name}))
    assert len(transport.seen) == 2
    assert delays == [1.0]


# --- GBIF species, WoRMS and IRMNG with fake services ---


def test_gbif_backbone_matches_rank_and_canonical_name():
    transport = fake(
        {
            "https://api.gbif.org/v1/species/": {
                "results": [
                    {"rank": "GENUS", "canonicalName": "Murex"},
                    {"rank": "PHYLUM", "canonicalName": "Mollusca"},
                ]
            }
        }
    )
    tests = bound(transport)
    authority = "GBIF_BACKBONE_TAXONOMY"
    assert run(tests, FOUND["phylum"], "mollusca", authority).result == ComplianceValue.COMPLIANT
    assert run(tests, FOUND["phylum"], "Murex", authority).result == ComplianceValue.NOT_COMPLIANT
    params = dict(transport.seen[0].params)
    assert params == {
        "name": "mollusca",
        "limit": "100",
        "datasetKey": "d7dddbf4-2cf0-4f39-9b2a-bb099caae36c",
    }


def test_gbif_checklist_uses_the_requested_rank_not_a_fixed_one():
    tests = bound(fake({"*": {"results": [{"rank": "FAMILY", "canonicalName": "Muricidae"}]}}))
    assert run(tests, FOUND["family"], "Muricidae", "GBIF_ITIS").result == ComplianceValue.COMPLIANT
    assert (
        run(tests, FOUND["order"], "Muricidae", "GBIF_ITIS").result == ComplianceValue.NOT_COMPLIANT
    )


@pytest.mark.parametrize("answer", [{"nope": []}, {"results": [3]}, "x"])
def test_gbif_malformed_answer_is_external(answer):
    tests = bound(fake({"*": answer}))
    assert run(tests, FOUND["genus"], "Murex", "GBIF_BACKBONE_TAXONOMY").status == (
        ResultState.EXTERNAL_PREREQUISITES_NOT_MET
    )


@pytest.mark.parametrize(
    ("authority", "host"), [("WoRMS", "marinespecies.org"), ("IRMNG", "irmng.org")]
)
def test_aphia_services_match_name_and_rank_number(authority, host):
    records = [
        {"scientificname": "Murex", "taxonRankID": 180},
        {"scientificname": "Murex", "taxonRankID": 220},
        {"scientificname": "Gastropoda", "taxonRankID": 60},
    ]
    transport = fake({"*": records})
    tests = bound(transport)
    assert run(tests, FOUND["genus"], "Murex", authority).result == ComplianceValue.COMPLIANT
    assert run(tests, FOUND["class"], "gastropoda", authority).result == ComplianceValue.COMPLIANT
    assert run(tests, FOUND["order"], "Murex", authority).result == ComplianceValue.NOT_COMPLIANT
    assert host in transport.seen[0].url
    assert transport.seen[0].url.endswith("/Murex")


@pytest.mark.parametrize("answer", [Response(204, ""), Response(200, ""), Response(404, "")])
def test_aphia_empty_answers_are_not_found(answer):
    tests = bound(fake({"*": answer}))
    assert run(tests, FOUND["genus"], "Xyz", "WoRMS").result == ComplianceValue.NOT_COMPLIANT


@pytest.mark.parametrize(
    "answer", [Response(200, "{"), Response(200, '{"a": 1}'), Response(500, "")]
)
def test_aphia_malformed_or_failed_is_external(answer):
    tests = bound(fake({"*": answer}))
    assert run(tests, FOUND["genus"], "Xyz", "IRMNG").status == (
        ResultState.EXTERNAL_PREREQUISITES_NOT_MET
    )


# --- provider metadata ---


def test_required_providers_and_standard_context_cover_them():
    assert registry.required_providers(["VALIDATION_TAXONRANK_STANDARD"]) == (GBIF_RANK_VOCABULARY,)
    assert registry.required_providers([FOUND["genus"]]) == (CATALOGUE_OF_LIFE,)
    assert registry.missing_providers(Context({}), list(FOUND.values())) == (CATALOGUE_OF_LIFE,)
    context = standard_context(transport=fake({"*": {}}))
    assert registry.missing_providers(context) == ()
    for name in (GBIF_SPECIES, WORMS, IRMNG):
        assert isinstance(context.provider(name), HttpProvider)


def test_naming_an_authority_without_its_provider_is_a_configuration_error(col_tests):
    with pytest.raises(ConfigurationError):
        run(col_tests, FOUND["genus"], "Murex", "WoRMS")
