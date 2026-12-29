"""Run installed implementations against TDWG validation-data rows."""

import argparse
import contextlib
import inspect
import json
import sys
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from enum import Enum
from pathlib import Path
from typing import Annotated, Any, get_args, get_origin, get_type_hints

from bdq_qc.ffdq import (
    DEFECT_COMMENT,
    Context,
    DQResponse,
    Parameter,
    Provider,
    Registry,
    ResultState,
    SourcedResponse,
    discover,
    parse_response_list,
    same_result,
    standard_tests,
)
from bdq_qc.ffdq.compare import text_of
from bdq_qc.ffdq.registry import arguments, metadata_of
from bdq_qc.providers import (
    HttpProvider,
    ReplayProvider,
    standard_context,
    standard_provider_names,
)

from .data import read_rows

REQUIRED_COLUMNS = ("Label", "Response.status", "Response.result")
IDENTIFYING_COLUMNS = ("LineNumber", "dataID")
REPLAY_FIXTURES = {
    "gbif_vocabularies.json": "gbif-vocabularies",
    "gbif_rank_vocabulary.json": "gbif-rank-vocabulary",
    "name_catalogue_of_life.json": "catalogue-of-life",
    "name_worms.json": "worms",
    "name_irmng.json": "irmng",
    "getty_tgn.json": "getty-tgn",
    "annosys.json": "annosys",
    "gbif_occurrences.json": "gbif-occurrences",
    "web_annotation.json": "web-annotation",
}


def _column(row: Mapping[str, str], term: str) -> str | None:
    """Find the column for a term; bdq: and bdqval: prefixes are equivalent."""
    candidates = [term]
    if term.startswith("bdqval:"):
        candidates.append("bdq:" + term[len("bdqval:") :])
    elif term.startswith("bdq:"):
        candidates.append("bdqval:" + term[len("bdq:") :])
    return next((name for name in candidates if name in row), None)


def _takes_responses(hint: Any) -> bool:
    """Does the type hint of an argument involve SourcedResponse (a simulated Response list)?"""
    if hint is SourcedResponse:
        return True
    if get_origin(hint) is Annotated:
        hint = get_args(hint)[0]
    return any(_takes_responses(item) for item in get_args(hint)) or hint is SourcedResponse


def bind(function: Callable[..., Any], row: Mapping[str, str]) -> tuple[dict[str, Any], list[str]]:
    """Bind validation-data columns to the arguments of a test.

    All values are strings, as in the data; they are not typed. An empty
    cell is None for ActedUpon and Consulted terms, and leaves a Parameter
    at its default. Returns the keyword arguments and the names of required
    arguments that have no column. An argument that takes SourcedResponse
    objects (the counting Measures) is parsed from the data's simulated
    Response list; ``ValueError`` if that text is malformed.
    """
    kwargs: dict[str, Any] = {}
    missing: list[str] = []
    parameters = inspect.signature(function).parameters
    hints = get_type_hints(function, include_extras=True)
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
        elif _takes_responses(hints.get(name)):
            kwargs[name] = parse_response_list(value)
        else:
            kwargs[name] = value or None
    return kwargs, missing


def _malformed(kind: str, response: Any) -> str | None:
    """Describe what is wrong with a returned response, or None if it is usable."""
    if not isinstance(response, DQResponse):
        return f"returned {type(response).__name__}, not a DQResponse"
    if not isinstance(response.status, ResultState):
        return f"status {response.status!r} is not a ResultState"
    if not isinstance(response.comment, str) or not response.comment.strip():
        return "every response must carry a comment explaining it"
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


def _problem(record: dict[str, str], outcome: str, code: str, message: str = "") -> dict[str, Any]:
    """An outcome with a stable machine-readable ``code`` and a human-readable message."""
    result: dict[str, Any] = {**record, "outcome": outcome, "code": code}
    if message:
        result["message"] = message
    return result


