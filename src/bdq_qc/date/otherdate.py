"""The dwc:dateIdentified Validations and Amendment (Step 9).

Java reference: ``DwCOtherDateDQ`` in event_date_qc (``validationDateidentifiedStandard``,
``validationDateidentifiedInrange``, ``amendmentDateidentifiedStandardized``). A value is
valid when :class:`DateInterval` reads it, as for ``dwc:eventDate``; the range and the
comparison with ``dwc:eventDate`` use the same interval algebra. See
``IMPLEMENTATION_PLAN.md`` (Step 9) for the discrepancies.
"""

import re
from typing import Annotated

from bdq_qc.date import temporal
from bdq_qc.date.integers import parse_int32
from bdq_qc.date.interval import DateInterval, EventDateError
from bdq_qc.date.verbatim import State, extract_date_from_verbatim
from bdq_qc.ffdq import (
    ActedUpon,
    AmendmentValue,
    ComplianceValue,
    Consulted,
    DQResponse,
    Parameter,
    ResultState,
    amendment,
    is_empty,
    validation,
)

_VERSION = "https://rs.tdwg.org/bdqtest/terms/version/{guid}-{date}"
_IPNM = ResultState.INTERNAL_PREREQUISITES_NOT_MET

_DEFAULT_EARLIEST = "1753-01-01"
# Java's "." excludes every line terminator, Python's only "\n".
_YEAR_SEP_MONTH_SEP_DAY = re.compile(
    r"[0-9]{4}[^\n\r\u0085\u2028\u2029][0-9]{2}[^\n\r\u0085\u2028\u2029][0-9]{2}"
)
_MAX_MONTH = 12


def _parse(text: str | None) -> DateInterval | None:
    try:
        return DateInterval.parse(text)
    except EventDateError:
        return None


@validation(
    label="VALIDATION_DATEIDENTIFIED_STANDARD",
    guid="66269bdd-9271-4e76-b25c-7ab81eebe1d8",
    version=_VERSION.format(guid="66269bdd-9271-4e76-b25c-7ab81eebe1d8", date="2026-11-20"),
    specification="INTERNAL_PREREQUISITES_NOT_MET if dwc:dateIdentified is bdqval:Empty; "
    "COMPLIANT if the value of dwc:dateIdentified contains a valid ISO 8601 date; otherwise "
    "NOT_COMPLIANT",
)
def validation_dateidentified_standard(
    date_identified: Annotated[str | None, ActedUpon("dwc:dateIdentified")],
) -> DQResponse[ComplianceValue]:
    if is_empty(date_identified):
        return DQResponse(_IPNM, None, "No value provided for dwc:dateIdentified.")
    if _parse(date_identified) is None:
        return DQResponse(
            ResultState.RUN_HAS_RESULT,
            ComplianceValue.NOT_COMPLIANT,
            "dwc:dateIdentified is not a valid ISO 8601 date.",
        )
    return DQResponse(
        ResultState.RUN_HAS_RESULT,
        ComplianceValue.COMPLIANT,
        "dwc:dateIdentified is a valid ISO 8601 date.",
    )


