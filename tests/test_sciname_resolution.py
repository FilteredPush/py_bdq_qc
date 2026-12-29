"""Step 12: scientific-name resolution, classification consistency and the two amendments.

Authority answers come from a fake transport behind real providers; strict replay of the
TG2 rows is covered by the recorded fixtures (see ``test_recorded_rows_pass``).
"""

import csv
import json
import re
from pathlib import Path

import pytest

from bdq_qc.ffdq import ComplianceValue, Request, Response, ResultState
from bdq_qc.ffdq.registry import arguments
from bdq_qc.providers import replay_context, standard_context
from bdq_qc.runner import bind, run_row
from bdq_qc.sciname import authorship, registry
from bdq_qc.sciname.resolution import split_name_authorship

FIXTURES = Path(__file__).parent / "fixtures"
SEARCH = "https://api.checklistbank.org/dataset/3LR/nameusage/search"
DATASET = "https://api.checklistbank.org/dataset/3LR/"
CHRONOS = {
    "id": "T1",
    "name": {"scientificName": "Chicoreus palmarosae", "authorship": "Lamarck, 1822"},
}
MOLLUSCA = [
    {"id": "K", "name": "Animalia", "rank": "kingdom"},
    {"id": "P", "name": "Mollusca", "rank": "phylum"},
    {"id": "F", "name": "Muricidae", "rank": "family"},
]


def item(uid, name, authorship_="", rank="species", status="accepted", accepted=None, higher=()):
    usage = {
        "id": uid,
        "status": status,
        "name": {"scientificName": name, "authorship": authorship_, "rank": rank},
    }
    if accepted:
        usage["accepted"] = {"id": accepted}
    return {"usage": usage, "classification": list(higher)}


class Authority:
    """A fake ChecklistBank: searches by (q, rank), usages and synonyms by id."""

    def __init__(self, searches=None, usages=None, classifications=None, synonyms=None):
        self.searches = searches or {}
        self.usages = usages or {}
        self.classifications = classifications or {}
        self.synonyms = synonyms or {}
        self.failing = False
        self.seen = []

    def __call__(self, request, timeout):
        self.seen.append(request)
        if self.failing:
            return Response(500, "boom")
        params = dict(request.params)
        if request.url == SEARCH:
            found = self.searches.get((params["q"], params.get("rank")), [])
            return Response(
                200, json.dumps({"total": len(found), "result": found} if found else {"total": 0})
            )
        tail = request.url.removeprefix(DATASET)
        table = None
        if m := re.fullmatch(r"nameusage/(\w+)", tail):
            table, key = self.usages, m.group(1)
        elif m := re.fullmatch(r"taxon/(\w+)/classification", tail):
            table, key = self.classifications, m.group(1)
        elif m := re.fullmatch(r"taxon/(\w+)/synonyms", tail):
            table, key = self.synonyms, m.group(1)
        if table is None or key not in table:
            return Response(404, "")
        return Response(200, json.dumps(table[key]))


def bound_tests(authority):
    context = standard_context(transport=authority, retries=0, sleep=lambda s: None)
    return registry.bind(context)


def run(authority, label, **terms):
    function = bound_tests(authority).lookup(label)
    row = {
        f"dwc:{k}" if k != "sourceAuthority" else "bdqval:sourceAuthority": v
        for k, v in terms.items()
    }
    row = {
        term: row.get(term, "")
        for _, annotation in arguments(function)
        for term in [annotation.term]
    } | row
    kwargs, _ = bind(function, row)
    return function(**kwargs)


def one(rank="species"):
    return Authority(
        searches={
            ("Chicoreus palmarosae", None): [
                item("T1", "Chicoreus palmarosae", "Lamarck, 1822", higher=MOLLUSCA)
            ]
        }
    )


# --- authorship comparator ---


