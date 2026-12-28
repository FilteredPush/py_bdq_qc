"""ISSUE_ANNOTATION_NOTEMPTY: does an annotation system hold annotations of the record?

Java reference: ``DwCMetadataDQ.issueAnnotationNotempty`` with ``util/AnnoSys`` and
``util/AnnotationSystem`` (rec_occur_qc, specification version 2026-12-12).

``bdqval:annotationSystem`` selects one of two kinds of system:

* **AnnoSys** (the default; the name, or its service IRI), the annotation system of the BGBM
  integrated with GBIF. AnnoSys identifies a record by its Darwin Core triplet (institution code,
  collection code, catalogue number), so ``oa:hasTarget``, the record's IRI, is first looked up in
  GBIF (the occurrence itself for a GBIF occurrence IRI, otherwise the occurrences whose
  ``dwc:occurrenceID`` is the IRI) for its triplets, and AnnoSys is asked about each. The
  providers are ``annosys`` and ``gbif-occurrences``. Java asks AnnoSys whether it is available
  (the service's answer for a dummy triplet) before it looks at ``oa:hasTarget``, so an
  unreachable AnnoSys gives ``EXTERNAL_PREREQUISITES_NOT_MET`` even for an empty target; the
  Python Test keeps that order, which is also the order of the specification.
* **A W3C Web Annotation system**: an http(s) IRI that returns Web Annotation JSON-LD (a
  collection, a page or an annotation); its pages are followed and the targets of its annotations
  compared with ``oa:hasTarget``. The provider is ``web-annotation``. ``"W3C Web Annotation"``
  names the data model, not a system that can be queried.

A service that does not answer, or answers with something that is not the expected JSON, makes
the Test ``EXTERNAL_PREREQUISITES_NOT_MET``; it is never a scientific negative.
"""

import json
import re
import urllib.parse
from collections.abc import Callable
from dataclasses import dataclass
from typing import Annotated, Any

from bdq_qc.ffdq import (
    Consulted,
    Context,
    DQResponse,
    IssueValue,
    Parameter,
    Provider,
    Request,
    ResultState,
    ServiceUnavailable,
    is_empty,
    issue,
)
from bdq_qc.providers.standard import ANNOSYS, GBIF_OCCURRENCES, WEB_ANNOTATION

ANNOSYS_IDENTIFIER = "AnnoSys"
ANNOSYS_BASE = "https://annosys.bgbm.fu-berlin.de/AnnoSys"
ANNOSYS_SERVICES = ANNOSYS_BASE + "/services"
GBIF_API = "https://api.gbif.org/v1"
MAX_PAGES = 100
DEFAULT_ALERT_IF = (
    "oa:Annotation with oa:hasTarget having as object any dwciri:term instance that is part "
    "of the SingleRecord under Test."
)

_VERSION = "https://rs.tdwg.org/bdqtest/terms/version/{guid}-2026-12-16"
_GUID = "fecaa8a3-bbd8-4c5a-a424-13c37c4bb7b1"
_GBIF_OCCURRENCE = re.compile(
    r"https?://(?:www\.gbif\.org|gbif\.org|api\.gbif\.org/v1)/occurrence/([0-9]+)/?"
)
_JAVA_BLANK = "".join(map(chr, range(0x21)))
_UNSAFE_IRI = re.compile(r"[\x00-\x20\x7f<>\"{}|\\^`]")


class _NotFound(ServiceUnavailable):
    """HTTP 404; GBIF's answer for an occurrence that does not exist."""


@dataclass(frozen=True)
class Triplet:
    """A Darwin Core triplet: dwc:institutionCode, dwc:collectionCode, dwc:catalogNumber."""

    institution_code: str
    collection_code: str
    catalog_number: str

    def __str__(self) -> str:
        return f"{self.institution_code}:{self.collection_code}:{self.catalog_number}"


@dataclass(frozen=True)
class RecordAnnotations:
    """The annotations AnnoSys holds of one record."""

    has_annotation: bool
    size: int


def _trim(value: str) -> str:
    """Java ``String.trim``: remove characters up to U+0020 from both ends."""
    return value.strip(_JAVA_BLANK)


