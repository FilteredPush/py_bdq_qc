"""Parse bdqtestrunner output and compare runs row by row (plan Step 0, Section 3.3).

``parse`` turns the Java runner's text output into tests/manifests rows
(``java_baseline_results.csv``) keyed by file and dataID. ``compare`` reads
that CSV and the JSON-lines output of ``bdq-run`` and lists every dataID where
the two disagree, minus the rows the discrepancy ledger accounts for. Only
outcomes are compared (the Java output records expected and actual values for
failures only), so a pass in one and a fail in the other is a disagreement;
two failures agree only when the ledger lists the row.

Usage:
    python tools/java_results.py parse JAVA_OUTPUT.txt DATA.csv --out java_baseline_results.csv
    python tools/java_results.py compare --java java_baseline_results.csv \
        --file TG2_test_validation_data.csv --python python_output.jsonl
"""

import argparse
import csv
import io
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MANIFESTS = ROOT / "tests" / "manifests"
RESULTS = MANIFESTS / "java_baseline_results.csv"
LEDGER = MANIFESTS / "discrepancy_ledger.csv"

COLUMNS = ["file", "dataID", "line", "issue", "label", "outcome", "detail"]
RESULT_LINE = re.compile(r"^(\d+) #(\d+) (Pass|Fail) (\w+) \(line (\d+)\)(?:: (.*))?$")


def escape(text: str) -> str:
    """Make control characters visible so CSV and diffs stay readable."""
    return "".join(
        char if char >= " " and char != "\x7f" else f"\\x{ord(char):02x}" for char in text
    )


def parse_java_output(path: Path, data_file: str) -> list[dict[str, str]]:
    rows = []
    # Control characters can appear in the detail text; keep every line intact.
    with path.open(encoding="utf-8", errors="replace", newline="") as handle:
        for line in handle.read().split("\n"):
            match = RESULT_LINE.match(line.rstrip("\r"))
            if not match:
                continue
            data_id, issue, outcome, label, line_number, detail = match.groups()
            rows.append(
                {
                    "file": data_file,
                    "dataID": data_id,
                    "line": line_number,
                    "issue": issue,
                    "label": label,
                    "outcome": outcome.lower(),
                    "detail": escape(detail or ""),
                }
            )
    return rows


def read_rows(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def load_ledger(path: Path = LEDGER) -> set[tuple[str, str]]:
    """(file, dataID) pairs the ledger accounts for as known discrepancies."""
    if not path.exists():
        return set()
    return {(row["file"], row["dataID"]) for row in read_rows(path)}


def compare(
    java: list[dict[str, str]],
    python: list[dict[str, str]],
    data_file: str,
    ledger: set[tuple[str, str]],
) -> list[str]:
    """Return one message per disagreement; an empty list means the runs agree."""
    java_by_id = {r["dataID"]: r for r in java if r["file"] == data_file}
    python_by_id = {str(r.get("dataID")): r for r in python}
    problems = []
    for data_id in sorted(set(java_by_id) | set(python_by_id), key=int):
        j, p = java_by_id.get(data_id), python_by_id.get(data_id)
        if j is None or p is None:
            problems.append(f"dataID {data_id}: present in only one run")
            continue
        java_outcome, python_outcome = j["outcome"], p["outcome"]
        if java_outcome == python_outcome == "pass":
            continue
        if (data_file, data_id) in ledger:
            continue
        problems.append(
            f"dataID {data_id} {j['label']}: java {java_outcome}, python {python_outcome}"
        )
    return problems


def render(rows: list[dict[str, str]]) -> str:
    out = io.StringIO()
    writer = csv.DictWriter(out, COLUMNS, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return out.getvalue()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)

    parse = sub.add_parser("parse", help="convert Java runner output to CSV")
    parse.add_argument("output", type=Path, nargs="+", help="NAME=FILE pairs, see below")
    parse.add_argument("--out", type=Path, default=RESULTS)

    comp = sub.add_parser("compare", help="compare Java results with bdq-run JSONL")
    comp.add_argument("--java", type=Path, default=RESULTS)
    comp.add_argument("--file", required=True, help="conformance file name")
    comp.add_argument("--python", type=Path, required=True)

    args = parser.parse_args(argv)
    if args.command == "parse":
        rows: list[dict[str, str]] = []
        for pair in map(str, args.output):
            name, _, path = pair.partition("=")
            if not path:
                parser.error("each output must be NAME=FILE, with NAME the data file name")
            rows += parse_java_output(Path(path), name)
        args.out.write_text(render(rows), encoding="utf-8", newline="")
        print(f"wrote {args.out} ({len(rows)} rows)")
        return 0

    python = [
        json.loads(line)
        for line in args.python.read_text(encoding="utf-8").splitlines()
        if line.startswith("{")
    ]
    problems = compare(read_rows(args.java), python, args.file, load_ledger())
    for problem in problems:
        print(problem)
    print(f"{len(problems)} disagreement(s)", file=sys.stderr)
    return int(bool(problems))


if __name__ == "__main__":
    raise SystemExit(main())