@pytest.mark.parametrize(
    ("left", "right", "accepted"),
    [
        ("Lamarck, 1822", "Lamarck, 1822", True),
        ("Lamarck 1822", "Lamarck, 1822", True),
        ("Lamarck", "Lamarck, 1822", True),
        ("Lamarck, 1822", "Linnaeus, 1758", False),
        ("Perry, 1811", "Perry, 1812", False),
    ],
)
def test_authorship_comparison(left, right, accepted):
    from bdq_qc.sciname.resolution import _ACCEPTED_AUTHORSHIP

    assert (authorship.compare(left, right).match_type in _ACCEPTED_AUTHORSHIP) is accepted


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Chicoreus palmarosae (Lamarck, 1822)", ("Chicoreus palmarosae", "(Lamarck, 1822)")),
        ("Harpullia pendula Planch. ex F.Muell.", ("Harpullia pendula", "Planch. ex F.Muell.")),
        ("Carex acuta subsp. nigra Smith", ("Carex acuta subsp. nigra", "Smith")),
        ("Capulus intort", ("Capulus intort", "")),
        ("x", ("x", "")),
    ],
)
def test_split_name_authorship(text, expected):
    assert split_name_authorship(text) == expected


# --- VALIDATION_SCIENTIFICNAME_FOUND ---


@pytest.mark.parametrize(
    ("name", "result"),
    [
        ("Chicoreus palmarosae", ComplianceValue.COMPLIANT),
        ("Chicoreus palmarosae Lamarck, 1822", ComplianceValue.COMPLIANT),
        ("Chicoreus palmarosae Linnaeus, 1758", ComplianceValue.NOT_COMPLIANT),
        ("Chicoreus palmarosa", ComplianceValue.NOT_COMPLIANT),
    ],
)
def test_found(name, result):
    response = run(one(), "VALIDATION_SCIENTIFICNAME_FOUND", scientificName=name)
    assert (response.status, response.result) == (ResultState.RUN_HAS_RESULT, result)


def test_found_prerequisites_and_service_failure():
    empty = run(one(), "VALIDATION_SCIENTIFICNAME_FOUND", scientificName="")
    assert empty.status == ResultState.INTERNAL_PREREQUISITES_NOT_MET
    unusable = run(
        one(),
        "VALIDATION_SCIENTIFICNAME_FOUND",
        scientificName="A b",
        sourceAuthority="https://invalid/x",
    )
    assert unusable.status == ResultState.EXTERNAL_PREREQUISITES_NOT_MET
    failing = one()
    failing.failing = True
    down = run(failing, "VALIDATION_SCIENTIFICNAME_FOUND", scientificName="Chicoreus palmarosae")
    assert down.status == ResultState.EXTERNAL_PREREQUISITES_NOT_MET


# --- AMENDMENT_SCIENTIFICNAMEID_FROM_TAXON ---


def test_scientificnameid_filled_in_from_single_match():
    response = run(
        one(),
        "AMENDMENT_SCIENTIFICNAMEID_FROM_TAXON",
        scientificName="Chicoreus palmarosae",
        kingdom="Animalia",
    )
    assert response.status == ResultState.FILLED_IN
    assert response.result == {"dwc:scientificNameID": "col:T1"}


def test_scientificnameid_not_amended_cases():
    # a conflicting kingdom, an existing identifier, several matches and no match
    authority = one()
    mismatch = run(
        authority,
        "AMENDMENT_SCIENTIFICNAMEID_FROM_TAXON",
        scientificName="Chicoreus palmarosae",
        kingdom="Plantae",
    )
    assert mismatch.status == ResultState.NOT_AMENDED
    existing = run(
        authority,
        "AMENDMENT_SCIENTIFICNAMEID_FROM_TAXON",
        scientificName="Chicoreus palmarosae",
        scientificNameID="col:X",
    )
    assert existing.status == ResultState.INTERNAL_PREREQUISITES_NOT_MET
    twice = Authority(
        searches={
            ("Ab cd", None): [
                item("1", "Ab cd", higher=MOLLUSCA),
                item("2", "Ab cd", higher=MOLLUSCA),
            ]
        }
    )
    assert (
        run(twice, "AMENDMENT_SCIENTIFICNAMEID_FROM_TAXON", scientificName="Ab cd").status
        == ResultState.NOT_AMENDED
    )
    assert (
        run(Authority(), "AMENDMENT_SCIENTIFICNAMEID_FROM_TAXON", scientificName="Zz zz").status
        == ResultState.NOT_AMENDED
    )
    nothing = run(
        authority, "AMENDMENT_SCIENTIFICNAMEID_FROM_TAXON", sourceAuthority="https://invalid/x"
    )
    assert nothing.status == ResultState.INTERNAL_PREREQUISITES_NOT_MET