def _text(value: Any) -> str:
    """Java ``toString`` of a parsed JSON scalar (``""`` for null)."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, str):
        return value
    if isinstance(value, (int, float)):
        return str(value)
    return json.dumps(value)


def _equals_ignore_case(a: str, b: str) -> bool:
    """Java ``equalsIgnoreCase``: per character, equal or equal after upper then lower casing."""
    if len(a) != len(b):
        return False
    for x, y in zip(a, b, strict=True):
        if x == y:
            continue
        ux, uy = x.upper(), y.upper()
        if len(ux) == len(uy) == 1 and (ux == uy or ux.lower() == uy.lower()):
            continue
        return False
    return True


def is_annosys(annotation_system: str | None) -> bool:
    """Does a value of bdqval:annotationSystem select AnnoSys (the name or its service IRI)?"""
    if annotation_system is None:
        return False
    s = _trim(annotation_system).rstrip("/")
    if s.startswith("http://"):
        s = "https://" + s[len("http://") :]
    return _equals_ignore_case(s, ANNOSYS_IDENTIFIER) or _equals_ignore_case(s, ANNOSYS_BASE)


def is_queryable(annotation_system: str | None) -> bool:
    """Is a value of bdqval:annotationSystem an http(s) IRI, so a system that can be queried?"""
    if annotation_system is None:
        return False
    s = _trim(annotation_system)
    return s.startswith("http://") or s.startswith("https://")


def _encode(value: str) -> str:
    """Java ``URLEncoder.encode(value, "UTF-8")`` with spaces as ``%20``."""
    return urllib.parse.quote(value, safe="*").replace("~", "%7E")


def _parse(body: str) -> Any:
    try:
        return json.loads(body)
    except (ValueError, RecursionError) as error:
        raise ServiceUnavailable(f"Not JSON: {error}") from error


def _get_json(provider: Provider, request: Request) -> Any:
    try:
        response = provider.fetch(request)
    except ValueError as error:  # an address the transport cannot send
        raise ServiceUnavailable(f"Not a URL that can be read: {request.url}") from error
    if response.status == 404:
        raise _NotFound(f"HTTP 404 from {request.url}")
    if response.status != 200:
        raise ServiceUnavailable(f"HTTP {response.status} from {request.url}")
    return _parse(response.body)


def triplets_of(occurrences: list[Any]) -> list[Triplet]:
    """The distinct, complete Darwin Core triplets of parsed GBIF occurrences, in order."""
    found: dict[Triplet, None] = {}
    for occurrence in occurrences:
        if isinstance(occurrence, dict):
            i = _trim(_text(occurrence.get("institutionCode")))
            c = _trim(_text(occurrence.get("collectionCode")))
            n = _trim(_text(occurrence.get("catalogNumber")))
            if i and c and n:
                found[Triplet(i, c, n)] = None
    return list(found)


def record_annotations_of(response: Any) -> RecordAnnotations:
    """Read a parsed AnnoSys record annotations response."""
    if not isinstance(response, dict) or "hasAnnotation" not in response:
        raise ServiceUnavailable("Not an AnnoSys record annotations response")
    has = response["hasAnnotation"] is True
    size = response.get("size")
    if isinstance(size, (int, float)) and not isinstance(size, bool):
        try:
            return RecordAnnotations(has, int(size))
        except (OverflowError, ValueError):
            pass
    return RecordAnnotations(has, 1 if has else 0)


def _type_of(document: dict[str, Any]) -> str | None:
    kind = document["type"] if "type" in document else document.get("@type")
    if isinstance(kind, list) and kind:
        kind = kind[0]
    if kind is None:
        return None
    text = _text(kind)
    start = max(text.rfind("#"), text.rfind("/")) + 1
    return text[start:].replace("oa:", "").replace("as:", "")


def _add_targets(target: Any, targets: set[str]) -> None:
    if target is None:
        return
    if isinstance(target, str):
        targets.add(_trim(target))
    elif isinstance(target, list):
        for item in target:
            _add_targets(item, targets)
    elif isinstance(target, dict):
        source = target.get("source")
        if source is not None:
            _add_targets(source, targets)
        else:
            identifier = target["id"] if "id" in target else target.get("@id")
            if identifier is not None:
                targets.add(_trim(_text(identifier)))


def collect_targets(document: Any, targets: set[str]) -> Any:
    """Add the targets of the annotations of a parsed JSON-LD document to ``targets``.

    Returns the next page to read: an embedded page (a dict), the IRI of a page (a str), or None.
    """
    if not isinstance(document, dict):
        return None
    if _type_of(document) == "Annotation":
        _add_targets(document.get("target"), targets)
        return None
    if _type_of(document) == "AnnotationCollection" or "first" in document:
        return document.get("first")
    items = document.get("items")
    if isinstance(items, list):
        for item in items:
            if isinstance(item, dict):
                _add_targets(item.get("target"), targets)
    return document.get("next")


def _readable(iri: str) -> str:
    """The address to request for an IRI of an annotation system, or raise ServiceUnavailable."""
    parts = urllib.parse.urlsplit(iri)
    if parts.scheme not in ("http", "https") or not parts.netloc or _UNSAFE_IRI.search(iri):
        raise ServiceUnavailable(f"Not an IRI that can be read: {iri}")
    return urllib.parse.quote(iri, safe="%:/?#[]@!$&'()*+,;=-._~")


def system_targets(provider: Provider, annotation_system: str) -> set[str]:
    """The targets of all annotations of a Web Annotation system, following its pages."""
    result: set[str] = set()
    first = _trim(annotation_system)
    visited = {first}
    current: Any = _get_json(provider, Request(_readable(first)))
    pages = 0
    while current is not None and pages < MAX_PAGES:
        pages += 1
        following = collect_targets(current, result)
        current = None
        if isinstance(following, dict):
            current = following
        elif isinstance(following, str) and following not in visited:
            visited.add(following)
            current = _get_json(provider, Request(_readable(following)))
    return result


def gbif_triplets(provider: Provider, iri: str) -> list[Triplet]:
    """The triplets of the GBIF occurrences identified by an IRI (see the module docstring)."""
    target = _trim(iri)
    occurrence = _GBIF_OCCURRENCE.fullmatch(target)
    if occurrence:
        try:
            found = _get_json(provider, Request(f"{GBIF_API}/occurrence/{occurrence.group(1)}"))
        except _NotFound:
            return []
        return triplets_of([found])
    result = _get_json(
        provider,
        Request.of(f"{GBIF_API}/occurrence/search", {"limit": "50", "occurrenceId": target}),
    )
    results = result.get("results") if isinstance(result, dict) else None
    return triplets_of(results if isinstance(results, list) else [])


def annosys_record(provider: Provider, triplet: Triplet) -> RecordAnnotations:
    """Ask AnnoSys for the annotations of the record with the given triplet."""
    url = (
        f"{ANNOSYS_SERVICES}/records/{_encode(triplet.institution_code)}/"
        f"{_encode(triplet.collection_code)}/{_encode(triplet.catalog_number)}/annotations"
    )
    return record_annotations_of(_get_json(provider, Request(url)))


def _external(comment: str) -> DQResponse[IssueValue]:
    return DQResponse(ResultState.EXTERNAL_PREREQUISITES_NOT_MET, None, comment)


def _empty_target() -> DQResponse[IssueValue]:
    return DQResponse(
        ResultState.INTERNAL_PREREQUISITES_NOT_MET,
        None,
        "oa:hasTarget is bdqval:Empty: the record under evaluation is not identified.",
    )


def _result(value: IssueValue, comment: str) -> DQResponse[IssueValue]:
    return DQResponse(ResultState.RUN_HAS_RESULT, value, comment)


def _criteria_note(alert_if: str | None, what: str) -> str:
    if is_empty(alert_if) or alert_if == DEFAULT_ALERT_IF:
        return ""
    return (
        f"Only the default bdqval:annotationAlertIf criteria (any {what}) are supported; "
        "the criteria given were not applied. | "
    )


def _with_annosys(context: Context, target: str | None, alert_if: str | None) -> Any:
    annosys = context.provider(ANNOSYS)
    gbif = context.provider(GBIF_OCCURRENCES)
    unavailable = f"The bdqval:annotationSystem AnnoSys [{ANNOSYS_BASE}] is not available: "
    try:
        annosys_record(annosys, Triplet("-", "-", "-"))  # availability: does the service answer?
    except ServiceUnavailable as error:
        return _external(unavailable + str(error))
    if is_empty(target):
        return _empty_target()
    assert target is not None
    note = _criteria_note(alert_if, "annotation of the record")
    try:
        triplets = gbif_triplets(gbif, target)
    except ServiceUnavailable as error:
        return _external(
            f"Unable to look up the record [{_trim(target)}] in GBIF for the Darwin Core triplet "
            f"by which AnnoSys identifies records: {error}"
        )
    shown = "[" + ", ".join(map(str, triplets)) + "]"
    if not triplets:
        return _result(
            IssueValue.NOT_ISSUE,
            note + f"No record in GBIF with the IRI [{_trim(target)}] (as dwc:occurrenceID or GBIF "
            "occurrence IRI) gives a Darwin Core triplet, by which AnnoSys identifies records, "
            "so no annotations in AnnoSys reference the record.",
        )
    annotated = []
    for triplet in triplets:
        try:
            held = annosys_record(annosys, triplet)
        except ServiceUnavailable as error:
            return _external(unavailable + str(error))
        if held.has_annotation:
            annotated.append(f"{triplet} ({held.size})")
    if annotated:
        return _result(
            IssueValue.POTENTIAL_ISSUE,
            note + f"AnnoSys holds annotations of the record [{_trim(target)}], by its Darwin "
            f"Core triplet from GBIF: {', '.join(annotated)}.",
        )
    return _result(
        IssueValue.NOT_ISSUE,
        note + f"AnnoSys holds no annotations of the record [{_trim(target)}], by its Darwin "
        f"Core triplet from GBIF: {shown}.",
    )


def _with_web_annotation(
    context: Context, system: str, target: str | None, alert_if: str | None
) -> Any:
    if not is_queryable(system):
        return _external(
            f"The bdqval:annotationSystem [{system}] is not available: it is not an annotation "
            "system that can be queried (W3C Web Annotation is a data model)."
        )
    try:
        targets = system_targets(context.provider(WEB_ANNOTATION), system)
    except ServiceUnavailable as error:
        return _external(f"The bdqval:annotationSystem [{system}] is not available: {error}")
    if is_empty(target):
        return _empty_target()
    assert target is not None
    note = _criteria_note(alert_if, "annotation with an oa:hasTarget referencing the record")
    record = _trim(target)
    if record in targets:
        return _result(
            IssueValue.POTENTIAL_ISSUE,
            note + f"An annotation in the bdqval:annotationSystem [{system}] has an oa:hasTarget "
            f"referencing the record [{record}].",
        )
    return _result(
        IssueValue.NOT_ISSUE,
        note + f"No annotation in the bdqval:annotationSystem [{system}] has an oa:hasTarget "
        f"referencing the record [{record}].",
    )


def issue_annotation_notempty(context: Context) -> Callable[..., Any]:
    @issue(
        label="ISSUE_ANNOTATION_NOTEMPTY",
        guid=_GUID,
        version=_VERSION.format(guid=_GUID),
        specification="EXTERNAL_PREREQUISITES_NOT_MET if the bdqval:annotationSystem is not "
        "available; INTERNAL_PREREQUISITES_NOT_MET if oa:hasTarget is bdqval:Empty; "
        "POTENTIAL_ISSUE if an annotation in the bdqval:annotationSystem exists and has an "
        "oa:hasTarget referencing the bdqffdq:SingleRecord under evaluation with matching "
        "bdqval:annotationAlertIf criteria; otherwise NOT_ISSUE.",
    )
    def issue_annotation_notempty(
        has_target: Annotated[str | None, Consulted("oa:hasTarget")],
        annotation_system: Annotated[str | None, Parameter("bdqval:annotationSystem")] = (
            ANNOSYS_IDENTIFIER
        ),
        annotation_alert_if: Annotated[str | None, Parameter("bdqval:annotationAlertIf")] = (
            DEFAULT_ALERT_IF
        ),
    ) -> DQResponse[IssueValue]:
        system = (
            ANNOSYS_IDENTIFIER if is_empty(annotation_system) else _trim(annotation_system or "")
        )
        if is_annosys(system):
            response: DQResponse[IssueValue] = _with_annosys(
                context, has_target, annotation_alert_if
            )
        else:
            response = _with_web_annotation(context, system, has_target, annotation_alert_if)
        return response

    return issue_annotation_notempty
