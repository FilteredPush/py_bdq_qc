"""Adapter from validation-data text to Responses for the counting Measures.

The four SingleRecord Measures that count Test outcomes on one record are
given simulated Responses in the validation data, one entry per Test,
separated by `` | ``::

    {Test GUID}: Response.status={status}, Response.result="{result}"

This text form is only a test-data convention; the runtime model is a list of
:class:`SourcedResponse`, which identifies each Response by its Test GUID.
"""

import json
import re
from dataclasses import dataclass
from typing import Any

from .model import ComplianceValue, DQResponse, IssueValue, ResultState

_ENTRY = re.compile(
    r"\s*([0-9a-fA-F-]{36})\s*:\s*Response\.status=([A-Z_]+)\s*"
    r'(?:,\s*Response\.result="(.*)")?\s*'
)
_SEPARATOR = re.compile(r"\s\|\s")
_SIMPLE = {
    "COMPLIANT": ComplianceValue.COMPLIANT,
    "NOT_COMPLIANT": ComplianceValue.NOT_COMPLIANT,
    "POTENTIAL_ISSUE": IssueValue.POTENTIAL_ISSUE,
    "NOT_ISSUE": IssueValue.NOT_ISSUE,
}


@dataclass(frozen=True)
class SourcedResponse:
    """A Response, its source Test GUID, and optional record identity.

    ``record_id`` is used by MultiRecord Measures to reject duplicate
    record-level Responses. It is opaque to the library and may be omitted
    when the caller has no stable record identity.
    """

    test_guid: str
    response: DQResponse[Any]
    record_id: str | None = None


def parse_response_list(value: str | None) -> list[SourcedResponse]:
    """Parse the text form; an empty value is an empty list.

    Raises ``ValueError`` for an entry not in the form above, an unknown
    status or result, or a Test given more than once.
    """
    if value is None or not value.strip():
        return []
    seen: set[str] = set()
    responses: list[SourcedResponse] = []
    for entry in _SEPARATOR.split(value):
        match = _ENTRY.fullmatch(entry)
        if match is None:
            raise ValueError(f"Unrecognized simulated response: [{entry}]")
        guid = match.group(1).lower()
        if guid in seen:
            raise ValueError(f"Test {guid} given more than once; one response per distinct Test")
        seen.add(guid)
        try:
            status = ResultState(match.group(2))
        except ValueError:
            raise ValueError(
                f"Unrecognized Response.status for {guid}: [{match.group(2)}]"
            ) from None
        responses.append(SourcedResponse(guid, DQResponse(status, _result(guid, match.group(3)))))
    return responses


def _result(guid: str, text: str | None) -> Any:
    if not text:
        return None
    if text in _SIMPLE:
        return _SIMPLE[text]
    if text.lstrip().startswith("{"):
        try:
            changes = json.loads(text)
        except ValueError:
            raise ValueError(f"Malformed Amendment result for {guid}: [{text}]") from None
        if isinstance(changes, dict) and all(
            isinstance(k, str) and isinstance(v, str) for k, v in changes.items()
        ):
            return changes
    raise ValueError(f"Unrecognized Response.result for {guid}: [{text}]")
