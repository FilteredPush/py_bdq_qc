"""Step 10: the NAME NotEmpty Tests and VALIDATION_SCIENTIFICNAMEID_COMPLETE."""

import json
from pathlib import Path

import pytest

from bdq_qc.ffdq import ComplianceValue, ResultState
from bdq_qc.sciname import identifier, notempty

_DATA = Path(__file__).parent / "data"
_SINGLE = {
    "dwc:scientificName": notempty.validation_scientificname_notempty,
    "dwc:scientificNameID": notempty.validation_scientificnameid_notempty,
    "dwc:taxonRank": notempty.validation_taxonrank_notempty,
    "dwc:kingdom": notempty.validation_kingdom_notempty,
    "dwc:scientificNameAuthorship": notempty.validation_scientificnameauthorship_notempty,
    "dwc:namePublishedInYear": notempty.validation_namepublishedinyear_notempty,
}


@pytest.mark.parametrize("term", _SINGLE)
def test_single_term_notempty(term):
    function = _SINGLE[term]
    for value in (None, "", " ", "\x00", "\t\n"):
        response = function(value)
        assert response.result is ComplianceValue.NOT_COMPLIANT
        assert response.comment == f"No value provided for {term}."
    for value in ("x", "null", "\u00a0"):
        response = function(value)
        assert response.result is ComplianceValue.COMPLIANT
        assert response.comment == f"Some value provided for {term}."


def test_taxon_notempty_any_of_25_terms():
    function = notempty.validation_taxon_notempty
    empty = [None] * 25
    response = function(*empty)
    assert response.result is ComplianceValue.NOT_COMPLIANT
    assert response.comment == "No value provided for any Taxon term."
    for index in range(25):
        values = [" "] * 25
        values[index] = "x"
        response = function(*values)
        assert response.result is ComplianceValue.COMPLIANT
        assert response.comment == "Some value provided for at least one Taxon term."


def test_scientificnameid_complete_prerequisite():
    for value in (None, "", " ", "\x00"):
        response = identifier.validation_scientificnameid_complete(value)
        assert response.status is ResultState.INTERNAL_PREREQUISITES_NOT_MET
        assert response.result is None


def test_recorded_java_results():
    with (_DATA / "sciname_id_java_parity.jsonl").open(encoding="utf-8") as handle:
        rows = [json.loads(line) for line in handle]
    assert len(rows) > 250
    for row in rows:
        response = identifier.validation_scientificnameid_complete(*row["args"])
        state, value = row.get("python", row["java"])
        assert response.status.value == state, row
        result = response.result
        assert (result.value if result is not None else None) == value, row
        assert ("note" in row) == ("python" in row)


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("urn:lsid:ipni.org:names:68749-2", True),
        ("urn:lsid:a:b", False),
        ("urn:isbn:0451450523", True),
        ("urn:X-999:string", False),
        ("https://www.gbif.org/species/", False),
        ("https://www.gbif.org/species/2529789", True),
        ("gbif:2529789", True),
        ("123", False),
    ],
)
def test_examples(value, expected):
    response = identifier.validation_scientificnameid_complete(value)
    assert (response.result is ComplianceValue.COMPLIANT) is expected