def run_row(row: Mapping[str, str], registry: Registry) -> dict[str, Any]:
    """Run one validation-data row; failures of the implementation are reported, not raised.

    The outcome is pass, fail, unsupported, unimplemented, unconfigured or error. Every
    outcome other than pass and fail has a stable ``code``: no_implementation,
    not_implemented, provider_unconfigured, missing_column, malformed_input, exception,
    malformed_response or defect. An unconfigured row names the missing providers in
    ``providers``; the Test is not run.
    """
    for column in ("Response.status", "Response.result"):
        if column not in row:
            raise ValueError("Validation rows require Response.status and Response.result")
    record = _identity(row)
    function = registry.get(row["Label"])
    if function is None:
        return _problem(record, "unsupported", "no_implementation")
    absent = registry.missing_providers(labels=[row["Label"]])
    if absent:
        result = _problem(
            record,
            "unconfigured",
            "provider_unconfigured",
            f"requires provider(s) {', '.join(absent)}, which the bound context lacks "
            "(add --replay NAME=FILE or --live NAME, or drop the provider flags)"
            if registry.context is not None and registry.context.bound
            else f"the library has no client for provider(s) {', '.join(absent)}",
        )
        result["providers"] = list(absent)
        return result
    try:
        kwargs, missing = bind(function, row)
    except ValueError as error:
        return _problem(record, "error", "malformed_input", str(error))
    if missing:
        return _problem(record, "error", "missing_column", "no column for " + ", ".join(missing))
    try:
        response = function(**kwargs)
    except NotImplementedError:
        return _problem(record, "unimplemented", "not_implemented")
    except Exception as error:
        return _problem(record, "error", "exception", f"{type(error).__name__}: {error}")
    problem = _malformed(metadata_of(function).kind, response)
    if problem:
        return _problem(record, "error", "malformed_response", problem)
    if response.comment.startswith(DEFECT_COMMENT):
        return _problem(record, "error", "defect", response.comment)
    status = text_of(response.status)
    result = response.result
    shown = json.dumps(result) if isinstance(result, dict) else str(text_of(result))
    passed = status == row["Response.status"] and same_result(
        status, result, row["Response.result"]
    )
    return {
        **record,
        "Response.status": status,
        "Response.result": shown,
        "outcome": "pass" if passed else "fail",
    }


def _summary_line(counts: Mapping[str, int]) -> str:
    return ", ".join(f"{count} {name}" for name, count in sorted(counts.items()))


def _replay_dir(directory: str) -> dict[str, str]:
    """Map provider names to the standard fixture files present in ``directory``."""
    folder = Path(directory)
    if not folder.is_dir():
        raise ValueError(f"--replay-dir {directory!r} is not a directory")
    return {
        name: str(folder / file)
        for file, name in REPLAY_FIXTURES.items()
        if (folder / file).is_file()
    }


def _with_providers(
    registry: Registry,
    replay: Sequence[str],
    live: Sequence[str],
    replay_dir: str | None = None,
) -> Registry:
    """Bind the registry to recorded or live providers named on the command line.

    Replay is strict: a request that was not recorded fails and never reaches the
    network. ``--replay`` and ``--live`` take precedence over ``--replay-dir``.
    """
    if not replay and not live and not replay_dir:
        return registry
    providers: dict[str, Provider] = {}
    if replay_dir:
        explicit = {item.partition("=")[0] for item in (*replay, *live)}
        for name, path in _replay_dir(replay_dir).items():
            if name not in explicit:
                providers[name] = ReplayProvider.from_file(path)
    for item in replay:
        name, separator, path = item.partition("=")
        if not separator or not name or not path:
            raise ValueError(f"--replay expects NAME=FILE, not {item!r}")
        providers[name] = ReplayProvider.from_file(path)
    known = set(standard_provider_names())
    standard = standard_context([n for n in live if n in known]).providers
    for name in live:
        providers[name] = standard[name] if name in standard else HttpProvider(name, "live")
    return registry.bind(Context(providers))


