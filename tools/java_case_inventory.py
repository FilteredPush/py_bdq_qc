"""Inventory the Java unit tests of the four _qc libraries (plan Step 0, Section 3.1).

Reads the sources of the pinned release tags straight from git (the commits in
baselines/provenance.json), so a moving working tree cannot change the result.
The output, tests/manifests/java_case_manifest.csv, has one row per ``@Test``
method with its assertion count and the BDQ Tests it exercises, either
directly (a call to a ``@Provides`` method) or through a helper layer (a call
to a class that a ``@Provides`` method calls). The tracing is lexical, so the
file is a proposal to review, not a finished mapping; rows with no traced
Test are kept, because helper tests can still hold useful cases.

Usage:
    python tools/java_case_inventory.py --workarea .. [--check]
"""

import argparse
import csv
import io
import json
import re
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PROVENANCE = ROOT / "baselines" / "provenance.json"
COVERAGE = ROOT / "tests" / "manifests" / "test_coverage.csv"
OUTPUT = ROOT / "tests" / "manifests" / "java_case_manifest.csv"
REVIEW = ROOT / "tests" / "manifests" / "java_case_review.csv"

COLUMNS = [
    "library",
    "test_file",
    "test_class",
    "test_method",
    "line",
    "assertions",
    "layer",
    "direct_labels",
    "traced_labels",
    "helper_classes",
    "python_test",
    "disposition",
]

ASSERTION = re.compile(r"\b(?:assert[A-Z]\w*|fail)\s*\(")
PROVIDES = re.compile(r'@Provides\(\s*"([0-9a-f-]{36})"\s*\)')
METHOD_DECL = re.compile(
    r"(?:public |protected |private )?(?:static )?(?:final )?"
    r"[\w<>\[\],.?]+(?: [\w<>\[\],.?]+)* (\w+)\s*\([^;{)]*\)\s*(?:throws [\w., ]+)?\s*\{"
)
CLASS_DECL = re.compile(r"\b(?:public\s+)?(?:final\s+)?(?:abstract\s+)?class\s+(\w+)")
QUALIFIED_CALL = re.compile(r"\b([A-Z]\w*)\.(\w+)\s*\(")
KEYWORDS = {"if", "for", "while", "switch", "catch", "return", "new", "synchronized"}


def git_show(repo: Path, commit: str, args: list[str]) -> str:
    result = subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True,
        text=True,
        check=True,
        errors="replace",
    )
    return result.stdout


def java_files(repo: Path, commit: str, subtree: str) -> dict[str, str]:
    listing = git_show(repo, commit, ["ls-tree", "-r", "--name-only", commit, subtree])
    return {
        name: git_show(repo, commit, ["show", f"{commit}:{name}"])
        for name in listing.splitlines()
        if name.endswith(".java")
    }


def strip(source: str) -> str:
    """Blank out comments and string/char literals, keeping offsets and newlines."""

    def blank(match: re.Match[str]) -> str:
        text = match.group(0)
        if text.startswith(("//", "/*")):
            return re.sub(r"[^\n]", " ", text)
        return text[0] + re.sub(r"[^\n]", " ", text[1:-1]) + text[-1]

    pattern = r'//[^\n]*|/\*.*?\*/|"(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\\n])*\''
    return re.sub(pattern, blank, source, flags=re.S)


def body_after(source: str, start: int) -> tuple[str, int]:
    """Return the brace-balanced block starting at the first ``{`` after start."""
    begin = source.index("{", start)
    depth = 0
    for index in range(begin, len(source)):
        if source[index] == "{":
            depth += 1
        elif source[index] == "}":
            depth -= 1
            if depth == 0:
                return source[begin : index + 1], index
    return source[begin:], len(source)


def class_name(source: str, path: str) -> str:
    match = CLASS_DECL.search(source)
    return match.group(1) if match else Path(path).stem


def provided_methods(files: dict[str, str]) -> dict[tuple[str, str], str]:
    """(class, method) -> GUID for ``@Provides`` methods, plus helper calls."""
    provided: dict[tuple[str, str], str] = {}
    for path, raw in files.items():
        source = strip(raw)
        owner = class_name(source, path)
        for match in PROVIDES.finditer(raw):
            tail = strip(raw[match.end() : match.end() + 3000])
            tail = re.sub(r"@\w+\s*\([^)]*\)", " ", tail)
            tail = re.sub(r"@\w+", " ", tail)
            declaration = re.search(r"\b(\w+)\s*\(", tail)
            if declaration:
                provided[(owner, declaration.group(1))] = match.group(1)
    return provided


