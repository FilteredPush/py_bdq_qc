from dataclasses import dataclass
from enum import Enum
from typing import Generic, TypeVar


class ResultState(str, Enum):
    RUN_HAS_RESULT = "RUN_HAS_RESULT"
    INTERNAL_PREREQUISITES_NOT_MET = "INTERNAL_PREREQUISITES_NOT_MET"
    EXTERNAL_PREREQUISITES_NOT_MET = "EXTERNAL_PREREQUISITES_NOT_MET"
    NOT_RUN = "NOT_RUN"
    AMENDED = "AMENDED"
    FILLED_IN = "FILLED_IN"
    NOT_AMENDED = "NOT_AMENDED"


class ComplianceValue(str, Enum):
    COMPLIANT = "COMPLIANT"
    NOT_COMPLIANT = "NOT_COMPLIANT"


class IssueValue(str, Enum):
    POTENTIAL_ISSUE = "POTENTIAL_ISSUE"
    NOT_ISSUE = "NOT_ISSUE"


class CompletenessValue(str, Enum):
    COMPLETE = "COMPLETE"
    NOT_COMPLETE = "NOT_COMPLETE"


# Amendments return the changed Darwin Core terms ("dwc:eventDate") with
# string values; Measures return a number or a string such as COMPLETE.
AmendmentValue = dict[str, str]
MeasureValue = int | float | str

T = TypeVar("T")


@dataclass(frozen=True)
class DQResponse(Generic[T]):
    status: ResultState
    result: T | None = None
    comment: str = ""
