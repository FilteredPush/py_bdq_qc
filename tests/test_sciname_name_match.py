"""VALIDATION_SCIENTIFICNAME_FOUND as the Java Test decides it: the Global Names parser, the
name comparison, fuzzy matches and the comments. Authority answers come from fake transports."""

import json

import pytest

from bdq_qc.ffdq import ComplianceValue, Response, ResultState
from bdq_qc.providers import standard_context
from bdq_qc.sciname import global_names, name_match
from bdq_qc.sciname.resolution import split_with_global_names
from test_sciname_resolution import SEARCH, item, run


def col_transport(exact=None, fuzzy=None):
    exact, fuzzy = exact or {}, fuzzy or {}

    def transport(request, timeout):
        params = dict(request.params)
        if request.url != SEARCH:
            return Response(404, "")
        table = fuzzy if params["type"] == "FUZZY" else exact
        found = table.get(params["q"], [])
        return Response(200, json.dumps({"total": len(found), "result": found}))

    return transport


def found(transport, name, authority="CatalogOfLife:Latest"):
    return run(
        transport, "VALIDATION_SCIENTIFICNAME_FOUND", scientificName=name, sourceAuthority=authority
    )


def test_exact_match_comment_names_the_identifier():
    transport = col_transport(
        {"Chicoreus palmarosae": [item("T1", "Chicoreus palmarosae", "Lamarck, 1822")]}
    )
    result = found(transport, "Chicoreus palmarosae Lamarck, 1822")
    assert result.result == ComplianceValue.COMPLIANT
    assert (
        result.comment == "Exact Match found for [Chicoreus palmarosae Lamarck, 1822] to [col:T1]"
    )


def test_no_match_gives_not_compliant_with_the_parse_in_the_comment():
    result = found(col_transport(), "Nonexistus nothing Smith, 1900")
    assert result.result == ComplianceValue.NOT_COMPLIANT
    assert "No Match found" in result.comment
    assert "name=[Nonexistus nothing]" in result.comment


def test_similar_names_are_reported_but_are_not_a_match():
    similar = [
        item("S1", "Capulus intortus", "Lamarck, 1822", rank="species"),
        item("S2", "Capulus intorta", "", rank="species"),
        item("S3", "Capulus intortus", "", rank="species"),
        item("S4", "Zzz yyyyyyyyyyyy", "", rank="species"),
    ]
    transport = col_transport(fuzzy={"Capulus intort": similar})
    result = found(transport, "Capulus intort")
    assert result.result == ComplianceValue.NOT_COMPLIANT
    assert "Fuzzy Match on Scientific Name" in result.comment
    assert "similar names in" in result.comment
    assert "Capulus intortus" in result.comment
    assert "Zzz" not in result.comment


def test_a_single_name_with_other_authorship_is_not_exact():
    transport = col_transport(
        {"Chicoreus palmarosae": [item("T1", "Chicoreus palmarosae", "Linnaeus, 1758")]}
    )
    result = found(transport, "Chicoreus palmarosae Lamarck, 1822")
    assert result.result == ComplianceValue.NOT_COMPLIANT
    assert "No Exact Match found" in result.comment


def test_several_records_and_no_authorship_in_the_name_are_compliant():
    transport = col_transport(
        {
            "Chicoreus palmarosae": [
                item("T1", "Chicoreus palmarosae", "Lamarck, 1822"),
                item("T2", "Chicoreus palmarosae", "Smith, 1900", status="synonym"),
            ]
        }
    )
    result = found(transport, "Chicoreus palmarosae")
    assert result.result == ComplianceValue.COMPLIANT
    assert result.comment.startswith("Exact Match found")


def worms(records, fuzzy=()):
    def transport(request, timeout):
        if "AphiaRecordsByMatchNames" in request.url:
            return Response(200, json.dumps([list(fuzzy)]))
        if "AphiaRecordsByName" in request.url:
            return Response(200, json.dumps(records)) if records else Response(204, "")
        return Response(204, "")

    return transport


def aphia(name, authority, rank="Species", aphia_id=1):
    return {
        "AphiaID": aphia_id,
        "scientificname": name,
        "authority": authority,
        "rank": rank,
        "lsid": f"urn:lsid:marinespecies.org:taxname:{aphia_id}",
        "status": "accepted",
    }