@validation(
    label="VALIDATION_DATEIDENTIFIED_INRANGE",
    guid="dc8aae4b-134f-4d75-8a71-c4186239178e",
    version=_VERSION.format(guid="dc8aae4b-134f-4d75-8a71-c4186239178e", date="2026-11-20"),
    specification="INTERNAL_PREREQUISITES_NOT_MET if (1) dwc:dateIdentified is bdqval:Empty, or "
    "(2) dwc:dateIdentified contains an invalid value according to ISO 8601, or (3) "
    "bdqval:includeEventDate=true and dwc:eventDate is not a valid ISO 8601 date; COMPLIANT if "
    "the value of dwc:dateIdentified is between bdqval:earliestValidDate and "
    "bdqval:latestValidDate inclusive and either (1) dwc:eventDate is bdqval:Empty or "
    "bdqval:includeEventDate=false, or (2) if dwc:eventDate is a valid ISO 8601 date and "
    "dwc:dateIdentified overlaps or is later than the dwc:eventDate; otherwise NOT_COMPLIANT",
)
def validation_dateidentified_inrange(
    date_identified: Annotated[str | None, ActedUpon("dwc:dateIdentified")],
    event_date: Annotated[str | None, Consulted("dwc:eventDate")],
    earliest_valid_date: Annotated[
        str | None, Parameter("bdqval:earliestValidDate")
    ] = _DEFAULT_EARLIEST,
    latest_valid_date: Annotated[str | None, Parameter("bdqval:latestValidDate")] = "{current day}",
    include_event_date: Annotated[str | None, Parameter("bdqval:includeEventDate")] = "true",
) -> DQResponse[ComplianceValue]:
    earliest = _DEFAULT_EARLIEST if is_empty(earliest_valid_date) else earliest_valid_date
    latest = (
        temporal._clock().isoformat()
        if is_empty(latest_valid_date) or latest_valid_date == "{current day}"
        else latest_valid_date
    )
    # Java: any value other than "false" (any case, not trimmed) is treated as true.
    include = (include_event_date or "").lower() != "false"

    if is_empty(date_identified):
        return DQResponse(_IPNM, None, "No value provided for dwc:dateIdentified.")
    identified = _parse(date_identified)
    if identified is None:
        return DQResponse(_IPNM, None, "dwc:dateIdentified is not a valid ISO 8601 date.")
    bounds = _parse(f"{earliest}/{latest}")
    event = None
    if include and not is_empty(event_date):
        event = _parse(event_date)
        if event is None:
            return DQResponse(_IPNM, None, "dwc:eventDate is not a valid ISO 8601 date.")
    if bounds is None:
        return DQResponse(
            _IPNM,
            None,
            f"The range {earliest} to {latest} from bdqval:earliestValidDate and "
            "bdqval:latestValidDate is not a valid ISO 8601 date range.",
        )
    if not bounds.contains(identified):
        return DQResponse(
            ResultState.RUN_HAS_RESULT,
            ComplianceValue.NOT_COMPLIANT,
            f"dwc:dateIdentified is not within {earliest} to {latest}.",
        )
    if event is not None and not (event.overlaps(identified) or identified.start > event.end):
        return DQResponse(
            ResultState.RUN_HAS_RESULT,
            ComplianceValue.NOT_COMPLIANT,
            "dwc:dateIdentified is before the start of dwc:eventDate.",
        )
    return DQResponse(
        ResultState.RUN_HAS_RESULT,
        ComplianceValue.COMPLIANT,
        f"dwc:dateIdentified is within {earliest} to {latest}"
        + ("." if event is None else " and not before dwc:eventDate."),
    )


@amendment(
    label="AMENDMENT_DATEIDENTIFIED_STANDARDIZED",
    guid="39bb2280-1215-447b-9221-fd13bc990641",
    version=_VERSION.format(guid="39bb2280-1215-447b-9221-fd13bc990641", date="2026-11-20"),
    specification="INTERNAL_PREREQUISITES_NOT_MET if dwc:dateIdentified is bdqval:Empty; AMENDED "
    "if the value of dwc:dateIdentified is not a properly formatted ISO 8601 date but is "
    "unambiguous and altered to be a valid ISO 8601 date; otherwise NOT_AMENDED.",
)
def amendment_dateidentified_standardized(
    date_identified: Annotated[str | None, ActedUpon("dwc:dateIdentified")],
) -> DQResponse[AmendmentValue]:
    if is_empty(date_identified):
        return DQResponse(_IPNM, None, "No value provided for dwc:dateIdentified.")
    assert date_identified is not None
    if _parse(date_identified) is not None:
        return DQResponse(
            ResultState.NOT_AMENDED, None, "dwc:dateIdentified is already a valid ISO 8601 date."
        )
    extracted = extract_date_from_verbatim(date_identified)
    if extracted.state in (State.DATE, State.RANGE) and extracted.result is not None:
        return DQResponse(
            ResultState.AMENDED,
            {"dwc:dateIdentified": extracted.result},
            f"Interpreted dwc:dateIdentified [{date_identified}] as [{extracted.result}].",
        )
    if extracted.state in (State.AMBIGUOUS, State.SUSPECT):
        return DQResponse(
            ResultState.NOT_AMENDED,
            None,
            f"dwc:dateIdentified [{date_identified}] could only be interpreted as "
            f"[{extracted.result}], which is {extracted.state.value.lower()}.",
        )
    swapped = _swap_month_and_day(date_identified)
    if swapped is not None:
        return DQResponse(
            ResultState.AMENDED,
            {"dwc:dateIdentified": swapped},
            f"Interpreted dwc:dateIdentified [{date_identified}] as [{swapped}] "
            "(day and month were transposed).",
        )
    return DQResponse(
        ResultState.NOT_AMENDED, None, f"Unable to extract a date from {date_identified}."
    )


def _swap_month_and_day(text: str) -> str | None:
    """``yyyy-dd-mm`` with a second part above 12 and a third below 12 becomes ``yyyy-mm-dd``."""
    if _YEAR_SEP_MONTH_SEP_DAY.fullmatch(text) is None:
        return None
    second, third = parse_int32(text[5:7]), parse_int32(text[8:])
    if not (second > _MAX_MONTH and third < _MAX_MONTH):
        return None
    interval = _parse(f"{text[:4]}-{text[8:]}-{text[5:7]}")
    if interval is None or not interval.is_single_day:
        return None
    return interval.to_string()