def test_scientificnameid_assembled_from_parts_and_service_failure():
    parts = run(
        one(),
        "AMENDMENT_SCIENTIFICNAMEID_FROM_TAXON",
        genericName="Chicoreus",
        specificEpithet="palmarosae",
    )
    assert parts.result == {"dwc:scientificNameID": "col:T1"}
    failing = one()
    failing.failing = True
    assert (
        run(
            failing, "AMENDMENT_SCIENTIFICNAMEID_FROM_TAXON", scientificName="Chicoreus palmarosae"
        ).status
        == ResultState.EXTERNAL_PREREQUISITES_NOT_MET
    )


# --- VALIDATION_TAXON_UNAMBIGUOUS ---


def test_taxon_unambiguous_single_ambiguous_and_by_identifier():
    two = Authority(
        searches={
            ("Graphis", None): [
                item(
                    "1",
                    "Graphis",
                    rank="genus",
                    higher=[{"id": "K", "name": "Fungi", "rank": "kingdom"}],
                ),
                item(
                    "2",
                    "Graphis",
                    rank="genus",
                    higher=[{"id": "K", "name": "Animalia", "rank": "kingdom"}],
                ),
            ]
        },
        usages={"ABC": item("ABC", "Graphis", rank="genus")["usage"]},
        classifications={"ABC": []},
    )
    ambiguous = run(two, "VALIDATION_TAXON_UNAMBIGUOUS", scientificName="Graphis")
    assert ambiguous.result == ComplianceValue.NOT_COMPLIANT
    resolved = run(
        two, "VALIDATION_TAXON_UNAMBIGUOUS", scientificName="Graphis", kingdom="Animalia"
    )
    assert resolved.result == ComplianceValue.COMPLIANT
    assert (
        run(two, "VALIDATION_TAXON_UNAMBIGUOUS", scientificNameID="col:ABC").result
        == ComplianceValue.COMPLIANT
    )
    assert (
        run(two, "VALIDATION_TAXON_UNAMBIGUOUS", scientificNameID="col:ZZZ").result
        == ComplianceValue.NOT_COMPLIANT
    )
    assert (
        run(
            two,
            "VALIDATION_TAXON_UNAMBIGUOUS",
            scientificNameID="https://www.catalogueoflife.org/data/taxon/",
        ).result
        == ComplianceValue.NOT_COMPLIANT
    )
    assert (
        run(two, "VALIDATION_TAXON_UNAMBIGUOUS").status
        == ResultState.INTERNAL_PREREQUISITES_NOT_MET
    )


def test_taxon_unambiguous_synonym_with_same_authorship_counts_once_and_failure_is_external():
    authority = Authority(
        searches={
            ("Ab cd", None): [
                item("1", "Ab cd", "Smith, 1900", higher=MOLLUSCA),
                item("2", "Ab cd", "Smith, 1900", status="synonym", accepted="1", higher=MOLLUSCA),
            ]
        }
    )
    response = run(
        authority,
        "VALIDATION_TAXON_UNAMBIGUOUS",
        scientificName="Ab cd",
        scientificNameAuthorship="Smith, 1900",
        kingdom="Animalia",
    )
    assert response.result == ComplianceValue.COMPLIANT
    authority.failing = True
    assert (
        run(authority, "VALIDATION_TAXON_UNAMBIGUOUS", scientificName="Ab cd").status
        == ResultState.EXTERNAL_PREREQUISITES_NOT_MET
    )


