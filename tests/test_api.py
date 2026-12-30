"""Step 1a: shared predicate, numeric helpers, response adapters, public API and runner."""

import json
import logging
from pathlib import Path
from typing import Annotated

import pytest

from bdq_qc.ffdq import (
    DEFECT_COMMENT,
    ActedUpon,
    ComplianceValue,
    Consulted,
    DQResponse,
    IssueValue,
    Parameter,
    Registry,
    ResultState,
    is_empty,
    is_not_empty,
    parse_float,
    parse_float_or_none,
    parse_int,
    parse_int_or_none,
    parse_response_list,
    response_matches,
    standard_tests,
    validation,
)
from bdq_qc.runner import main as run_main
from bdq_qc.runner.data import read_rows

DATA = Path(__file__).parent / "data"
MANIFEST = Path(__file__).parent / "manifests" / "test_coverage.csv"

# --- bdqval:Empty / NotEmpty (guide 2.2.1) --------------------------------------------------


@pytest.mark.parametrize(
    "value", [None, "", " ", "\t", "\n", "\r\n", "\x00", "\x0e\x0f", " \x00\x1f ", "\x20"]
)
def test_empty_values(value):
    assert is_empty(value) and not is_not_empty(value)


@pytest.mark.parametrize(
    "value",
    [
        "none",
        "null",
        "None",
        "NULL",
        "\\N",
        "0",
        "a\x00",
        "\x00a",
        "\x7f",
        "\x85",
        "\u00a0",
        "[null]",
    ],
)
def test_not_empty_values(value):
    assert is_not_empty(value) and not is_empty(value)


def test_empty_rejects_non_string_input():
    with pytest.raises(TypeError):
        is_empty(0)  # type: ignore[arg-type]


def test_nonprinting_fixture_is_read_with_its_nul_bytes():
    rows = list(read_rows(DATA / "nonprinting_extract.csv", ("Label",)))
    assert len(rows) == 199
    assert sum(v.count("\x00") for r in rows for v in r.values()) == 109


# --- strict numbers (modelled on NumberUtilsTest) -------------------------------------------


@pytest.mark.parametrize(
    ("text", "number"),
    [
        ("29", 29),
        ("29.0", 29),
        ("0", 0),
        ("-5", -5),
        ("+5", 5),
        (" 29.0 ", 29),
        ("\t10.0\n", 10),
        ("1.0E2", 100),
        ("-999.0", -999),
        ("0.0", 0),
    ],
)
def test_parse_int_accepts(text, number):
    assert parse_int(text) == number


@pytest.mark.parametrize(
    "text",
    [
        None,
        "",
        "   ",
        "29.5",
        "5.99",
        "abc",
        "29abc",
        "1_000",
        "nan",
        "inf",
        "١٢",
        "1e30",
        "9" * 30,
    ],
)
def test_parse_int_rejects(text):
    with pytest.raises(ValueError):
        parse_int(text)


def test_parse_optional_numbers():
    assert parse_int_or_none(None) is None
    assert parse_int_or_none("   ") is None
    assert parse_int_or_none("12.0") == 12
    assert parse_float_or_none("") is None
    with pytest.raises(ValueError):
        parse_int_or_none("x")
    assert parse_float("-12.5") == -12.5
    assert parse_float(".5") == 0.5
    for bad in ("nan", "inf", "1e999", "1,5", "0x10", "1 2", ""):
        with pytest.raises(ValueError):
            parse_float(bad)


# --- response-list adapter (modelled on ResponseListParserTest) -----------------------------

G1 = "0493bcfb-652e-4d17-815b-b0cce0742fbe"
G2 = "4f2bf8fd-fc5c-493f-a44c-e7b16153c803"
G3 = "ad0c8855-de69-4843-a80c-a5387d20fbc8"


def test_response_list_empty():
    assert parse_response_list("") == [] == parse_response_list(None) == parse_response_list("  ")