def main(argv: Sequence[str] | None = None, registry: Registry | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", nargs="+", help="TDWG validation-data CSV file(s)")
    parser.add_argument(
        "-l",
        "--label",
        action="append",
        default=[],
        help="run only rows of this Test label; repeatable",
    )
    parser.epilog = (
        "Each Test chooses its own source authority from its bdqval:sourceAuthority "
        "parameter (or its default) and asks the live services itself; no provider flags "
        "are needed. --replay, --replay-dir and --live are strict development overrides."
    )
    parser.add_argument("-o", "--output", help="write the JSON Lines results here, not to stdout")
    parser.add_argument("--summary", help="write a JSON summary (cumulative, per file, per label)")
    parser.add_argument(
        "--replay",
        action="append",
        default=[],
        metavar="NAME=FILE",
        help="development: answer provider NAME from a recorded fixture, strictly; repeatable",
    )
    parser.add_argument(
        "--replay-dir",
        metavar="DIR",
        help="answer each provider from its standard fixture file in DIR ("
        + ", ".join(f"{f} for {n}" for f, n in REPLAY_FIXTURES.items())
        + "); strict like --replay; --replay and --live take precedence",
    )
    parser.add_argument(
        "--live",
        action="append",
        default=[],
        metavar="NAME",
        help="development: bind provider NAME to the live service (with the other flags, a "
        "strict context); not needed for normal runs",
    )
    args = parser.parse_args(argv)
    try:
        registry = registry if registry is not None else discover()
        registry = _with_providers(registry, args.replay, args.live, args.replay_dir)
        known = {test.label for test in standard_tests()} | set(registry.labels())
        unknown = sorted(set(args.label) - known)
        if unknown:
            raise ValueError("unknown Test label(s): " + ", ".join(unknown))
        selected = set(args.label)
        total: Counter[str] = Counter()
        by_file: dict[str, Counter[str]] = {}
        by_label: dict[str, Counter[str]] = {}
        unconfigured: set[str] = set()
        with contextlib.ExitStack() as stack:
            output = (
                stack.enter_context(open(args.output, "w", encoding="utf-8"))
                if args.output
                else sys.stdout
            )
            for path in args.csv:
                file_counts = by_file.setdefault(str(path), Counter())
                for row in read_rows(path, REQUIRED_COLUMNS):
                    if selected and row["Label"] not in selected:
                        continue
                    result = run_row(row, registry)
                    for counts in (
                        total,
                        file_counts,
                        by_label.setdefault(row["Label"], Counter()),
                    ):
                        counts[result["outcome"]] += 1
                    unconfigured.update(result.get("providers", ()))
                    output.write(json.dumps(result) + "\n")
        if selected and not total:
            raise ValueError("no rows for the selected label(s) in " + ", ".join(args.csv))
        if args.summary:
            Path(args.summary).write_text(
                json.dumps(
                    {
                        "total": dict(total),
                        "files": {name: dict(c) for name, c in by_file.items()},
                        "labels": {name: dict(c) for name, c in sorted(by_label.items())},
                    },
                    indent=2,
                )
                + "\n",
                encoding="utf-8",
            )
    except (OSError, ValueError, RuntimeError, TypeError) as error:
        print(f"bdq-run: {error}", file=sys.stderr)
        return 2
    if len(by_file) > 1:
        for name, counts in by_file.items():
            print(f"bdq-run: {name}: {_summary_line(counts)}", file=sys.stderr)
    print("bdq-run: " + _summary_line(total), file=sys.stderr)
    if unconfigured:
        print(
            "bdq-run: unconfigured rows need provider(s) "
            + ", ".join(sorted(unconfigured))
            + "; the replay flags are strict: add --replay NAME=FILE or --live NAME, or run "
            "without provider flags to use the live services",
            file=sys.stderr,
        )
    return int(set(total) != {"pass"})


if __name__ == "__main__":
    raise SystemExit(main())