# --- AMENDMENT_SCIENTIFICNAME_FROM_SCIENTIFICNAMEID ---


def test_scientificname_from_id():
    authority = Authority(
        usages={"6LFPW": item("6LFPW", "Harpullia pendula", "Planch. ex F.Muell.")["usage"]},
        classifications={"6LFPW": []},
    )
    filled = run(
        authority, "AMENDMENT_SCIENTIFICNAME_FROM_SCIENTIFICNAMEID", scientificNameID="col:6LFPW"
    )
    assert (filled.status, filled.result) == (
        ResultState.FILLED_IN,
        {"dwc:scientificName": "Harpullia pendula Planch. ex F.Muell."},
    )
    label = "AMENDMENT_SCIENTIFICNAME_FROM_SCIENTIFICNAMEID"
    assert run(authority, label, scientificNameID="col:8a").status == ResultState.NOT_AMENDED
    assert (
        run(authority, label, scientificNameID="https://www.catalogueoflife.org/data/taxon/").status
        == ResultState.NOT_AMENDED
    )
    assert (
        run(authority, label, scientificNameID="12345").status
        == ResultState.INTERNAL_PREREQUISITES_NOT_MET
    )
    assert (
        run(authority, label, scientificNameID="col:6LFPW", scientificName="X y").status
        == ResultState.INTERNAL_PREREQUISITES_NOT_MET
    )
    assert run(authority, label).status == ResultState.INTERNAL_PREREQUISITES_NOT_MET
    assert (
        run(
            authority, label, scientificNameID="col:6LFPW", sourceAuthority="https://invalid/x"
        ).status
        == ResultState.EXTERNAL_PREREQUISITES_NOT_MET
    )
    authority.failing = True
    assert (
        run(authority, label, scientificNameID="col:6LFPW").status
        == ResultState.EXTERNAL_PREREQUISITES_NOT_MET
    )


# --- VALIDATION_CLASSIFICATION_CONSISTENT ---


def classification_authority():
    squamata = [
        item(
            "R",
            "Squamata",
            rank="order",
            higher=[
                {"id": "K", "name": "Animalia", "rank": "kingdom"},
                {"id": "C", "name": "Reptilia", "rank": "class"},
            ],
        ),
    ]
    muricidae = item(
        "F",
        "Muricidae",
        rank="family",
        higher=[
            {"id": "K", "name": "Animalia", "rank": "kingdom"},
            {"id": "P", "name": "Mollusca", "rank": "phylum"},
        ],
    )
    return Authority(
        searches={
            ("Squamata", "order"): squamata,
            ("Muricidae", "family"): [muricidae],
            ("Squamata", "class"): [],
            ("Plantae", "kingdom"): [item("PL", "Plantae", rank="kingdom")],
            ("Animalia", "kingdom"): [item("AN", "Animalia", rank="kingdom")],
            ("Mollusca", "phylum"): [
                item(
                    "MO",
                    "Mollusca",
                    rank="phylum",
                    higher=[{"id": "K", "name": "Animalia", "rank": "kingdom"}],
                )
            ],
        }
    )


@pytest.mark.parametrize(
    ("terms", "status", "result"),
    [
        (
            {"kingdom": "Animalia", "phylum": "Mollusca", "family": "Muricidae"},
            ResultState.RUN_HAS_RESULT,
            ComplianceValue.COMPLIANT,
        ),
        (
            {"kingdom": "Plantae", "phylum": "Mollusca", "family": "Muricidae"},
            ResultState.RUN_HAS_RESULT,
            ComplianceValue.NOT_COMPLIANT,
        ),
        ({"family": "Unknownidae"}, ResultState.RUN_HAS_RESULT, ComplianceValue.NOT_COMPLIANT),
        ({}, ResultState.INTERNAL_PREREQUISITES_NOT_MET, None),
    ],
)
def test_classification(terms, status, result):
    response = run(classification_authority(), "VALIDATION_CLASSIFICATION_CONSISTENT", **terms)
    assert (response.status, response.result) == (status, result)


