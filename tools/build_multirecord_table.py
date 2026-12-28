"""Generate the registration table of the 144 mechanical MultiRecord Measures.

Reads the pinned ``bdqtest.ttl`` through the same code ``bdq-generate`` uses
and writes ``src/bdq_qc/data/multirecord_measures.csv``: for each Measure its
GUID and version IRI, the recognized rule, the Test whose Responses it
aggregates (GUID, label, kind) and the typed signature. A Measure whose
Specification matches no recognized rule is an error, so a baseline change
that adds a different kind of Measure cannot pass unnoticed.

Usage:
    python tools/build_multirecord_table.py --bdq ../bdq [--check]
"""

import argparse
import csv
import io
import re
import sys
from pathlib import Path

from rdflib import Graph

from bdq_qc.generator import read_tests

ROOT = Path(__file__).resolve().parent.parent
OUTPUT = ROOT / "src" / "bdq_qc" / "data" / "multirecord_measures.csv"
COLUMNS = [
    "label",
    "guid",
    "version_iri",
    "specification",
    "rule",
    "aggregated_guid",
    "aggregated_label",
    "aggregated_kind",
    "return_type",
]
TEST = r"([A-Z]+_[A-Z0-9_]+)"
COMPLIANT = r"Response\.result=COMPLIANT"
INTERNAL = r"Response\.status=INTERNAL_PREREQUISITES_NOT_MET"
RULES = (
    (
        "count_compliant",
        rf"Count the number of {TEST} in the MultiRecord that have {COMPLIANT}\.",
    ),
    (
        "complete_if_all_compliant",
        rf"COMPLETE if every {TEST} in the MultiRecord has {COMPLIANT}; otherwise NOT_COMPLETE\.",
    ),
    (
        "complete_if_all_compliant_or_internal_prerequisites_not_met",
        rf"COMPLETE if every {TEST} in the MultiRecord has {COMPLIANT} or {INTERNAL}[,;] "
        r"otherwise NOT_COMPLETE\.",
    ),
)


def recognize(specification: str) -> tuple[str, str] | None:
    """Return (rule identifier, name of the aggregated Test), or None."""
    for rule, pattern in RULES:
        match = re.fullmatch(pattern, specification)
        if match:
            return rule, match.group(1)
    return None


def build(bdq: Path) -> list[dict[str, str]]:
    graph = Graph()
    graph.parse(str(bdq / "tg2" / "_review" / "dist" / "bdqtest.ttl"))
    everything = read_tests(graph, None)
    by_guid = {t["guid"]: t for t in everything}
    rows = []
    for test in read_tests(graph, "MultiRecord"):
        inputs = [a for a in test["arguments"] if a["aggregates"]]
        if test["kind"] != "measure" or len(inputs) != 1 or len(test["arguments"]) != 1:
            raise ValueError(f"{test['label']}: not a one-input MultiRecord Measure")
        source = by_guid[inputs[0]["aggregates"]]
        found = recognize(test["specification"])
        if found is None:
            raise ValueError(f"{test['label']}: no recognized rule: {test['specification']!r}")
        rule, named = found
        if named != source["label"]:
            raise ValueError(f"{test['label']}: specification names {named}, RDF {source['label']}")
        rows.append(
            {
                "label": test["label"],
                "guid": test["guid"],
                "version_iri": test["version"],
                "specification": test["specification"],
                "rule": rule,
                "aggregated_guid": source["guid"],
                "aggregated_label": source["label"],
                "aggregated_kind": source["kind"],
                "return_type": test["returns"].removeprefix("DQResponse[").removesuffix("]"),
            }
        )
    return sorted(rows, key=lambda row: row["label"])


def render(rows: list[dict[str, str]]) -> str:
    out = io.StringIO(newline="")
    writer = csv.DictWriter(out, COLUMNS, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return out.getvalue()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bdq", type=Path, required=True, help="tdwg/bdq checkout")
    parser.add_argument("--check", action="store_true", help="report a difference, do not write")
    args = parser.parse_args(argv)
    text = render(build(args.bdq))
    if args.check:
        current = OUTPUT.read_text(encoding="utf-8") if OUTPUT.exists() else ""
        if current != text:
            print(f"{OUTPUT} is out of date", file=sys.stderr)
            return 1
        return 0
    OUTPUT.write_text(text, encoding="utf-8", newline="")
    print(f"wrote {OUTPUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
