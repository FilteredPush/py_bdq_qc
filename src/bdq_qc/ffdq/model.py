from dataclasses import dataclass
from enum import Enum
from typing import Generic, TypeVar


class ResultState(str, Enum):
    RUN_HAS_RESULT = "RUN_HAS_RESULT"
    INTERNAL_PREREQUISITES_NOT_MET = "INTERNAL_PREREQUISITES_NOT_MET"
    EXTERNAL_PREREQUISITES_NOT_MET = "EXTERNAL_PREREQUISITES_NOT_MET"
    NOT_RUN = "NOT_RUN"


class ComplianceValue(str, Enum):
    COMPLIANT = "COMPLIANT"
    NOT_COMPLIANT = "NOT_COMPLIANT"


T = TypeVar("T")


@dataclass(frozen=True)
class DQResponse(Generic[T]):
    status: ResultState
    result: T | None = None
    comment: str = ""