def test_worms_exact_and_authorship_difference():
    transport = worms([aphia("Chicoreus palmarosae", "(Lamarck, 1822)")])
    assert found(transport, "Chicoreus palmarosae (Lamarck, 1822)", "WoRMS").result == (
        ComplianceValue.COMPLIANT
    )
    other = found(transport, "Chicoreus palmarosae (Linnaeus, 1758)", "WoRMS")
    assert other.result == ComplianceValue.NOT_COMPLIANT
    assert "Non-Exact match" in other.comment


def test_worms_multiple_records_with_empty_authorship_does_not_fail():
    transport = worms(
        [
            aphia("Chicoreus palmarosae", "(Lamarck, 1822)"),
            aphia("Chicoreus palmarosae", "X, 1900", aphia_id=2),
        ]
    )
    result = found(transport, "Chicoreus palmarosae", "IRMNG")
    assert result.status == ResultState.RUN_HAS_RESULT
    assert result.result == ComplianceValue.NOT_COMPLIANT


def test_worms_fuzzy_match_is_not_exact():
    transport = worms([], fuzzy=[aphia("Chicoreus palmarosae", "(Lamarck, 1822)")])
    result = found(transport, "Chicoreus palmarosa (Lamarck, 1822)", "WoRMS")
    assert result.result == ComplianceValue.NOT_COMPLIANT
    assert "Fuzzy Match" in result.comment


@pytest.mark.parametrize(
    ("one", "two", "expected"),
    [
        ("Puma concolor", "puma concolor", name_match.MATCH_EXACT),
        ("Puma concolor", "Puma couguar", name_match.SNMATCH_ONGENUS),
        ("Puma concolor", "Felis concolor", name_match.SNMATCH_GENUSDIFFERENT),
        ("Puma", "Felis", name_match.SNMATCH_ONHIGHER),
        ("Puma", "Puma concolor", name_match.SNMATCH_GENUSTOLOWER),
        ("Puma", "Felis concolor", name_match.SNMATCH_DISSIMILAR),
        ("Puma concolor", "Puma (Puma) concolor", name_match.SNMATCH_SUBGENUS),
        ("Puma concolor concolor", "Puma concolor azteca", name_match.SNMATCH_GENUSSPECIFIC),
    ],
)
def test_compare_without_author(one, two, expected):
    assert name_match.compare_without_author(one, two)[0] == expected


def global_names_context(body, status=200):
    seen = []

    def transport(request, timeout):
        seen.append(request.url)
        return Response(status, body)

    return standard_context(transport=transport, retries=0, sleep=lambda s: None), seen


@pytest.fixture
def live_global_names(monkeypatch):
    monkeypatch.setenv(global_names.ENABLED_VARIABLE, "true")


def parsed(canonical, verbatim):
    return json.dumps([{"parsed": True, "verbatim": verbatim, "canonical": {"full": canonical}}])


def test_global_names_splits_before_the_gbif_parser(live_global_names):
    context, seen = global_names_context(
        parsed("Buccinum canetae", "Buccinum canetae Clench & Aguayo, 1938")
    )
    assert split_with_global_names(context, "Buccinum canetae Clench & Aguayo, 1938") == (
        "Buccinum canetae",
        "Clench & Aguayo, 1938",
    )
    assert seen[0].startswith("https://parser.globalnames.org/api/v1/Buccinum%20canetae")


def test_global_names_authorship_is_the_verbatim_remainder_as_in_java(live_global_names):
    context, _ = global_names_context(parsed("Quercus × alba", "Quercus x alba"))
    assert global_names.parse_name_authorship(context, "Quercus x alba") == (
        "Quercus × alba",
        "Quercus x alba",
    )


@pytest.mark.parametrize(
    ("body", "status"),
    [('[{"parsed": false, "verbatim": "?"}]', 200), ("not json", 200), ("", 500), ("[]", 200)],
)
def test_global_names_failure_falls_back_to_the_other_splitters(live_global_names, body, status):
    context, _ = global_names_context(body, status)
    assert global_names.parse_name_authorship(context, "Puma concolor (Linnaeus, 1771)") is None
    assert split_with_global_names(context, "Puma concolor (Linnaeus, 1771)") == (
        "Puma concolor",
        "(Linnaeus, 1771)",
    )


def test_global_names_can_be_switched_off(monkeypatch):
    monkeypatch.setenv(global_names.ENABLED_VARIABLE, "false")
    context, seen = global_names_context(parsed("A b", "A b"))
    assert global_names.parse_name_authorship(context, "A b") is None
    assert not seen
