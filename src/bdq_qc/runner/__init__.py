"""Run installed implementations against TDWG validation-data rows."""

import argparse
import csv
import json
from enum import Enum

from bdq_qc.ffdq import discover
from bdq_qc.ffdq.registry import arguments


def run_row(row, registry):
    label = row["Label"]
    if "Response.status" not in row or "Response.result" not in row:
        raise ValueError("Validation rows require Response.status and Response.result")
    try:
        function = registry[label]
    except KeyError:
        return {"Label": label, "outcome": "unsupported"}
    kwargs = {name: row[annotation.term] or None
              for name, annotation in arguments(function) if annotation.term in row}
    try:
        response = function(**kwargs)
    except NotImplementedError:
        return {"Label": label, "outcome": "unimplemented"}
    status = response.status.value if isinstance(response.status, Enum) else response.status
    result = response.result.value if isinstance(response.result, Enum) else response.result
    actual = {"Response.status": status, "Response.result": "" if result is None else str(result)}
    expected = {key: row[key] for key in actual}
    return {"Label": label, **actual,
            "outcome": "pass" if all(actual[k] == v for k, v in expected.items()) else "fail"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", help="TDWG validation-data CSV")
    args = parser.parse_args()
    registry = discover()
    failed = False
    with open(args.csv, newline="", encoding="utf-8-sig") as file:
        for row in csv.DictReader(file):
            result = run_row(row, registry)
            print(json.dumps(result))
            failed |= result["outcome"] != "pass"
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
