"""Run installed implementations against TDWG validation-data rows."""

import argparse
import csv
import inspect
import json
import sys
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from enum import Enum
from typing import Any

from bdq_qc.ffdq import DQResponse, Parameter, Registry, ResultState, discover
from bdq_qc.ffdq.registry import arguments, metadata_of

SPECIAL_VALUES = {"[non-printing characters]": "\x01", "[null]": "\x00"}
STRUCTURED_STATUSES = {"AMENDED", "FILLED_IN"}
REQUIRED_COLUMNS = ("Label", "Response.status", "Response.result")
IDENTIFYING_COLUMNS = ("LineNumber", "dataID")


def _column(row: Mapping[str, str], term: str) -> str | None:
    """Find the column for a term; bdq: and bdqval: prefixes are equivalent."""
    candidates = [term]
    if term.startswith("bdqval:"):
        candidates.append("bdq:" + term[len("bdqval:") :])
    elif term.startswith("bdq:"):
        candidates.append("bdqval:" + term[len("bdq:") :])
    return next((name for name in candidates if name in row), None)


def bind(
    function: Callable[..., Any], row: Mapping[str, str]
) -> tuple[dict[str, str | None], list[str]]:
    """Bind validation-data columns to the arguments of a test.

    All values are strings, as in the data; they are not typed. An empty
    cell is None for ActedUpon and Consulted terms, and leaves a Parameter
    at its default. Returns the keyword arguments and the names of required
    arguments that have no column.
    """
    kwargs: dict[str, str | None] = {}
    missing: list[str] = []
    parameters = inspect.signature(function).parameters
    for name, annotation in arguments(function):
        column = _column(row, annotation.term)
        if column is None:
            if (
                not isinstance(annotation, Parameter)
                and parameters[name].default is inspect.Parameter.empty
            ):
                missing.append(annotation.term)
            continue
        value = row[column]
        if isinstance(annotation, Parameter):
            if value.strip():
                kwargs[name] = value
        else:
            kwargs[name] = SPECIAL_VALUES.get(value, value) or None
    return kwargs, missing


def _text(value: Any) -> Any:
    if isinstance(value, Enum):
        value = value.value
    return "" if value is None else value


def _same_result(status: str, actual: Any, expected: str) -> bool:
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
        return bool(expected_value == actual_value)
    actual = str(_text(actual))
    if actual == expected:
        return True
    try:
        return float(actual) == float(expected)
    except ValueError:
        return False


def _malformed(kind: str, response: Any) -> str | None:
    """Describe what is wrong with a returned response, or None if it is usable."""
    if not isinstance(response, DQResponse):
        return f"returned {type(response).__name__}, not a DQResponse"
    if not isinstance(response.status, ResultState):
        return f"status {response.status!r} is not a ResultState"
    result = response.result
    if result is None:
        return None
    if kind == "Amendment":
        if not (
            isinstance(result, dict)
            and all(isinstance(k, str) and isinstance(v, str) for k, v in result.items())
        ):
            return "an Amendment result must be a dict of term to string value"
    elif kind in ("Validation", "Issue"):
        if not isinstance(result, (Enum, str)):
            return f"a {kind} result must be an enum value, not {type(result).__name__}"
    elif isinstance(result, bool) or not isinstance(result, (int, float, str)):
        return f"a Measure result must be a number or string, not {type(result).__name__}"
    return None


def _identity(row: Mapping[str, str]) -> dict[str, str]:
    return {
        "Label": row["Label"],
        **{column: row[column] for column in IDENTIFYING_COLUMNS if row.get(column)},
    }


def run_row(row: Mapping[str, str], registry: Registry) -> dict[str, Any]:
    """Run one validation-data row; failures of the implementation are reported, not raised."""
    for column in ("Response.status", "Response.result"):
        if column not in row:
            raise ValueError("Validation rows require Response.status and Response.result")
    record = _identity(row)
    function = registry.get(row["Label"])
    if function is None:
        return {**record, "outcome": "unsupported"}
    kwargs, missing = bind(function, row)
    if missing:
        return {**record, "outcome": "error", "message": "no column for " + ", ".join(missing)}
    try:
        response = function(**kwargs)
    except NotImplementedError:
        return {**record, "outcome": "unimplemented"}
    except Exception as error:
        return {**record, "outcome": "error", "message": f"{type(error).__name__}: {error}"}
    problem = _malformed(metadata_of(function).kind, response)
    if problem:
        return {**record, "outcome": "error", "message": problem}
    status = _text(response.status)
    result = response.result
    shown = json.dumps(result) if isinstance(result, dict) else str(_text(result))
    passed = status == row["Response.status"] and _same_result(
        status, result, row["Response.result"]
    )
    return {
        **record,
        "Response.status": status,
        "Response.result": shown,
        "outcome": "pass" if passed else "fail",
    }


def main(argv: Sequence[str] | None = None, registry: Registry | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", help="TDWG validation-data CSV")
    args = parser.parse_args(argv)
    try:
        registry = registry if registry is not None else discover()
        with open(args.csv, newline="", encoding="utf-8-sig") as file:
            reader = csv.DictReader(file)
            missing = [name for name in REQUIRED_COLUMNS if name not in (reader.fieldnames or ())]
            if missing:
                raise ValueError(f"{args.csv} lacks the column(s) {', '.join(missing)}")
            outcomes: Counter[str] = Counter()
            for row in reader:
                result = run_row(row, registry)
                outcomes[result["outcome"]] += 1
                print(json.dumps(result))
    except (OSError, ValueError, RuntimeError, TypeError) as error:
        print(f"bdq-run: {error}", file=sys.stderr)
        return 2
    print(
        "bdq-run: " + ", ".join(f"{count} {name}" for name, count in sorted(outcomes.items())),
        file=sys.stderr,
    )
    return int(set(outcomes) != {"pass"})


if __name__ == "__main__":
    raise SystemExit(main())
