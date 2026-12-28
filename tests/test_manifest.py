"""The coverage manifest agrees with the plan and with itself (plan Step 0)."""

import csv
import importlib.util
import re
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MANIFEST = ROOT / "tests" / "manifests" / "test_coverage.csv"
PLAN = ROOT / "IMPLEMENTATION_PLAN.md"

DOMAIN_COUNTS = {"TIME": 23, "NAME": 22, "SPACE": 34, "OTHER": 31}
LISTING = re.compile(
    r"^\*\*Tests? \((\d+)(?:; (\d+) \+ (\d+) (?:non-printing )?rows)?"
    r"(?:; cumulative (\d+) Tests?(?:, (\d+) \+ (\d+) rows)?)?"
)


def load_manifest() -> list[dict[str, str]]:
    with MANIFEST.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def test_inventory_totals() -> None:
    rows = load_manifest()
    assert len(rows) == 254
    assert len({r["label"] for r in rows}) == 254
    assert len({r["guid"] for r in rows}) == 254
    assert Counter(r["resource_type"] for r in rows) == {
        "SingleRecord": 110,
        "MultiRecord": 144,
    }
    assert sum(int(r["rows_main"]) for r in rows) == 1151
    assert sum(int(r["rows_nonprinting"]) for r in rows) == 199
    assert Counter(r["type"] for r in rows if r["resource_type"] == "SingleRecord") == {
        "Validation": 72,
        "Amendment": 29,
        "Issue": 4,
        "Measure": 5,
    }


def test_every_test_has_one_domain_and_step() -> None:
    rows = load_manifest()
    assert all(r["domain"] and r["plan_step"] for r in rows)
    singles = Counter(r["domain"] for r in rows if r["resource_type"] == "SingleRecord")
    assert singles == DOMAIN_COUNTS


def test_multirecord_measures_have_one_upstream_test() -> None:
    rows = load_manifest()
    by_guid = {r["guid"]: r for r in rows}
    for row in rows:
        if row["resource_type"] != "MultiRecord":
            assert not row["upstream_guid"]
            continue
        upstream = by_guid[row["upstream_guid"]]
        assert upstream["resource_type"] == "SingleRecord"
        assert upstream["label"] == row["upstream_label"]
        assert row["plan_step"] == "18"
    assert len({r["upstream_guid"] for r in rows if r["upstream_guid"]}) <= 110


def test_plan_step_tables_match_the_manifest() -> None:
    rows = load_manifest()
    totals: dict[str, list[int]] = defaultdict(lambda: [0, 0, 0])
    for row in rows:
        entry = totals[row["plan_step"]]
        entry[0] += 1
        entry[1] += int(row["rows_main"])
        entry[2] += int(row["rows_nonprinting"])

    step = None
    cumulative = [0, 0, 0]
    seen = []
    for line in PLAN.read_text(encoding="utf-8").splitlines():
        heading = re.match(r"### Step (\w+) —", line)
        if heading:
            step = heading.group(1)
        match = LISTING.match(line)
        if not (match and step) or step not in totals:
            continue
        seen.append(step)
        tests, main, nonprinting, cum_tests, cum_main, cum_np = match.groups()
        assert totals[step][0] == int(tests), step
        if main is not None:
            assert totals[step][1:] == [int(main), int(nonprinting)], step
        cumulative = [a + b for a, b in zip(cumulative, totals[step], strict=True)]
        if step != "18":
            assert cumulative[0] == int(cum_tests), step
            if cum_main is not None:
                assert cumulative[1:] == [int(cum_main), int(cum_np)], step
    assert seen[-1] == "18"
    assert set(seen) == set(totals)


def test_manifest_is_current_with_the_plan() -> None:
    spec = importlib.util.spec_from_file_location(
        "build_manifests", ROOT / "tools" / "build_manifests.py"
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assignments = module.plan_assignments(PLAN)
    manifest = {r["label"]: (r["plan_step"], r["domain"]) for r in load_manifest()}
    for label, assigned in assignments.items():
        assert manifest[label] == assigned, label


def _load_tool(name: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / "tools" / f"{name}.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _read(name: str) -> list[dict[str, str]]:
    with (ROOT / "tests" / "manifests" / name).open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def test_java_baseline_accounts_for_every_row_and_failure() -> None:
    results = _read("java_baseline_results.csv")
    ledger = _read("discrepancy_ledger.csv")
    assert Counter(r["file"] for r in results) == {
        "TG2_test_validation_data.csv": 1151,
        "TG2_test_validation_data_nonprintingchars.csv": 199,
    }
    failures = {(r["file"], r["dataID"]) for r in results if r["outcome"] == "fail"}
    java_ledger = [r for r in ledger if r["java_outcome"] == "fail"]
    assert failures == {(r["file"], r["dataID"]) for r in java_ledger}
    assert all(r["cause"] and r["decision"] for r in ledger)


def test_java_case_manifest_has_the_expected_shape() -> None:
    rows = _read("java_case_manifest.csv")
    assert {r["library"] for r in rows} == {
        "event_date_qc",
        "sci_name_qc",
        "geo_ref_qc",
        "rec_occur_qc",
    }
    assert all(int(r["assertions"]) >= 0 for r in rows)
    known = {r["label"] for r in load_manifest()}
    for row in rows:
        for label in (row["direct_labels"] + ";" + row["traced_labels"]).split(";"):
            # Java also implements Tests that are not in the current standard
            assert not label or label in known or label.startswith("unlisted:")


def test_compare_runs_reports_disagreements_and_honours_the_ledger() -> None:
    tool = _load_tool("java_results")
    java = [
        {"file": "f.csv", "dataID": "1", "label": "A", "outcome": "pass"},
        {"file": "f.csv", "dataID": "2", "label": "A", "outcome": "fail"},
        {"file": "f.csv", "dataID": "3", "label": "A", "outcome": "pass"},
    ]
    python = [
        {"dataID": "1", "outcome": "pass"},
        {"dataID": "2", "outcome": "fail"},
        {"dataID": "3", "outcome": "fail"},
    ]
    problems = tool.compare(java, python, "f.csv", {("f.csv", "2")})
    assert problems == ["dataID 3 A: java pass, python fail"]


def test_java_output_parser_reads_pass_and_fail_lines() -> None:
    tool = _load_tool("java_results")
    path = ROOT / "tests" / "data" / "java_output_sample.txt"
    rows = tool.parse_java_output(path, "f.csv")
    assert [(r["dataID"], r["outcome"], r["label"], r["line"]) for r in rows] == [
        ("1", "pass", "VALIDATION_COUNTRYCODE_STANDARD", "2"),
        ("75", "fail", "ISSUE_ANNOTATION_NOTEMPTY", "76"),
    ]
    assert "\\x0e\\x0f" in rows[1]["detail"]


def test_nonprinting_rows_agree_with_the_closed_definition_of_empty() -> None:
    """Control characters only ever appear in values made of U+0000-U+0020."""
    path = ROOT / "tests" / "data" / "nonprinting_extract.csv"
    text = path.read_text(encoding="utf-8").replace("\x00", "\ue000")
    rows = list(csv.DictReader(text.splitlines(keepends=True)))
    assert rows
    for row in rows:
        for column, value in row.items():
            if column.startswith(("dwc:", "dc:", "dcterms:", "oa:")) and value:
                value = value.replace("\ue000", "\x00")
                if any(ord(c) < 0x20 for c in value):
                    assert all(ord(c) <= 0x20 for c in value), (column, value)
