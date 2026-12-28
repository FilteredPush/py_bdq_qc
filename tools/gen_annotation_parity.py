"""Generate tests/data/annotation_java_parity.jsonl (Step 17) with the Java oracle.

Usage: python tools/gen_annotation_parity.py CLASSPATH ORACLE_CLASSES_DIR

CLASSPATH is the rec_occur_qc jar followed by its dependencies (``mvn dependency:build-classpath``).
``tools/java_oracle/AnnotationOracle.java`` must be compiled into ORACLE_CLASSES_DIR (see
``tools/java_oracle/README.md``). The cases cover the offline logic of
ISSUE_ANNOTATION_NOTEMPTY: the selection of AnnoSys and of a queryable system, GBIF triplets,
AnnoSys record answers, the targets of Web Annotation documents, and the whole Test against a
Web Annotation system served by an in-process HTTP server (pages by IRI, redirects of none,
errors, malformed JSON, empty targets). The AnnoSys service is remote and not run. Differences
from Java are not recorded here: see ``tests/test_metadata_annotation.py``.
"""

import json
import subprocess
import sys
from pathlib import Path

OUT = Path(__file__).parent.parent / "tests" / "data" / "annotation_java_parity.jsonl"

SYSTEMS = [
    None,
    "",
    " ",
    "AnnoSys",
    "annosys",
    "ANNOSYS",
    " AnnoSys ",
    "\tAnnoSys\n",
    "AnnoSys/",
    "AnnoSys//",
    "AnnoSyſ",
    "https://annosys.bgbm.fu-berlin.de/AnnoSys",
    "https://annosys.bgbm.fu-berlin.de/AnnoSys/",
    "https://annosys.bgbm.fu-berlin.de/AnnoSys///",
    "http://annosys.bgbm.fu-berlin.de/AnnoSys",
    "http://annosys.bgbm.fu-berlin.de/AnnoSys/ ",
    "HTTP://annosys.bgbm.fu-berlin.de/AnnoSys",
    "HTTPS://ANNOSYS.BGBM.FU-BERLIN.DE/ANNOSYS",
    "https://annosys.bgbm.fu-berlin.de/AnnoSys/services",
    "https://annosys.bgbm.fu-berlin.de/",
    "https://annosys.bgbm.fu-berlin.de/annosys2",
    "W3C Web Annotation",
    "some annotation store",
    "https://example.org/annotations",
    "http://example.org/annotations",
    " https://example.org/annotations ",
    "HTTPS://example.org/annotations",
    "ftp://example.org/annotations",
    "file:///etc/passwd",
    "http:/example.org",
    "http://",
    "https://",
    "\x00",
    "AnnoSys\x00",
]

OCCURRENCES = [
    "[]",
    '[{"institutionCode": "B", "collectionCode": "Herbarium Berolinense",'
    ' "catalogNumber": "B -W 20363 -01 0"}]',
    '[{"institutionCode": "B", "collectionCode": "C", "catalogNumber": "N"},'
    ' {"institutionCode": "B", "collectionCode": "C", "catalogNumber": "N"}]',
    '[{"institutionCode": "MCZ", "catalogNumber": "421663"}]',
    '[{"institutionCode": " B ", "collectionCode": "\\tC", "catalogNumber": "N "}]',
    '[{"institutionCode": "B", "collectionCode": "  ", "catalogNumber": "N"}]',
    '[{"institutionCode": "B", "collectionCode": "C", "catalogNumber": null}]',
    '[{"institutionCode": "B", "collectionCode": "C", "catalogNumber": 12345}]',
    '[{"institutionCode": "B", "collectionCode": "C", "catalogNumber": true}]',
    '[{"institutionCode": "B", "collectionCode": "C", "catalogNumber": "1"},'
    ' {"institutionCode": "B", "collectionCode": "C", "catalogNumber": "2"}, "x", 3, null, []]',
    '[{"institutionCode": "A:B", "collectionCode": "C", "catalogNumber": "N"},'
    ' {"institutionCode": "A", "collectionCode": "B:C", "catalogNumber": "N"}]',
    '[{"institutionCode": "É", "collectionCode": "ü", "catalogNumber": "ß 1"}]',
    '[{"INSTITUTIONCODE": "B", "collectionCode": "C", "catalogNumber": "N"}]',
    '{"institutionCode": "B"}',
]

