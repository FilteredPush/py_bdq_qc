"""Generate tests/manifests/test_coverage.csv from the pinned BDQ sources.

The manifest has one row per BDQ Test. It joins the bdqtest term-list exports,
both conformance-data CSVs, and the Test-to-step assignment written in
IMPLEMENTATION_PLAN.md (Section 6). Run it again after any baseline or plan
change; ``--check`` reports a difference instead of writing.

Usage:
    python tools/build_manifests.py --bdq ../bdq [--check]
"""

import argparse
import csv
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PLAN = ROOT / "IMPLEMENTATION_PLAN.md"
OUTPUT = ROOT / "tests" / "manifests" / "test_coverage.csv"
INVENTORY = ROOT / "src" / "bdq_qc" / "data" / "standard_tests.csv"
INVENTORY_COLUMNS = ["label", "guid", "version_iri", "type", "resource_type", "domain"]

DIST = "tg2/_review/dist"
GUIDE = "tg2/_review/docs/guide/implementers"
SINGLE = f"{DIST}/bdqtest_singlerecord_tests_current.csv"
MULTI = f"{DIST}/bdqtest_multirecord_tests_current.csv"
MAIN_DATA = f"{GUIDE}/TG2_test_validation_data.csv"
NONPRINTING_DATA = f"{GUIDE}/TG2_test_validation_data_nonprintingchars.csv"

COLUMNS = [
    "label",
    "issue",
    "guid",
    "version_iri",
    "resource_type",
    "type",
    "upstream_guid",
    "upstream_label",
    "domain",
    "plan_step",
    "rows_main",
    "rows_nonprinting",
    "python_module",
    "java_reference",
    "status",
]

STEP_HEADING = re.compile(r"^### Step (\w+) — (OTHER|TIME|NAME|SPACE|MultiRecord)\b")
TEST_LIST_HEADING = re.compile(r"^\*\*Tests? \((\d+|\d+); ")
LABEL_TOKEN = re.compile(
    r"`((?:VALIDATION|AMENDMENT|ISSUE|MEASURE|MULTIRECORD_MEASURE)_[A-Z0-9_]+)`"
)


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def plan_assignments(plan: Path = PLAN) -> dict[str, tuple[str, str]]:
    """Map each label listed in a step's Test list to (plan step, domain)."""
    assignments: dict[str, tuple[str, str]] = {}
    step = domain = None
    listing = False
    for line in plan.read_text(encoding="utf-8").splitlines():
        heading = STEP_HEADING.match(line)
        if heading:
            step, domain = heading.group(1), heading.group(2)
            listing = False
        elif line.startswith("#"):
            step = domain = None
            listing = False
        elif TEST_LIST_HEADING.match(line):
            listing = True
        elif listing and line.startswith("**"):
            listing = False
        elif listing and step:
            for label in LABEL_TOKEN.findall(line):
                if label in assignments:
                    raise SystemExit(f"{label} is assigned to more than one step")
                assignments[label] = (step, domain)
    return assignments


def counts_by_label(path: Path) -> Counter[str]:
    return Counter(row["Label"] for row in read_csv(path))


JAVA_CASES = ROOT / "tests" / "manifests" / "java_case_manifest.csv"


def implementations() -> dict[str, str]:
    """Label -> Python module for every Test the installed registries implement."""
    from bdq_qc.ffdq import discover

    registry = discover()
    return {label: registry.lookup(label).__module__ for label in registry.labels()}


def java_references() -> dict[str, list[str]]:
    """Label -> Java unit tests that call the Test directly (java_case_manifest)."""
    references: dict[str, list[str]] = {}
    for case in read_csv(JAVA_CASES):
        for label in filter(None, case["direct_labels"].split(";")):
            references.setdefault(label, []).append(f"{case['test_class']}#{case['test_method']}")
    return references


def build(bdq: Path) -> list[dict[str, str]]:
    single = read_csv(bdq / SINGLE)
    multi = read_csv(bdq / MULTI)
    main = counts_by_label(bdq / MAIN_DATA)
    nonprinting = counts_by_label(bdq / NONPRINTING_DATA)
    assignments = plan_assignments()
    by_iri = {row["term_iri"]: row for row in single + multi}
    modules = implementations()
    java = java_references()

    rows = []
    for source in single + multi:
        label = source["Label"]
        upstream = by_iri.get(source["aggregatesResponsesFrom"])
        if label in assignments:
            step, domain = assignments[label]
        elif source["Resource Type"] == "MultiRecord":
            step, domain = "18", "MultiRecord"
        else:
            step, domain = "", ""
        rows.append(
            {
                "label": label,
                "issue": source["issueNumber"],
                "guid": source["term_localName"],
                "version_iri": source["iri"],
                "resource_type": source["Resource Type"],
                "type": source["Type"],
                "upstream_guid": upstream["term_localName"] if upstream else "",
                "upstream_label": upstream["Label"] if upstream else "",
                "domain": domain,
                "plan_step": step,
                "rows_main": str(main.get(label, 0)),
                "rows_nonprinting": str(nonprinting.get(label, 0)),
                "python_module": modules.get(label, ""),
                "java_reference": ";".join(sorted(set(java.get(label, [])))),
                "status": "implemented" if label in modules else "unimplemented",
            }
        )
    rows.sort(key=lambda r: (r["resource_type"] != "SingleRecord", r["label"]))
    return rows


def render(rows: list[dict[str, str]]) -> str:
    import io

    out = io.StringIO()
    writer = csv.DictWriter(out, COLUMNS, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return out.getvalue()


def render_inventory(rows: list[dict[str, str]]) -> str:
    """The packaged list of the standard's Tests (no rdflib needed to read it)."""
    import io

    out = io.StringIO()
    writer = csv.DictWriter(out, INVENTORY_COLUMNS, extrasaction="ignore", lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return out.getvalue()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--bdq", type=Path, required=True, help="tdwg/bdq checkout")
    parser.add_argument("--check", action="store_true", help="do not write")
    args = parser.parse_args(argv)

    rows = build(args.bdq)
    outputs = [(OUTPUT, render(rows)), (INVENTORY, render_inventory(rows))]
    status = 0
    for path, text in outputs:
        if args.check:
            current = path.read_text(encoding="utf-8") if path.exists() else ""
            if current != text:
                print(f"{path} is out of date", file=sys.stderr)
                status = 1
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="")
        print(f"wrote {path}")
    return status


if __name__ == "__main__":
    raise SystemExit(main())
