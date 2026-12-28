"""Canonical comparison of a returned Response with validation-data expectations.

The validation data states expectations as text. Amendment results are JSON
objects and compare independent of key order (the Java runner compares them
as strings, which is stricter); other results compare as strings, numbers by
value. A Response whose prerequisites are not met must have no result.
"""

import json
from enum import Enum
from typing import Any

from .model import DQResponse

STRUCTURED_STATUSES = frozenset({"AMENDED", "FILLED_IN"})


def text_of(value: Any) -> Any:
    """The comparison text of a status or result: enum value, or "" for None."""
    if isinstance(value, Enum):
        value = value.value
    return "" if value is None else value


def same_result(status: str, actual: Any, expected: str) -> bool:
    """Compare one result with its expected text, given the response status."""
    if status in STRUCTURED_STATUSES:
        try:
            expected_value = json.loads(expected)
            actual_value = actual if isinstance(actual, dict) else json.loads(actual)
        except (TypeError, ValueError):
            return False
        return bool(expected_value == actual_value)
    actual = str(text_of(actual))
    if actual == expected:
        return True
    try:
        return float(actual) == float(expected)
    except ValueError:
        return False


def response_matches(response: DQResponse[Any], status: str, result: str) -> bool:
    """True when the response has the expected status text and result text."""
    actual_status = str(text_of(response.status))
    return actual_status == status and same_result(actual_status, response.result, result)