RECORDS = [
    '{"record": "r", "hasAnnotation": true, "size": 1, "annotations": []}',
    '{"record": "not found", "hasAnnotation": false, "size": 0, "annotations": []}',
    '{"hasAnnotation": true}',
    '{"hasAnnotation": false}',
    '{"hasAnnotation": true, "size": 7}',
    '{"hasAnnotation": true, "size": 2.9}',
    '{"hasAnnotation": true, "size": "3"}',
    '{"hasAnnotation": true, "size": null}',
    '{"hasAnnotation": false, "size": 5}',
    '{"hasAnnotation": "true"}',
    '{"hasAnnotation": 1}',
    '{"hasAnnotation": null}',
    '{"hasAnnotation": true, "size": true}',
    '{"hasannotation": true}',
    "{}",
    "[]",
    '"hasAnnotation"',
    "null",
    "12",
    "not json",
    "",
    '{"hasAnnotation": true',
]

ANNOTATION = '{"type": "Annotation", "target": "https://example.org/a"}'
DOCUMENTS = [
    ANNOTATION,
    '{"@type": "Annotation", "target": "https://example.org/a"}',
    '{"type": ["Annotation", "Other"], "target": " https://example.org/a "}',
    '{"type": "oa:Annotation", "target": "https://example.org/a"}',
    '{"type": "http://www.w3.org/ns/oa#Annotation", "target": "https://example.org/a"}',
    '{"type": "as:Annotation", "target": "https://example.org/a"}',
    '{"type": "annotation", "target": "https://example.org/a"}',
    '{"type": [], "target": "https://example.org/a"}',
    '{"target": "https://example.org/a"}',
    '{"type": "Annotation", "target": ["https://example.org/a", {"source": "https://example.org/b"},'
    ' {"id": "https://example.org/c"}, {"@id": "https://example.org/d"},'
    ' {"id": "https://example.org/e", "source": "https://example.org/f"},'
    ' {"source": null, "id": "https://example.org/g"}, {"selector": {}}, 5, true, null, [["https://example.org/h"]]]}',
    '{"type": "Annotation", "target": {"source": {"id": "https://example.org/a"}}}',
    '{"type": "Annotation", "target": {"source": ["https://example.org/a", "https://example.org/b"]}}',
    '{"type": "Annotation", "target": {"id": 42}}',
    '{"type": "Annotation", "target": {"id": true}}',
    '{"type": "Annotation"}',
    '{"type": "AnnotationPage", "items": [{"type": "Annotation", "target": "https://example.org/a"},'
    ' {"target": "https://example.org/b"}, "x", 5, null, {"target": {"id": "https://example.org/c"}}],'
    ' "next": "https://example.org/page2"}',
    '{"type": "AnnotationPage", "items": [], "next": {"type": "AnnotationPage", "items": []}}',
    '{"type": "AnnotationPage", "items": {"target": "https://example.org/a"}}',
    '{"type": "AnnotationPage", "items": [{"target": "https://example.org/a"}], "next": null}',
    '{"type": "AnnotationPage", "items": [{"target": "https://example.org/a"}], "next": 5}',
    '{"type": "AnnotationCollection", "first": "https://example.org/page1",'
    ' "items": [{"target": "https://example.org/a"}]}',
    '{"type": "AnnotationCollection", "first": {"type": "AnnotationPage", "items": []}}',
    '{"type": "AnnotationCollection"}',
    '{"type": "AnnotationCollection", "first": null}',
    '{"first": "https://example.org/page1"}',
    '{"first": null, "items": [{"target": "https://example.org/a"}]}',
    '{"@context": "http://www.w3.org/ns/anno.jsonld", "total": 1}',
    '{"type": "Collection", "items": [{"target": "https://example.org/a"}]}',
    "[]",
    "[" + ANNOTATION + "]",
    '"x"',
    "null",
    "{}",
    "not json",
    "",
]


def anno(target: str) -> str:
    return json.dumps({"type": "Annotation", "motivation": "commenting", "target": target})


def page(targets: list[str], following: object = None) -> str:
    body: dict[str, object] = {
        "type": "AnnotationPage",
        "items": [json.loads(anno(t)) for t in targets],
    }
    if following is not None:
        body["next"] = following
    return json.dumps(body)


def collection(first: object) -> str:
    return json.dumps(
        {
            "@context": "http://www.w3.org/ns/anno.jsonld",
            "type": "AnnotationCollection",
            "first": first,
        }
    )


def ok(body: str) -> dict[str, object]:
    return {"status": 200, "body": body}


A, B, C = (
    "https://example.org/bdq/test/occurrence/1",
    "https://example.org/b",
    "https://example.org/c",
)
STATIC = {"/c": ok(collection({"type": "AnnotationPage", "items": json.loads(page([A]))["items"]}))}
PAGED = {
    "/c": ok(collection("{base}/p1")),
    "/p1": ok(page([B], "{base}/p2")),
    "/p2": ok(page([C], "{base}/p1")),
}
EMBEDDED = {"/c": ok(collection(json.loads(page([B], json.loads(page([A]))))))}
ENDLESS = {
    f"/p{i}": ok(page([f"https://example.org/{i}"], "{base}/p" + str(i + 1))) for i in range(150)
}

