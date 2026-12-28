"""The event date consistency Validation (Step 9).

Java reference: ``DwCEventDQ.validationEventConsistent`` in event_date_qc. The
terms are compared with the day interval of ``dwc:eventDate`` (:class:`DateInterval`):
year, month and day are compared as text or integers exactly as Java does
(``"01"`` is a month, ``"2020.0"`` is not a year), and the precision tests are
those of Step 8 (``within_a_year``, ``has_resolution_day_or_finer``). See
``IMPLEMENTATION_PLAN.md`` (Step 9) for the discrepancies.
"""

import re
from typing import Annotated

from bdq_qc.date import eventdate
from bdq_qc.date.construct import has_resolution_day_or_finer, within_a_year
from bdq_qc.date.integers import parse_int32
from bdq_qc.date.interval import DateInterval, EventDateError
from bdq_qc.ffdq import ActedUpon, ComplianceValue, DQResponse, ResultState, is_empty, validation

_VERSION = "https://rs.tdwg.org/bdqtest/terms/version/{guid}-{date}"
_IPNM = ResultState.INTERNAL_PREREQUISITES_NOT_MET
_JAVA_BLANK = "".join(chr(code) for code in range(0x21))
_DAY_SECONDS = 86400
_MONTH_DAYS = 31


def _integer(text: str | None) -> int | None:
    try:
        return parse_int32(text)
    except ValueError:
        return None


@validation(
    label="VALIDATION_EVENT_CONSISTENT",
    guid="5618f083-d55a-4ac2-92b5-b9fb227b832f",
    version=_VERSION.format(guid="5618f083-d55a-4ac2-92b5-b9fb227b832f", date="2026-11-20"),
    specification="INTERNAL_PREREQUISITES_NOT_MET if dwc:eventDate is bdqval:Empty, or all of "
    "dwc:year, dwc:month, dwc:day, dwc:startDayOfYear and dwc:endDayOfYear are bdqval:Empty; "
    "COMPLIANT if all of the following conditions are met (1) dwc:year is bdqval:Empty or "
    "dwc:eventDate has a precision of one year or finer and and is within a single year and the "
    "provided value of dwc:year matches the year expressed in dwc:eventDate, and (2) dwc:month "
    "is bdqval:Empty or dwc:eventDate has a precision of one month or finer and is within a "
    "single month and the provided value in dwc:month matches the month represented by "
    "dwc:eventDate, and (3) dwc:day is bdqval:Empty or dwc:eventDate has a precision of a day "
    "or less and is within a single day and the provided value in dwc:day matches the day "
    "represented by dwc:eventDate, and (4) dwc:startDayOfYear is empty or dwc:eventDate has a "
    "precision of one day or finer and the provided value in dwc:startDayOfYear matches the "
    "start day of the year of the range represented by dwc:eventDate, and (5) "
    "dwc:endDayOfYear is empty or dwc:eventDate has a precision of one day or finer and the "
    "provided value in dwc:endDayOfYear matches the end day of the year of the range "
    "represented by dwc:eventDate; otherwise NOT_COMPLIANT.",
)
def validation_event_consistent(
    event_date: Annotated[str | None, ActedUpon("dwc:eventDate")],
    year: Annotated[str | None, ActedUpon("dwc:year")],
    month: Annotated[str | None, ActedUpon("dwc:month")],
    day: Annotated[str | None, ActedUpon("dwc:day")],
    start_day_of_year: Annotated[str | None, ActedUpon("dwc:startDayOfYear")],
    end_day_of_year: Annotated[str | None, ActedUpon("dwc:endDayOfYear")],
) -> DQResponse[ComplianceValue]:
    if is_empty(event_date):
        return DQResponse(_IPNM, None, "No value provided for dwc:eventDate.")
    if all(is_empty(term) for term in (year, month, day, start_day_of_year, end_day_of_year)):
        return DQResponse(
            _IPNM,
            None,
            "No value provided for dwc:year, dwc:month, dwc:day, dwc:startDayOfYear or "
            "dwc:endDayOfYear; nothing to compare with dwc:eventDate.",
        )
    assert event_date is not None
    try:
        interval = DateInterval.parse(event_date)
    except EventDateError:
        return DQResponse(
            _IPNM,
            None,
            f"dwc:eventDate [{event_date}] is not an ISO 8601 date or range; cannot compare.",
        )
    problems: list[str] = []
    cannot_interpret = False
    start, end = interval.start, interval.end

    if not is_empty(year):
        assert year is not None
        if start.year != end.year:
            problems.append("dwc:eventDate covers more than one year, but dwc:year has a value.")
        elif within_a_year(interval) and year.strip(_JAVA_BLANK) != str(start.year):
            problems.append(f"dwc:year [{year}] does not match dwc:eventDate [{event_date}].")

    if not is_empty(month):
        assert month is not None
        if interval.duration_days > _MONTH_DAYS:
            problems.append("dwc:eventDate covers more than a month, but dwc:month has a value.")
        elif start.month != end.month:
            problems.append("dwc:eventDate spans a month boundary, but dwc:month has a value.")
        elif re.sub(r"^0", "", month.strip(_JAVA_BLANK)) != str(start.month):
            problems.append(f"dwc:month [{month}] does not match dwc:eventDate [{event_date}].")

    day_or_finer = has_resolution_day_or_finer(event_date)
    if not is_empty(day):
        if not day_or_finer:
            problems.append(
                "dwc:eventDate has a precision coarser than a day, but dwc:day has a value."
            )
        else:
            seconds = eventdate.measure_eventdate_durationinseconds(event_date)
            if not isinstance(seconds.result, int):
                cannot_interpret = True
            elif seconds.result > _DAY_SECONDS or start != end:
                problems.append("dwc:eventDate spans more than one day, but dwc:day has a value.")
            elif _integer(day) != start.day:
                problems.append(f"dwc:day [{day}] does not match dwc:eventDate [{event_date}].")
    if not is_empty(start_day_of_year):
        if not day_or_finer:
            problems.append(
                "dwc:eventDate is coarser than a day, but dwc:startDayOfYear has a value."
            )
        elif _integer(start_day_of_year) != start.day_of_year:
            problems.append(
                f"dwc:startDayOfYear [{start_day_of_year}] does not match dwc:eventDate "
                f"[{event_date}]."
            )
    if not is_empty(end_day_of_year):
        if not day_or_finer:
            problems.append(
                "dwc:eventDate is coarser than a day, but dwc:endDayOfYear has a value."
            )
        elif _integer(end_day_of_year) != end.day_of_year:
            problems.append(
                f"dwc:endDayOfYear [{end_day_of_year}] does not match dwc:eventDate [{event_date}]."
            )

    if problems:
        return DQResponse(
            ResultState.RUN_HAS_RESULT, ComplianceValue.NOT_COMPLIANT, " ".join(problems)
        )
    if cannot_interpret:
        return DQResponse(_IPNM, None, "Unable to determine the duration of dwc:eventDate.")
    return DQResponse(
        ResultState.RUN_HAS_RESULT,
        ComplianceValue.COMPLIANT,
        "The event terms are consistent with dwc:eventDate.",
    )