def test_response_list_validations_and_issue():
    items = parse_response_list(
        f'{G1}: Response.status=RUN_HAS_RESULT, Response.result="COMPLIANT"'
        f' | {G2}: Response.status=RUN_HAS_RESULT, Response.result="NOT_COMPLIANT"'
        f' | {G3}: Response.status=INTERNAL_PREREQUISITES_NOT_MET, Response.result=""'
        f' | {G3.replace("a", "b")}: Response.status=RUN_HAS_RESULT, Response.result="NOT_ISSUE"'
    )
    assert [i.test_guid for i in items][:3] == [G1, G2, G3]
    assert items[0].response == DQResponse(ResultState.RUN_HAS_RESULT, ComplianceValue.COMPLIANT)
    assert items[1].response.result is ComplianceValue.NOT_COMPLIANT
    assert items[2].response == DQResponse(ResultState.INTERNAL_PREREQUISITES_NOT_MET, None)
    assert items[3].response.result is IssueValue.NOT_ISSUE


def test_response_list_amendments():
    items = parse_response_list(
        "6d0a0c10-5e4a-4759-b448-88932f399812: Response.status=FILLED_IN,"
        ' Response.result="{"dwc:eventDate":"2025-03-12"}"'
        ' | 07c28ace-561a-476e-a9b9-3d5ad6e35933: Response.status=NOT_AMENDED, Response.result=""'
    )
    assert items[0].response.result == {"dwc:eventDate": "2025-03-12"}
    assert items[1].response == DQResponse(ResultState.NOT_AMENDED, None)


@pytest.mark.parametrize(
    "text",
    [
        "not a response",
        f'{G1}: Response.status=RUN_HAS_RESULT, Response.result="COMPLIANT" | {G1}: '
        'Response.status=RUN_HAS_RESULT, Response.result="NOT_COMPLIANT"',
        f'{G1}: Response.status=BOGUS, Response.result=""',
        f'{G1}: Response.status=RUN_HAS_RESULT, Response.result="MAYBE"',
        f'{G1}: Response.status=AMENDED, Response.result="{{"dwc:year":1}}"',
    ],
)
def test_response_list_rejects_malformed(text):
    with pytest.raises(ValueError):
        parse_response_list(text)


# --- response comparison (modelled on ResponseComparisonTest) -------------------------------


def test_response_matches():
    ok = DQResponse(ResultState.RUN_HAS_RESULT, ComplianceValue.COMPLIANT)
    assert response_matches(ok, "RUN_HAS_RESULT", "COMPLIANT")
    assert not response_matches(ok, "RUN_HAS_RESULT", "NOT_COMPLIANT")
    assert not response_matches(ok, "INTERNAL_PREREQUISITES_NOT_MET", "")
    assert response_matches(
        DQResponse(ResultState.RUN_HAS_RESULT, 259200), "RUN_HAS_RESULT", "259200"
    )
    unmet = DQResponse(ResultState.INTERNAL_PREREQUISITES_NOT_MET)
    assert response_matches(unmet, "INTERNAL_PREREQUISITES_NOT_MET", "")
    assert not response_matches(unmet, "INTERNAL_PREREQUISITES_NOT_MET", "NOT_REPORTED")
    assert not response_matches(unmet, "INTERNAL_PREREQUISITES_NOT_MET", "0")


# --- public API: lookup, metadata, run_test, no-raise ---------------------------------------


@validation(
    label="VALIDATION_API_EXAMPLE",
    guid="aaaa1111-0000-0000-0000-000000000001",
    version="https://example.org/api-1",
    specification="COMPLIANT if dwc:year is not empty",
)
def api_example(
    year: Annotated[str | None, ActedUpon("dwc:year")],
    country: Annotated[str | None, Consulted("dwc:country")] = None,
    authority: Annotated[str | None, Parameter("bdqval:sourceAuthority")] = "default",
) -> DQResponse[ComplianceValue]:
    return DQResponse(
        ResultState.RUN_HAS_RESULT,
        ComplianceValue.NOT_COMPLIANT if is_empty(year) else ComplianceValue.COMPLIANT,
        f"{country}|{authority}",
    )


@validation(
    label="VALIDATION_API_FAILS",
    guid="aaaa1111-0000-0000-0000-000000000002",
    version="https://example.org/api-2",
    specification="always fails",
)
def api_fails(year: Annotated[str | None, ActedUpon("dwc:year")]) -> DQResponse[ComplianceValue]:
    raise RuntimeError("boom")


@validation(
    label="VALIDATION_API_STUB",
    guid="aaaa1111-0000-0000-0000-000000000003",
    version="https://example.org/api-3",
    specification="not implemented",
)
def api_stub(year: Annotated[str | None, ActedUpon("dwc:year")]) -> DQResponse[ComplianceValue]:
    raise NotImplementedError