def test_classification_shifted_rank_and_external():
    authority = classification_authority()
    authority.searches[("Squamata", "class")] = [item("S", "Squamata", rank="class")]
    response = run(
        authority,
        "VALIDATION_CLASSIFICATION_CONSISTENT",
        **{"kingdom": "Animalia", "class": "Squamata"},
    )
    assert response.status == ResultState.RUN_HAS_RESULT
    unsupported = run(
        authority,
        "VALIDATION_CLASSIFICATION_CONSISTENT",
        kingdom="Animalia",
        sourceAuthority="GBIF Backbone Taxonomy",
    )
    assert unsupported.status == ResultState.EXTERNAL_PREREQUISITES_NOT_MET
    authority.failing = True
    down = run(authority, "VALIDATION_CLASSIFICATION_CONSISTENT", family="Muricidae")
    assert down.status == ResultState.EXTERNAL_PREREQUISITES_NOT_MET


# --- VALIDATION_CLASSIFICATION_CONSISTENT in WoRMS and IRMNG ---


def aphia_taxa():
    def record(name, rank_id, rank, **higher):
        return {"scientificname": name, "taxonRankID": rank_id, "rank": rank, **higher}

    muricidae = {
        "kingdom": "Animalia",
        "phylum": "Mollusca",
        "class": "Gastropoda",
        "order": "Neogastropoda",
    }
    return {
        "Muricidae": [record("Muricidae", 140, "Family", **muricidae)],
        "Chicoreus": [
            record("Chicoreus", 180, "Genus", family="Muricidae", **muricidae),
            record("Chicoreus", 180, "Genus", family="Elsewhere", kingdom="Plantae"),
        ],
        "Animalia": [record("Animalia", 10, "Kingdom", kingdom="Animalia")],
        # present, but only as a genus
        "Mollusca": [record("Mollusca", 180, "Genus", kingdom="Animalia")],
    }


@pytest.mark.parametrize(
    ("authority", "url"),
    [("WoRMS", "marinespecies.org"), ("IRMNG", "irmng.org")],
)
@pytest.mark.parametrize(
    ("terms", "status", "result"),
    [
        (
            {
                "kingdom": "Animalia",
                "phylum": "Mollusca",
                "class": "Gastropoda",
                "family": "Muricidae",
            },
            ResultState.RUN_HAS_RESULT,
            ComplianceValue.COMPLIANT,
        ),
        (
            {"kingdom": "Animalia", "family": "Muricidae", "genus": "Chicoreus"},
            ResultState.RUN_HAS_RESULT,
            ComplianceValue.COMPLIANT,
        ),
        # every rank above the lowest one is compared, not only the kingdom
        (
            {"kingdom": "Animalia", "phylum": "Chordata", "family": "Muricidae"},
            ResultState.RUN_HAS_RESULT,
            ComplianceValue.NOT_COMPLIANT,
        ),
        (
            {"kingdom": "Animalia", "family": "Chicoreus", "genus": "Chicoreus"},
            ResultState.RUN_HAS_RESULT,
            ComplianceValue.NOT_COMPLIANT,
        ),
        ({"family": "Unknownidae"}, ResultState.RUN_HAS_RESULT, ComplianceValue.NOT_COMPLIANT),
        # found, but at another rank
        ({"phylum": "Mollusca"}, ResultState.RUN_HAS_RESULT, ComplianceValue.NOT_COMPLIANT),
    ],
)
def test_classification_in_worms_and_irmng(authority, url, terms, status, result):
    taxa = aphia_taxa()

    def transport(request, timeout):
        assert url in request.url
        name = request.url.rsplit("/", 1)[1]
        return Response(200, json.dumps(taxa[name])) if name in taxa else Response(204, "")

    response = run(
        transport, "VALIDATION_CLASSIFICATION_CONSISTENT", sourceAuthority=authority, **terms
    )
    assert (response.status, response.result) == (status, result)
    assert response.comment