WEB_CASES: list[tuple[str | None, str | None, str | None, dict[str, object]]] = []
for target in (
    A,
    f" {A}\t",
    "https://example.org/bdq/test/occurrence/2",
    B,
    C,
    "",
    "  ",
    None,
    "null",
):
    for routes in (STATIC, PAGED, EMBEDDED):
        WEB_CASES.append((target, "{base}/c", None, routes))
WEB_CASES += [
    (A, "{base}/c", "something", STATIC),
    (A, "{base}/c", "", STATIC),
    (A, " {base}/c ", None, STATIC),
    (A, "{base}/missing", None, STATIC),
    ("", "{base}/missing", None, STATIC),
    (None, "{base}/c", None, {"/c": {"status": 500, "body": ""}}),
    (A, "{base}/c", None, {"/c": {"status": 204, "body": ""}}),
    (A, "{base}/c", None, {"/c": {"status": 404, "body": "{}"}}),
    (A, "{base}/c", None, {"/c": ok("not json")}),
    (A, "{base}/c", None, {"/c": ok("")}),
    (A, "{base}/c", None, {"/c": ok("[]")}),
    (A, "{base}/c", None, {"/c": ok("{}")}),
    (A, "{base}/c", None, {"/c": ok(anno(A))}),
    (A, "{base}/c", None, {"/c": ok(anno(B))}),
    (A, "{base}/c", None, {"/c": ok(page([B, A]))}),
    (A, "{base}/c", None, {"/c": ok(page([B], "{base}/missing"))}),
    (A, "{base}/c", None, {"/c": ok(page([B], "/relative"))}),
    (A, "{base}/c", None, {"/c": ok(page([B], "file:///etc/hostname"))}),
    (A, "{base}/c", None, {"/c": ok(page([B], "ftp://example.org/x"))}),
    (A, "{base}/c", None, {"/c": ok(page([B], "{base}/c"))}),
    (A, "{base}/c", None, {"/c": ok(collection("{base}/p1")), "/p1": ok("not json")}),
    ("https://example.org/0", "{base}/p0", None, ENDLESS),
    ("https://example.org/99", "{base}/p0", None, ENDLESS),
    ("https://example.org/100", "{base}/p0", None, ENDLESS),
    (A, "W3C Web Annotation", None, STATIC),
    (A, "some annotation store", None, STATIC),
    (A, "ftp://example.org/c", None, STATIC),
    (A, "{base}/c?x=1", None, {"/c": ok(page([A]))}),
    (A, "{base}/c", None, {"/c": ok(page(["https://example.org/ünï"])), "/x": ok("")}),
    ("https://example.org/ünï", "{base}/c", None, {"/c": ok(page(["https://example.org/ünï"]))}),
]


def cases() -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    rows += [{"op": "ANNOSYS", "args": [s]} for s in SYSTEMS]
    rows += [{"op": "QUERYABLE", "args": [s]} for s in SYSTEMS]
    rows += [{"op": "TRIPLETS", "args": [t]} for t in OCCURRENCES]
    rows += [{"op": "RECORD", "args": [t]} for t in RECORDS]
    rows += [{"op": "COLLECT", "args": [t]} for t in DOCUMENTS]
    for target, system, alert_if, routes in WEB_CASES:
        rows.append({"op": "WEB", "args": [target, system, alert_if, json.dumps(routes)]})
    return rows


def main(argv: list[str]) -> int:
    classpath, oracle = argv
    rows = cases()
    stdin = "".join(json.dumps(row) + "\n" for row in rows)
    done = subprocess.run(
        ["java", "-cp", f"{classpath}:{oracle}", "AnnotationOracle"],
        input=stdin,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
    )
    lines = [line for line in done.stdout.splitlines() if line.startswith("{")]
    if len(lines) != len(rows):
        raise SystemExit(f"oracle answered {len(lines)} of {len(rows)} cases")
    results = [json.loads(line) for line in lines]
    with open(OUT, "w", encoding="utf-8") as handle:
        for row, result in zip(rows, results, strict=True):
            if result["op"] != row["op"] or result["args"] != row["args"]:
                raise SystemExit(f"oracle answered out of order at {row['op']}")
            handle.write(json.dumps({**row, "java": result["java"]}, ensure_ascii=False) + "\n")
    print(f"{len(rows)} cases written to {OUT}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