@pytest.fixture
def registry():
    return Registry([api_example, api_fails, api_stub])


def test_lookup_by_label_guid_and_version(registry):
    function = registry["VALIDATION_API_EXAMPLE"]
    assert registry.find("aaaa1111-0000-0000-0000-000000000001") is function
    assert registry.find("urn:uuid:aaaa1111-0000-0000-0000-000000000001") is function
    assert registry.find("https://example.org/api-1") is function
    assert registry.find("nope") is None
    with pytest.raises(KeyError):
        registry.lookup("nope")


def test_info_lists_declared_terms_and_defaults(registry):
    info = registry.info("https://example.org/api-1")
    assert (info.kind, info.label, info.resource_type) == (
        "Validation",
        "VALIDATION_API_EXAMPLE",
        "SingleRecord",
    )
    assert info.terms("ActedUpon") == ("dwc:year",)
    assert info.terms("Consulted") == ("dwc:country",)
    assert info.terms("Parameter") == ("bdqval:sourceAuthority",)
    by_term = {a.term: a for a in info.arguments}
    assert by_term["dwc:year"].required and not by_term["dwc:country"].required
    assert by_term["bdqval:sourceAuthority"].default == "default"
    assert info.specification.startswith("COMPLIANT")


def test_run_test_binds_only_declared_terms_and_leaves_input_unchanged(registry):
    record = {"dwc:year": " ", "dwc:country": "AU", "dwc:eventDate": "ignored"}
    before = dict(record)
    response = registry.run_test("VALIDATION_API_EXAMPLE", record, {"bdqval:sourceAuthority": "X"})
    assert response.result is ComplianceValue.NOT_COMPLIANT  # the Test evaluates Empty itself
    assert response.comment == "AU|X"
    assert record == before
    default = registry.run_test(
        "VALIDATION_API_EXAMPLE", {"dwc:year": "2020"}, {"bdqval:sourceAuthority": " "}
    )
    assert default.result is ComplianceValue.COMPLIANT and default.comment == "None|default"


def test_run_test_rejects_caller_errors(registry):
    with pytest.raises(KeyError):
        registry.run_test("NOPE", {})
    with pytest.raises(ValueError, match="no parameter"):
        registry.run_test("VALIDATION_API_EXAMPLE", {}, {"bdqval:bogus": "x"})
    with pytest.raises(ValueError, match="is a parameter"):
        registry.run_test("VALIDATION_API_EXAMPLE", {"bdqval:sourceAuthority": "X"})


def test_unexpected_exception_becomes_a_diagnostic_response(registry, caplog):
    with caplog.at_level(logging.ERROR, logger="bdq_qc.ffdq.registry"):
        response = registry.run_test("VALIDATION_API_FAILS", {"dwc:year": "2020"})
    assert response.status is ResultState.INTERNAL_PREREQUISITES_NOT_MET
    assert response.result is None
    assert response.comment.startswith(DEFECT_COMMENT) and "boom" in response.comment
    assert "VALIDATION_API_FAILS" in caplog.text
    with pytest.raises(TypeError):  # a wrong call is still the caller's error
        registry["VALIDATION_API_FAILS"](1, 2, 3)


def test_unimplemented_stub_is_not_converted(registry):
    with pytest.raises(NotImplementedError):
        registry.run_test("VALIDATION_API_STUB", {})


def test_registration_rejects_duplicate_version():
    @validation(
        label="VALIDATION_OTHER_V", guid="g", version="https://example.org/api-1", specification="s"
    )
    def other(year: Annotated[str | None, ActedUpon("dwc:year")]):
        return DQResponse(ResultState.RUN_HAS_RESULT, ComplianceValue.COMPLIANT)

    with pytest.raises(ValueError, match="Duplicate BDQ version"):
        Registry([api_example, other])


def test_unimplemented_lists_the_standards_tests(registry):
    tests = standard_tests()
    assert len(tests) == 254
    assert sum(t.resource_type == "SingleRecord" for t in tests) == 110
    assert len({t.label for t in tests}) == len({t.guid for t in tests}) == 254
    assert len(Registry().unimplemented()) == 254
    assert len(registry.unimplemented()) == 254  # the example Tests are not in the standard


def test_packaged_inventory_matches_the_manifest():
    import csv

    with MANIFEST.open(newline="", encoding="utf-8") as handle:
        manifest = [(r["label"], r["guid"], r["version_iri"]) for r in csv.DictReader(handle)]
    assert sorted(manifest) == sorted((t.label, t.guid, t.version) for t in standard_tests())