def test_classification_in_worms_service_failure():
    response = run(
        lambda request, timeout: Response(500, "boom"),
        "VALIDATION_CLASSIFICATION_CONSISTENT",
        family="Muricidae",
        sourceAuthority="WoRMS",
    )
    assert response.status == ResultState.EXTERNAL_PREREQUISITES_NOT_MET


# --- WoRMS and IRMNG ---


def test_worms_lookup_and_identifier():
    record = {
        "AphiaID": 208134,
        "scientificname": "Chicoreus palmarosae",
        "authority": "(Lamarck, 1822)",
        "rank": "Species",
        "kingdom": "Animalia",
        "lsid": "urn:lsid:marinespecies.org:taxname:208134",
        "valid_AphiaID": 208134,
    }

    def transport(request, timeout):
        if "AphiaRecordsByName" in request.url:
            return Response(200, json.dumps([record]))
        if request.url.endswith("AphiaRecordByAphiaID/208134"):
            return Response(200, json.dumps(record))
        return Response(204, "")

    amend = run(
        transport,
        "AMENDMENT_SCIENTIFICNAMEID_FROM_TAXON",
        scientificName="Chicoreus palmarosae",
        sourceAuthority="WoRMS",
    )
    assert amend.result == {"dwc:scientificNameID": "urn:lsid:marinespecies.org:taxname:208134"}
    name = run(
        transport,
        "AMENDMENT_SCIENTIFICNAME_FROM_SCIENTIFICNAMEID",
        scientificNameID="urn:lsid:marinespecies.org:taxname:208134",
        sourceAuthority="WoRMS",
    )
    assert name.result == {"dwc:scientificName": "Chicoreus palmarosae (Lamarck, 1822)"}
    missing = run(
        transport,
        "VALIDATION_TAXON_UNAMBIGUOUS",
        scientificNameID="urn:lsid:marinespecies.org:taxname:1",
        sourceAuthority="WoRMS",
    )
    assert missing.result == ComplianceValue.NOT_COMPLIANT
    not_integer = run(
        transport,
        "VALIDATION_TAXON_UNAMBIGUOUS",
        scientificNameID="urn:lsid:marinespecies.org:taxname:x",
        sourceAuthority="WoRMS",
    )
    assert not_integer.result == ComplianceValue.NOT_COMPLIANT


# --- strict replay of the TG2 rows ---

NAME_LABELS = {
    "VALIDATION_SCIENTIFICNAME_FOUND",
    "VALIDATION_TAXON_UNAMBIGUOUS",
    "VALIDATION_CLASSIFICATION_CONSISTENT",
    "AMENDMENT_SCIENTIFICNAMEID_FROM_TAXON",
    "AMENDMENT_SCIENTIFICNAME_FROM_SCIENTIFICNAMEID",
}
TG2 = Path(__file__).resolve().parents[2] / "bdq/tg2/_review/docs/guide/implementers"


@pytest.mark.skipif(not TG2.exists(), reason="tdwg/bdq checkout not available")
def test_recorded_rows_pass():
    context = replay_context(
        {
            "catalogue-of-life": FIXTURES / "name_catalogue_of_life.json",
            "worms": FIXTURES / "name_worms.json",
            "irmng": FIXTURES / "name_irmng.json",
        }
    )
    bound = registry.bind(context)
    outcomes = []
    for name in ("TG2_test_validation_data.csv", "TG2_test_validation_data_nonprintingchars.csv"):
        with open(TG2 / name, encoding="utf-8-sig", newline="") as handle:
            outcomes += [
                run_row(r, bound)["outcome"]
                for r in csv.DictReader(handle)
                if r["Label"] in NAME_LABELS
            ]
    assert len(outcomes) == 101
    assert set(outcomes) == {"pass"}


def test_recorded_requests_are_strict():
    context = replay_context({"catalogue-of-life": FIXTURES / "name_catalogue_of_life.json"})
    provider = context.provider("catalogue-of-life")
    with pytest.raises(LookupError):
        provider.fetch(Request.of(SEARCH, {"q": "Never recorded"}))
