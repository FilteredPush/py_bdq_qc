"""Step 3a: dc:type, basisOfRecord, occurrenceStatus, establishmentMeans, degreeOfEstablishment."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from bdq_qc.ffdq import (
    ComplianceValue,
    Context,
    Request,
    ResultState,
    ServiceUnavailable,
)
from bdq_qc.ffdq.standard import standard_tests
from bdq_qc.metadata import local, registry
from bdq_qc.metadata.authority import (
    Authority,
    UnsupportedAuthority,
    parse_authority,
)
from bdq_qc.metadata.matching import edit_distance, soundex
from bdq_qc.metadata.vocabulary import Match, Vocabulary
from bdq_qc.providers import ReplayProvider

FIXTURE = Path(__file__).parent / "fixtures" / "gbif_vocabularies.json"
LABELS = [
    f"{kind}_{term}_{suffix}"
    for term in (
        "BASISOFRECORD",
        "DCTYPE",
        "DEGREEOFESTABLISHMENT",
        "ESTABLISHMENTMEANS",
        "OCCURRENCESTATUS",
    )
    for kind, suffix in (("VALIDATION", "STANDARD"), ("AMENDMENT", "STANDARDIZED"))
]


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


def amended(response, term):
    assert response.status is ResultState.AMENDED
    return response.result[term]


# ---- helpers


def test_soundex_matches_commons_codec_simplified():
    assert soundex("Event") == "E153"
    assert soundex("evnt") == "E153"
    assert soundex("Robert") == soundex("Rupert") == "R163"
    assert soundex("Ashcraft") == "A226"  # H and W do not join same-coded letters
    assert soundex("1 2 3") == ""
    assert soundex("a") == "A000"


def test_edit_distance():
    assert edit_distance("kitten", "sitting") == 3
    assert edit_distance("Text", "Texts") == 1
    assert edit_distance("", "ab") == 2


@pytest.mark.parametrize(
    "text, expected",
    [
        (None, Authority.DWC_BASISOFRECORD),
        ("  ", Authority.DWC_BASISOFRECORD),
        ("DARWIN CORE BASISOFRECORD", Authority.DWC_BASISOFRECORD),
        (
            "https://api.gbif.org/v1/vocabularies/EstabllishmentMeans",
            Authority.GBIF_ESTABLISHMENTMEANS,
        ),
    ],
)
def test_parse_authority(text, expected):
    assert parse_authority(text, Authority.DWC_BASISOFRECORD) is expected


@pytest.mark.parametrize("text", ["https://invalid/invalidservice", "somewhere else"])
def test_parse_authority_rejects(text):
    with pytest.raises(UnsupportedAuthority):
        parse_authority(text, Authority.DWC_BASISOFRECORD)


def test_vocabulary_resolution():
    vocabulary = Vocabulary(
        "v", {"alpha": ("Alpha one", "shared"), "beta": ("shared", "Beta (two)")}
    )
    assert vocabulary.resolve("alpha").match is Match.EXACT
    assert vocabulary.resolve("  ALPHA ONE ").term == "alpha"
    ambiguous = vocabulary.resolve("Shared")
    assert ambiguous.match is Match.AMBIGUOUS and ambiguous.candidates == ("alpha", "beta")
    assert vocabulary.resolve("gamma").match is Match.NONE
    assert vocabulary.fragment("be.").term == "beta"
    assert vocabulary.fragment("shared").match is Match.AMBIGUOUS
    assert vocabulary.fragment("b", terms_only=True).match is Match.NONE


# ---- dc:type


@pytest.mark.parametrize("value", local.DCTYPE_LITERALS)
def test_dctype_literals(value):
    v = registry.get("VALIDATION_DCTYPE_STANDARD")
    a = registry.get("AMENDMENT_DCTYPE_STANDARDIZED")
    assert v(value).result is ComplianceValue.COMPLIANT
    assert a(value).status is ResultState.NOT_AMENDED
    for variant in (
        value + " ",
        "https://purl.org/dc/dcmitype/" + value,
        "http://purl.org/dc/dcmitype/" + value,
        value.upper(),
    ):
        assert amended(a(variant), "dc:type") == value, variant


@pytest.mark.parametrize("value", [None, "", "  ", "\u0001"])
def test_dctype_empty(value):
    for label in ("VALIDATION_DCTYPE_STANDARD", "AMENDMENT_DCTYPE_STANDARDIZED"):
        assert registry.get(label)(value).status is ResultState.INTERNAL_PREREQUISITES_NOT_MET


@pytest.mark.parametrize("value", ["null", "dc:type", "StillerImage", "stillimage ", "X"])
def test_dctype_not_compliant(value):
    assert registry.get("VALIDATION_DCTYPE_STANDARD")(value).result is ComplianceValue.NOT_COMPLIANT


def test_dctype_amendment_cases():
    a = registry.get("AMENDMENT_DCTYPE_STANDARDIZED")
    assert amended(a("evnt"), "dc:type") == "Event"
    assert amended(a("stillimage"), "dc:type") == "StillImage"
    for value in ("X", "null", "?"):
        assert a(value).status is ResultState.NOT_AMENDED


# ---- basisOfRecord


@pytest.mark.parametrize("value", local.BASISOFRECORD_LITERALS)
def test_basisofrecord_literals(value):
    assert registry.get("VALIDATION_BASISOFRECORD_STANDARD")(value).result is (
        ComplianceValue.COMPLIANT
    )
    a = registry.get("AMENDMENT_BASISOFRECORD_STANDARDIZED")
    assert a(value).status is ResultState.NOT_AMENDED
    assert amended(a(f" {value} "), "dwc:basisOfRecord") == value
    assert amended(a("https://rs.tdwg.org/dwc/terms/" + value), "dwc:basisOfRecord") == value


@pytest.mark.parametrize(
    "value, expected",
    [
        ("Preserved spec.", "PreservedSpecimen"),
        ("Human obs", "HumanObservation"),
        ("preserved specimen", "PreservedSpecimen"),
        ("Fossil-Specimen", "FossilSpecimen"),
    ],
)
def test_basisofrecord_amendments(value, expected):
    a = registry.get("AMENDMENT_BASISOFRECORD_STANDARDIZED")
    assert amended(a(value), "dwc:basisOfRecord") == expected


@pytest.mark.parametrize("value", ["X", "formalin", "Specimen", "present"])
def test_basisofrecord_not_amended_not_compliant(value):
    assert registry.get("AMENDMENT_BASISOFRECORD_STANDARDIZED")(value).status is (
        ResultState.NOT_AMENDED
    )
    assert registry.get("VALIDATION_BASISOFRECORD_STANDARD")(value).result is (
        ComplianceValue.NOT_COMPLIANT
    )


def test_basisofrecord_authority():
    v = registry.get("VALIDATION_BASISOFRECORD_STANDARD")
    a = registry.get("AMENDMENT_BASISOFRECORD_STANDARDIZED")
    for authority in ("https://invalid/invalidservice", "GBIF Sex Vocabulary"):
        assert v("Taxon", authority).status is ResultState.EXTERNAL_PREREQUISITES_NOT_MET
        assert a("Taxon", authority).status is ResultState.EXTERNAL_PREREQUISITES_NOT_MET
    assert v("Taxon", "dwc:basisOfRecord").result is ComplianceValue.COMPLIANT
    # Empty is checked before the authority
    assert v("", "https://invalid/x").status is ResultState.INTERNAL_PREREQUISITES_NOT_MET
    assert a("", "https://invalid/x").status is ResultState.INTERNAL_PREREQUISITES_NOT_MET


# ---- occurrenceStatus


def test_occurrencestatus_validation():
    v = registry.get("VALIDATION_OCCURRENCESTATUS_STANDARD")
    assert v("present").result is ComplianceValue.COMPLIANT
    assert v("Present").result is ComplianceValue.NOT_COMPLIANT
    assert v("Present", "GBIF OccurrenceStatus Vocabulary").result is ComplianceValue.COMPLIANT
    assert v("present", "GBIF OccurrenceStatus Vocabulary").result is ComplianceValue.NOT_COMPLIANT
    assert v("present", "https://invalid/x").status is ResultState.EXTERNAL_PREREQUISITES_NOT_MET
    assert v("present", "GBIF Sex Vocabulary").status is ResultState.EXTERNAL_PREREQUISITES_NOT_MET
    assert v("  ").status is ResultState.INTERNAL_PREREQUISITES_NOT_MET


@pytest.mark.parametrize(
    "value, expected",
    [(" Present", "present"), ("ABSENT", "absent"), ("1", "present"), ("0", "absent"),
     ("Presente", "present"), ("Aanwezig", "present")],
)  # fmt: skip
def test_occurrencestatus_amendment(bound, value, expected):
    assert (
        amended(
            run(bound, "AMENDMENT_OCCURRENCESTATUS_STANDARDIZED", value), "dwc:occurrenceStatus"
        )
        == expected
    )


@pytest.mark.parametrize("value", ["present", "absent", "X", "null", "?", "detected?"])
def test_occurrencestatus_not_amended(bound, value):
    response = run(bound, "AMENDMENT_OCCURRENCESTATUS_STANDARDIZED", value)
    assert response.status is ResultState.NOT_AMENDED


# ---- GBIF vocabularies


@pytest.mark.parametrize(
    "value, result",
    [("native", ComplianceValue.COMPLIANT), ("introduced", ComplianceValue.COMPLIANT),
     ("Native", ComplianceValue.NOT_COMPLIANT), ("cultivated", ComplianceValue.NOT_COMPLIANT),
     ("?", ComplianceValue.NOT_COMPLIANT), ("null", ComplianceValue.NOT_COMPLIANT)],
)  # fmt: skip
def test_establishmentmeans_validation(bound, value, result):
    assert run(bound, "VALIDATION_ESTABLISHMENTMEANS_STANDARD", value).result is result


@pytest.mark.parametrize(
    "value, expected",
    [("vag.", "vagrant"), ("alien", "introduced"), (" NATIVE ", "native"),
     ("Introducida", "introduced")],
)  # fmt: skip
def test_establishmentmeans_amendment(bound, value, expected):
    assert (
        amended(
            run(bound, "AMENDMENT_ESTABLISHMENTMEANS_STANDARDIZED", value), "dwc:establishmentMeans"
        )
        == expected
    )


@pytest.mark.parametrize("value", ["native", "cultivated", "?", "colony", "null", "nat."])
def test_establishmentmeans_not_amended(bound, value):
    # "nat." is a prefix of the labels of two terms (native, nativeEndemic...), so ambiguous
    assert run(bound, "AMENDMENT_ESTABLISHMENTMEANS_STANDARDIZED", value).status is (
        ResultState.NOT_AMENDED
    )


@pytest.mark.parametrize(
    "value, result",
    [("cultivated", ComplianceValue.COMPLIANT), ("spreading", ComplianceValue.COMPLIANT),
     ("grown in garden", ComplianceValue.NOT_COMPLIANT), ("?", ComplianceValue.NOT_COMPLIANT)],
)  # fmt: skip
def test_degreeofestablishment_validation(bound, value, result):
    assert run(bound, "VALIDATION_DEGREEOFESTABLISHMENT_STANDARD", value).result is result


@pytest.mark.parametrize(
    "value, expected",
    [("capt.", "captive"), ("col.", "colonising"), ("Widespread Invasive", "widespreadInvasive"),
     ("widespreadinvasive", "widespreadInvasive"), ("CASUAL", "casual")],
)  # fmt: skip
def test_degreeofestablishment_amendment(bound, value, expected):
    assert (
        amended(
            run(bound, "AMENDMENT_DEGREEOFESTABLISHMENT_STANDARDIZED", value),
            "dwc:degreeOfEstablishment",
        )
        == expected
    )


@pytest.mark.parametrize("value", ["tree", "?", "null", "casual"])
def test_degreeofestablishment_not_amended(bound, value):
    assert run(bound, "AMENDMENT_DEGREEOFESTABLISHMENT_STANDARDIZED", value).status is (
        ResultState.NOT_AMENDED
    )


GBIF_CALLS = [
    ("VALIDATION_ESTABLISHMENTMEANS_STANDARD", "native"),
    ("AMENDMENT_ESTABLISHMENTMEANS_STANDARDIZED", "native"),
    ("VALIDATION_DEGREEOFESTABLISHMENT_STANDARD", "casual"),
    ("AMENDMENT_DEGREEOFESTABLISHMENT_STANDARDIZED", "casual"),
    ("AMENDMENT_OCCURRENCESTATUS_STANDARDIZED", "present"),
]


@pytest.mark.parametrize("label, value", GBIF_CALLS)
def test_vocabulary_unavailable_is_external(down, label, value):
    assert run(down, label, value).status is ResultState.EXTERNAL_PREREQUISITES_NOT_MET


@pytest.mark.parametrize("label, value", GBIF_CALLS)
def test_empty_beats_unavailable_vocabulary(down, label, value):
    assert run(down, label, "").status is ResultState.INTERNAL_PREREQUISITES_NOT_MET


@pytest.mark.parametrize("label, value", GBIF_CALLS)
def test_authority_must_apply_to_the_term(bound, label, value):
    for authority in ("https://invalid/invalidservice", "GBIF Sex Vocabulary"):
        assert run(bound, label, value, authority).status is (
            ResultState.EXTERNAL_PREREQUISITES_NOT_MET
        )


def test_unbound_test_resolves_its_own_provider():
    from bdq_qc.providers import default_providers_override

    replay = ReplayProvider.from_file(FIXTURE)
    sent = []

    def transport(request, timeout):
        sent.append(request)
        return replay.fetch(request)

    with default_providers_override(transport=transport):
        assert sent == []  # nothing is requested until a Test needs it
        response = registry.get("VALIDATION_ESTABLISHMENTMEANS_STANDARD")("native")
    assert response.result == ComplianceValue.COMPLIANT
    assert sent


def test_unbound_test_reports_a_service_failure_as_a_response():
    from bdq_qc.providers import default_providers_override

    def transport(request, timeout):
        raise OSError("offline")

    with default_providers_override(transport=transport, retries=0):
        # a vocabulary no other test loads through the shared unbound registry
        response = registry.get("VALIDATION_SEX_STANDARD")("male")
    assert response.status == ResultState.EXTERNAL_PREREQUISITES_NOT_MET


def test_parallel_equals_sequential(bound):
    calls = [(label, value) for label, value in GBIF_CALLS for _ in range(1)] * 20
    sequential = [run(bound, label, value) for label, value in calls]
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
        assert [a.role for a in info.arguments][0] == "ActedUpon"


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


def test_runner_replay_option(tmp_path):
    from bdq_qc.runner import main

    data = tmp_path / "d.csv"
    data.write_text(
        '"Label","dwc:establishmentMeans","Response.status","Response.result"\n'
        '"VALIDATION_ESTABLISHMENTMEANS_STANDARD","native","RUN_HAS_RESULT","COMPLIANT"\n'
    )
    args = [str(data), "-o", str(tmp_path / "o.jsonl")]
    assert main(args + ["--replay", f"gbif-vocabularies={FIXTURE}"], registry) == 0
    assert main(args + ["--replay", "nofile"], registry) != 0


def _establishment_data(tmp_path):
    data = tmp_path / "d.csv"
    data.write_text(
        '"Label","dwc:establishmentMeans","Response.status","Response.result"\n'
        '"VALIDATION_ESTABLISHMENTMEANS_STANDARD","native","RUN_HAS_RESULT","COMPLIANT"\n'
    )
    return data


def test_runner_reports_unconfigured_providers(tmp_path, capsys):
    import json

    from bdq_qc.runner import main

    out = tmp_path / "o.jsonl"
    empty = tmp_path / "empty"
    empty.mkdir()
    args = [str(_establishment_data(tmp_path)), "-o", str(out), "--replay-dir", str(empty)]
    assert main(args, registry) == 1  # a bound context is strict, with no fallback
    row = json.loads(out.read_text())
    assert (row["outcome"], row["code"]) == ("unconfigured", "provider_unconfigured")
    assert row["providers"] == ["gbif-vocabularies"]
    assert "--replay" in row["message"]
    err = capsys.readouterr().err
    assert "1 unconfigured" in err and "gbif-vocabularies" in err


def test_runner_needs_no_provider_flags(tmp_path):
    import json

    from bdq_qc.providers import default_providers_override
    from bdq_qc.runner import main

    replay = ReplayProvider.from_file(FIXTURE)
    out = tmp_path / "o.jsonl"
    with default_providers_override(transport=lambda request, timeout: replay.fetch(request)):
        assert main([str(_establishment_data(tmp_path)), "-o", str(out)], registry) == 0
    assert json.loads(out.read_text())["outcome"] == "pass"


def test_runner_replay_dir(tmp_path):
    import json

    from bdq_qc.runner import main

    data = _establishment_data(tmp_path)
    out = tmp_path / "o.jsonl"
    args = [str(data), "-o", str(out)]
    assert main(args + ["--replay-dir", str(FIXTURE.parent)], registry) == 0
    assert json.loads(out.read_text())["outcome"] == "pass"
    # A directory without the fixture leaves the Test unconfigured; a missing one is an error.
    empty = tmp_path / "empty"
    empty.mkdir()
    assert main(args + ["--replay-dir", str(empty)], registry) == 1
    assert json.loads(out.read_text())["outcome"] == "unconfigured"
    assert main(args + ["--replay-dir", str(tmp_path / "none")], registry) == 2
    # --replay takes precedence over the directory, and replay never falls back to the network.
    assert (
        main(
            args + ["--replay-dir", str(empty), "--replay", f"gbif-vocabularies={FIXTURE}"],
            registry,
        )
        == 0
    )