# --- runner: selection, output, summaries, NUL-safe reading ---------------------------------


def _csv(path, rows):
    header = "Label,dwc:year,Response.status,Response.result\r\n"
    path.write_text(header + "".join(r + "\r\n" for r in rows), encoding="utf-8")
    return str(path)


def test_cli_labels_output_and_summaries(tmp_path, registry, capsys):
    one = _csv(
        tmp_path / "one.csv",
        [
            "VALIDATION_API_EXAMPLE,2020,RUN_HAS_RESULT,COMPLIANT",
            "VALIDATION_API_EXAMPLE,,RUN_HAS_RESULT,COMPLIANT",
            "VALIDATION_API_FAILS,2020,RUN_HAS_RESULT,COMPLIANT",
        ],
    )
    two = _csv(tmp_path / "two.csv", ["VALIDATION_API_EXAMPLE,x,RUN_HAS_RESULT,COMPLIANT"])
    out, summary = tmp_path / "out.jsonl", tmp_path / "summary.json"
    code = run_main(
        [one, two, "-l", "VALIDATION_API_EXAMPLE", "-o", str(out), "--summary", str(summary)],
        registry=registry,
    )
    assert code == 1
    results = [json.loads(line) for line in out.read_text(encoding="utf-8").splitlines()]
    assert [r["outcome"] for r in results] == ["pass", "fail", "pass"]
    data = json.loads(summary.read_text(encoding="utf-8"))
    assert data["total"] == {"pass": 2, "fail": 1}
    assert data["files"][one] == {"pass": 1, "fail": 1}
    assert data["labels"] == {"VALIDATION_API_EXAMPLE": {"pass": 2, "fail": 1}}
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "2 pass" in captured.err and f"{one}: 1 fail, 1 pass" in captured.err


def test_cli_reports_defects_with_stable_codes(tmp_path, registry, capsys):
    path = _csv(tmp_path / "d.csv", ["VALIDATION_API_FAILS,2020,RUN_HAS_RESULT,COMPLIANT"])
    run_main([path], registry=registry)
    record = json.loads(capsys.readouterr().out)
    assert (record["outcome"], record["code"]) == ("error", "defect")


def test_cli_rejects_unknown_label_and_no_matching_rows(tmp_path, registry, capsys):
    path = _csv(tmp_path / "d.csv", ["VALIDATION_API_EXAMPLE,2020,RUN_HAS_RESULT,COMPLIANT"])
    assert run_main([path, "-l", "NOT_A_TEST"], registry=registry) == 2
    assert "unknown Test label" in capsys.readouterr().err
    assert run_main([path, "-l", "VALIDATION_YEAR_NOTEMPTY"], registry=registry) == 2
    assert "no rows" in capsys.readouterr().err


def test_reader_preserves_nul_bytes_on_every_python(tmp_path):
    path = tmp_path / "nul.csv"
    path.write_bytes(b'Label,dwc:year\r\nA,"x\x00y"\r\nB,\x00\r\n')
    assert list(read_rows(path)) == [
        {"Label": "A", "dwc:year": "x\x00y"},
        {"Label": "B", "dwc:year": "\x00"},
    ]


def test_reader_rejects_reserved_character_and_missing_columns(tmp_path):
    path = tmp_path / "bad.csv"
    path.write_text("Label,dwc:year\r\nA,\ue000\r\n", encoding="utf-8")
    with pytest.raises(ValueError, match="U\\+E000"):
        list(read_rows(path))
    with pytest.raises(ValueError, match="lacks"):
        list(read_rows(path, ("Response.status",)))


def test_cli_runs_the_real_conformance_files(tmp_path, capsys):
    main_file = (
        Path(__file__).resolve().parents[2]
        / "bdq/tg2/_review/docs/guide/implementers/TG2_test_validation_data.csv"
    )
    if not main_file.exists():
        pytest.skip("tdwg/bdq checkout not available")
    summary = tmp_path / "s.json"
    code = run_main(
        [str(main_file), str(DATA / "nonprinting_extract.csv"), "--summary", str(summary)],
        registry=Registry(),
    )
    capsys.readouterr()
    assert code == 1
    assert json.loads(summary.read_text(encoding="utf-8"))["total"] == {"unsupported": 1350}
