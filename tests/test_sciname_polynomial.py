"""Step 10: the GBIF name parser port and VALIDATION_POLYNOMIAL_CONSISTENT."""

import json
from pathlib import Path

import pytest

from bdq_qc.ffdq import ComplianceValue, ResultState
from bdq_qc.sciname import parser, polynomial

_DATA = Path(__file__).parent / "data"


def _rows(name):
    with (_DATA / name).open(encoding="utf-8") as handle:
        return [json.loads(line) for line in handle]


def test_parser_matches_recorded_java_results():
    rows = _rows("sciname_parse_java_parity.jsonl")
    assert len(rows) > 2000
    for row in rows:
        try:
            parsed = parser.parse(row["args"][0])
            actual = [
                "PARSED",
                parsed.genus,
                parsed.specific,
                parsed.infraspecific,
                parsed.uninomial,
                parsed.rank,
            ]
        except parser.UnparsableName:
            actual = ["UNPARSABLE"]
        assert actual == row.get("python", row["java"]), row


def test_polynomial_matches_recorded_java_results():
    rows = _rows("sciname_polynomial_java_parity.jsonl")
    assert len(rows) > 3000
    for row in rows:
        state, value = row.get("python", row["java"])
        if state == "EXCEPTION":
            with pytest.raises(ValueError):
                polynomial.validation_polynomial_consistent(*row["args"])
            assert "note" in row
            continue
        response = polynomial.validation_polynomial_consistent(*row["args"])
        assert response.status.value == state, row
        result = response.result
        assert (result.value if result is not None else None) == value, row
        assert ("note" in row) == ("python" in row)


@pytest.mark.parametrize(
    ("args", "status", "result"),
    [
        (
            ("Puma concolor", "Puma", "concolor", None),
            ResultState.RUN_HAS_RESULT,
            ComplianceValue.COMPLIANT,
        ),
        (
            ("Puma concolor", "Felis", "concolor", None),
            ResultState.RUN_HAS_RESULT,
            ComplianceValue.NOT_COMPLIANT,
        ),
        (
            ("Puma concolor L.", "Puma", "concolor", None),
            ResultState.RUN_HAS_RESULT,
            ComplianceValue.COMPLIANT,
        ),
        (
            ("Puma concolor L.", "Puma", "leo", None),
            ResultState.RUN_HAS_RESULT,
            ComplianceValue.NOT_COMPLIANT,
        ),
        (("", "Puma", None, None), ResultState.INTERNAL_PREREQUISITES_NOT_MET, None),
        (("Puma concolor", " ", None, "\x00"), ResultState.INTERNAL_PREREQUISITES_NOT_MET, None),
        (
            ("(Puma concolor", "Puma", "concolor", None),
            ResultState.RUN_HAS_RESULT,
            ComplianceValue.NOT_COMPLIANT,
        ),
    ],
)
def test_polynomial_examples(args, status, result):
    response = polynomial.validation_polynomial_consistent(*args)
    assert response.status is status
    assert response.result is result


def test_unparsable_name_is_not_compliant_unlike_java():
    response = polynomial.validation_polynomial_consistent("(Abies alba", None, "alba", None)
    assert response.result is ComplianceValue.NOT_COMPLIANT
    assert response.comment == "Unable to parse dwc:scientificName."
