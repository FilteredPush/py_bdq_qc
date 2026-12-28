"""Run installed implementations against TDWG validation-data rows."""

import argparse
import csv
import inspect
import json
from enum import Enum

from bdq_qc.ffdq import Parameter, discover
from bdq_qc.ffdq.registry import arguments


SPECIAL_VALUES = {"[non-printing characters]": "\x01", "[null]": "\x00"}
STRUCTURED_STATUSES = {"AMENDED", "FILLED_IN"}


def _column(row, term):
    """Find the column for a term; bdq: and bdqval: prefixes are equivalent."""
    candidates = [term]
    if term.startswith("bdqval:"):
        candidates.append("bdq:" + term[len("bdqval:"):])
    elif term.startswith("bdq:"):
        candidates.append("bdqval:" + term[len("bdq:"):])
    return next((name for name in candidates if name in row), None)


def bind(function, row):
    """Bind validation-data columns to the arguments of a test.

    All values are strings, as in the data; they are not typed. An empty
    cell is None for ActedUpon and Consulted terms, and leaves a Parameter
    at its default. Returns the keyword arguments and the names of required
    arguments that have no column.
    """
    kwargs, missing = {}, []
    for name, annotation in arguments(function):
        column = _column(row, annotation.term)
        if column is None:
            if isinstance(annotation, Parameter):
                continue
            if inspect.signature(function).parameters[name].default is inspect.Parameter.empty:
                missing.append(annotation.term)
            continue
        value = row[column]
        if isinstance(annotation, Parameter):
            if value.strip():
                kwargs[name] = value
        else:
            kwargs[name] = SPECIAL_VALUES.get(value, value) or None
    return kwargs, missing


def _text(value):
    if isinstance(value, Enum):
        value = value.value
    return "" if value is None else value


def _same_result(status, actual, expected):
    """Compare results as the TDWG validation data defines them.

    Amendment results are JSON objects and compare independent of key
    order; other results compare as strings, numbers by value.
    """
    if status in STRUCTURED_STATUSES:
        try:
            expected_value = json.loads(expected)
            actual_value = actual if isinstance(actual, dict) else json.loads(actual)
        except (TypeError, ValueError):
            return False
        return expected_value == actual_value
    actual = str(_text(actual))
    if actual == expected:
        return True
    try:
        return float(actual) == float(expected)
    except ValueError:
        return False


def run_row(row, registry):
    label = row["Label"]
    if "Response.status" not in row or "Response.result" not in row:
        raise ValueError("Validation rows require Response.status and Response.result")
    try:
        function = registry[label]
    except KeyError:
        return {"Label": label, "outcome": "unsupported"}
    kwargs, missing = bind(function, row)
    if missing:
        return {"Label": label, "outcome": "error",
                "message": "no column for " + ", ".join(missing)}
    try:
        response = function(**kwargs)
    except NotImplementedError:
        return {"Label": label, "outcome": "unimplemented"}
    status = _text(response.status)
    result = response.result
    shown = json.dumps(result) if isinstance(result, dict) else str(_text(result))
    passed = (status == row["Response.status"]
              and _same_result(status, result, row["Response.result"]))
    return {"Label": label, "Response.status": status, "Response.result": shown,
            "outcome": "pass" if passed else "fail"}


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