def helper_calls(files: dict[str, str], provided: dict[tuple[str, str], str]) -> dict:
    """GUID -> set of helper (class, method) calls made by its ``@Provides`` method."""
    classes = {class_name(strip(raw), path) for path, raw in files.items()}
    calls: dict[str, set[tuple[str, str]]] = defaultdict(set)
    for path, raw in files.items():
        source = strip(raw)
        owner = class_name(source, path)
        for (cls, method), guid in provided.items():
            if cls != owner:
                continue
            for declaration in re.finditer(
                rf"\b{method}\s*\([^;{{]*\)\s*(?:throws [\w., ]+)?\s*\{{", source
            ):
                body, _ = body_after(source, declaration.start())
                for target, called in QUALIFIED_CALL.findall(body):
                    if target in classes and target != owner:
                        calls[guid].add((target, called))
    return calls


def test_methods(path: str, raw: str):
    source = strip(raw)
    owner = class_name(source, path)
    for annotation in re.finditer(r"@Test\b", source):
        declaration = METHOD_DECL.search(source, annotation.end())
        if not declaration:
            continue
        body, _ = body_after(source, declaration.start())
        line = source.count("\n", 0, annotation.start()) + 1
        yield owner, declaration.group(1), line, body


def read_review() -> dict[tuple[str, str], dict[str, str]]:
    """Reviewed class-level mappings merged into each regeneration of the inventory."""
    if not REVIEW.exists():
        return {}
    with REVIEW.open(newline="", encoding="utf-8") as handle:
        return {(row["library"], row["test_class"]): row for row in csv.DictReader(handle)}


def inventory(workarea: Path, provenance: dict) -> list[dict[str, str]]:
    labels = {}
    with COVERAGE.open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            labels[row["guid"]] = row["label"]

    rows: list[dict[str, str]] = []
    reviewed = read_review()
    libraries = provenance["java_runner"]["bundled_libraries"]
    for library, info in sorted(libraries.items()):
        repo, commit = workarea / library, info["commit"]
        main = java_files(repo, commit, "src/main")
        tests = java_files(repo, commit, "src/test")
        provided = provided_methods(main)
        by_method = {}
        for (_cls, method), guid in provided.items():
            by_method.setdefault(method, set()).add(guid)
        bdq_classes = {cls for cls, _ in provided}
        calls = helper_calls(main, provided)
        helpers = defaultdict(set)
        for guid, targets in calls.items():
            for target in targets:
                helpers[target].add(guid)
                helpers[(target[0], "*")].add(guid)

        for path, raw in sorted(tests.items()):
            for owner, method, line, body in test_methods(path, raw):
                direct: set[str] = set()
                traced: set[str] = set()
                touched: set[str] = set()
                for target, called in QUALIFIED_CALL.findall(body):
                    if (target, called) in provided:
                        direct.add(provided[(target, called)])
                    elif target in bdq_classes:
                        direct |= by_method.get(called, set())
                    elif (target, called) in helpers:
                        traced |= helpers[(target, called)]
                        touched.add(target)
                    elif (target, "*") in helpers:
                        traced |= helpers[(target, "*")]
                        touched.add(target)
                layer = "bdq" if direct else "helper" if traced or touched else "other"
                rows.append(
                    {
                        "library": library,
                        "test_file": path,
                        "test_class": owner,
                        "test_method": method,
                        "line": str(line),
                        "assertions": str(len(ASSERTION.findall(body))),
                        "layer": layer,
                        "direct_labels": ";".join(
                            sorted(labels.get(g, "unlisted:" + g) for g in direct)
                        ),
                        "traced_labels": ";".join(
                            sorted(labels.get(g, "unlisted:" + g) for g in traced - direct)
                        ),
                        "helper_classes": ";".join(sorted(touched)),
                        "python_test": reviewed.get((library, owner), {}).get("python_test", ""),
                        "disposition": reviewed.get((library, owner), {}).get("disposition", ""),
                    }
                )
    return rows


def render(rows: list[dict[str, str]]) -> str:
    out = io.StringIO()
    writer = csv.DictWriter(out, COLUMNS, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return out.getvalue()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--workarea", type=Path, required=True)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args(argv)

    provenance = json.loads(PROVENANCE.read_text(encoding="utf-8"))
    text = render(inventory(args.workarea, provenance))
    if args.check:
        current = OUTPUT.read_text(encoding="utf-8") if OUTPUT.exists() else ""
        if current != text:
            print(f"{OUTPUT} is out of date", file=sys.stderr)
            return 1
        return 0
    OUTPUT.write_text(text, encoding="utf-8", newline="")
    print(f"wrote {OUTPUT} ({text.count(chr(10)) - 1} rows)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
