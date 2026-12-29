"""The TIME Validations on single terms and day-of-year values (Step 5).

Day, month and year values are read with the strict 32-bit integer of
:mod:`bdq_qc.date.integers`; the event date with :class:`DateInterval`. The
Java implementation is ``DwCEventDQ`` in event_date_qc. See
``IMPLEMENTATION_PLAN.md`` (Step 5) for the discrepancies.
"""

from collections.abc import Callable
from datetime import date
from typing import Annotated

from bdq_qc.date.civil import is_leap_year
from bdq_qc.date.integers import is_day_in_range, is_month_in_range, parse_int32
from bdq_qc.date.interval import DateInterval, EventDateError
from bdq_qc.ffdq import (
    ActedUpon,
    ComplianceValue,
    Consulted,
    DQResponse,
    Parameter,
    ResultState,
    is_empty,
    validation,
)

_VERSION = "https://rs.tdwg.org/bdqtest/terms/version/{guid}-{date}"

_COMPLIANT = ComplianceValue.COMPLIANT
_NOT_COMPLIANT = ComplianceValue.NOT_COMPLIANT

_clock: Callable[[], date] = date.today


def _result(compliant: bool, comment: str) -> DQResponse[ComplianceValue]:
    return DQResponse(
        ResultState.RUN_HAS_RESULT, _COMPLIANT if compliant else _NOT_COMPLIANT, comment
    )


def _prerequisites(comment: str) -> DQResponse[ComplianceValue]:
    return DQResponse(ResultState.INTERNAL_PREREQUISITES_NOT_MET, None, comment)


def _not_empty(value: str | None, term: str) -> DQResponse[ComplianceValue]:
    if is_empty(value):
        return _result(False, f"No value provided for {term}.")
    return _result(True, f"Some value provided for {term}.")


def _int_or_none(value: str | None) -> int | None:
    try:
        return parse_int32(value)
    except ValueError:
        return None


@validation(
    label="VALIDATION_EVENTDATE_NOTEMPTY",
    guid="f51e15a6-a67d-4729-9c28-3766299d2985",
    version=_VERSION.format(guid="f51e15a6-a67d-4729-9c28-3766299d2985", date="2026-11-21"),
    specification="COMPLIANT if dwc:eventDate is bdqval:NotEmpty; otherwise NOT_COMPLIANT",
)
def validation_eventdate_notempty(
    event_date: Annotated[str | None, ActedUpon("dwc:eventDate")],
) -> DQResponse[ComplianceValue]:
    return _not_empty(event_date, "dwc:eventDate")


@validation(
    label="VALIDATION_YEAR_NOTEMPTY",
    guid="c09ecbf9-34e3-4f3e-b74a-8796af15e59f",
    version=_VERSION.format(guid="c09ecbf9-34e3-4f3e-b74a-8796af15e59f", date="2026-11-20"),
    specification="COMPLIANT if dwc:year is bdqval:NotEmpty; otherwise NOT_COMPLIANT",
)
def validation_year_notempty(
    year: Annotated[str | None, ActedUpon("dwc:year")],
) -> DQResponse[ComplianceValue]:
    return _not_empty(year, "dwc:year")


@validation(
    label="VALIDATION_EVENTTEMPORAL_NOTEMPTY",
    guid="41267642-60ff-4116-90eb-499fee2cd83f",
    version=_VERSION.format(guid="41267642-60ff-4116-90eb-499fee2cd83f", date="2026-11-20"),
    specification="COMPLIANT if any of dwc:eventDate, dwc:year, dwc:month, dwc:day, "
    "dwc:startDayOfYear, dwc:endDayOfYear, dwc:verbatimEventDate are bdqval:NotEmpty; "
    "otherwise NOT_COMPLIANT.",
)
def validation_eventtemporal_notempty(
    event_date: Annotated[str | None, ActedUpon("dwc:eventDate")],
    year: Annotated[str | None, ActedUpon("dwc:year")],
    month: Annotated[str | None, ActedUpon("dwc:month")],
    day: Annotated[str | None, ActedUpon("dwc:day")],
    start_day_of_year: Annotated[str | None, ActedUpon("dwc:startDayOfYear")],
    end_day_of_year: Annotated[str | None, ActedUpon("dwc:endDayOfYear")],
    verbatim_event_date: Annotated[str | None, ActedUpon("dwc:verbatimEventDate")],
) -> DQResponse[ComplianceValue]:
    values = (
        event_date,
        year,
        month,
        day,
        start_day_of_year,
        end_day_of_year,
        verbatim_event_date,
    )
    if any(not is_empty(value) for value in values):
        return _result(True, "Some value provided for the temporal terms.")
    return _result(False, "No value provided for any of the temporal terms.")


@validation(
    label="VALIDATION_DAY_STANDARD",
    guid="47ff73ba-0028-4f79-9ce1-ee7008d66498",
    version=_VERSION.format(guid="47ff73ba-0028-4f79-9ce1-ee7008d66498", date="2026-11-20"),
    specification="INTERNAL_PREREQUISITES_NOT_MET if dwc:day is bdqval:Empty; COMPLIANT if the "
    "value of the field dwc:day is an integer between 1 and 31 inclusive; otherwise "
    "NOT_COMPLIANT.",
)
def validation_day_standard(
    day: Annotated[str | None, ActedUpon("dwc:day")],
) -> DQResponse[ComplianceValue]:
    if is_empty(day):
        return _prerequisites("No value provided for dwc:day.")
    number = _int_or_none(day)
    ok = number is not None and is_day_in_range(number)
    return _result(
        ok,
        "dwc:day is an integer from 1 to 31." if ok else "dwc:day is not an integer from 1 to 31.",
    )


@validation(
    label="VALIDATION_MONTH_STANDARD",
    guid="01c6dafa-0886-4b7e-9881-2c3018c98bdc",
    version=_VERSION.format(guid="01c6dafa-0886-4b7e-9881-2c3018c98bdc", date="2026-11-20"),
    specification="INTERNAL_PREREQUISITES_NOT_MET if dwc:month is bdqval:Empty; COMPLIANT if "
    "the value of dwc:month is interpretable as an integer between 1 and 12 inclusive; "
    "otherwise NOT_COMPLIANT",
)
def validation_month_standard(
    month: Annotated[str | None, ActedUpon("dwc:month")],
) -> DQResponse[ComplianceValue]:
    if is_empty(month):
        return _prerequisites("No value provided for dwc:month.")
    number = _int_or_none(month)
    ok = number is not None and is_month_in_range(number)
    return _result(
        ok,
        "dwc:month is an integer from 1 to 12."
        if ok
        else "dwc:month is not an integer from 1 to 12.",
    )


_THIRTY_DAY_MONTHS = frozenset({4, 6, 9, 11})


@validation(
    label="VALIDATION_DAY_INRANGE",
    guid="8d787cb5-73e2-4c39-9cd1-67c7361dc02e",
    version=_VERSION.format(guid="8d787cb5-73e2-4c39-9cd1-67c7361dc02e", date="2026-11-20"),
    specification="INTERNAL_PREREQUISITES_NOT_MET if (1) dwc:day is bdqval:Empty, or (2) "
    "dwc:day is not interpretable as an integer, or (3) dwc:day is interpretable as an "
    "integer between 29 and 31 inclusive and dwc:month is not interpretable as an integer "
    "between 1 and 12, or (4) dwc:month is interpretable as the integer 2 and dwc:day is "
    "interpretable as the integer 29 and dwc:year is not interpretable as a valid ISO 8601 "
    "year; COMPLIANT if (1) the value of dwc:day is interpretable as an integer between 1 "
    "and 28 inclusive, or (2) dwc:day is interpretable as an integer between 29 and 30 and "
    "dwc:month is interpretable as an integer in the set (4,6,9,11), or (3) dwc:day is "
    "interpretable as an integer between 29 and 31 and dwc:month is interpretable as an "
    "integer in the set (1,3,5,7,8,10,12), or (4) dwc:day is interpretable as the integer "
    "29 and dwc:month is interpretable as the integer 2 and dwc:year is interpretable as is "
    "a valid leap year (evenly divisible by 400 or (evenly divisible by 4 but not evenly "
    "divisible by 100)); otherwise NOT_COMPLIANT.",
)
def validation_day_inrange(
    day: Annotated[str | None, ActedUpon("dwc:day")],
    month: Annotated[str | None, ActedUpon("dwc:month")],
    year: Annotated[str | None, ActedUpon("dwc:year")],
) -> DQResponse[ComplianceValue]:
    if is_empty(day):
        return _prerequisites("No value provided for dwc:day.")
    day_number = _int_or_none(day)
    if day_number is None:
        return _prerequisites("dwc:day is not interpretable as an integer.")
    if 1 <= day_number <= 28:
        return _result(True, "dwc:day is in range for any month.")
    if not 29 <= day_number <= 31:
        return _result(False, "dwc:day is not an integer from 1 to 31.")
    month_number = _int_or_none(month)
    if month_number is None or not is_month_in_range(month_number):
        return _prerequisites("dwc:month is not interpretable as an integer from 1 to 12.")
    if month_number == 2:
        if day_number > 29:
            return _result(False, "February has at most 29 days.")
        year_number = _int_or_none(year)
        if year_number is None:
            return _prerequisites("dwc:year is not interpretable as an integer.")
        leap = is_leap_year(year_number)
        return _result(
            leap, "29 February in a leap year." if leap else "29 February in a non-leap year."
        )
    if month_number in _THIRTY_DAY_MONTHS:
        ok = day_number <= 30
        return _result(
            ok,
            "dwc:day is possible in the month." if ok else "dwc:day is not possible in the month.",
        )
    return _result(True, "dwc:day is possible in the month.")


def _current_year() -> int:
    return _clock().year


@validation(
    label="VALIDATION_YEAR_INRANGE",
    guid="ad0c8855-de69-4843-a80c-a5387d20fbc8",
    version=_VERSION.format(guid="ad0c8855-de69-4843-a80c-a5387d20fbc8", date="2026-11-20"),
    specification="INTERNAL_PREREQUISITES_NOT_MET if dwc:year is bdqval:Empty or cannot be "
    "interpreted as an integer; COMPLIANT if the value of dwc:year is within the range "
    "bdqval:earliestValidDate to bdqval:latestValidDate inclusive; otherwise NOT_COMPLIANT",
)
def validation_year_inrange(
    year: Annotated[str | None, ActedUpon("dwc:year")],
    earliest_valid_date: Annotated[str | None, Parameter("bdqval:earliestValidDate")] = "1582",
    latest_valid_date: Annotated[
        str | None, Parameter("bdqval:latestValidDate")
    ] = "{current year}",
) -> DQResponse[ComplianceValue]:
    if is_empty(year):
        return _prerequisites("No value provided for dwc:year.")
    year_number = _int_or_none(year)
    if year_number is None:
        return _prerequisites("dwc:year is not interpretable as an integer.")
    lower = _int_or_none(earliest_valid_date if earliest_valid_date is not None else "1582")
    if lower is None:
        return _prerequisites("bdqval:earliestValidDate is not interpretable as an integer.")
    if latest_valid_date is None or latest_valid_date == "{current year}":
        upper: int | None = _current_year()
    else:
        upper = _int_or_none(latest_valid_date)
    if upper is None:
        return _prerequisites("bdqval:latestValidDate is not interpretable as an integer.")
    ok = lower <= year_number <= upper
    return _result(
        ok,
        f"dwc:year is within {lower} to {upper}."
        if ok
        else f"dwc:year is not within {lower} to {upper}.",
    )


def _day_of_year_in_range(
    value: str | None, event_date: str | None, term: str, use_end: bool
) -> DQResponse[ComplianceValue]:
    if is_empty(value):
        return _prerequisites(f"No value provided for {term}.")
    number = _int_or_none(value)
    if number is None or not 1 <= number <= 366:
        return _result(False, f"{term} is not an integer from 1 to 366.")
    if number < 366:
        return _result(True, f"{term} is an integer from 1 to 365.")
    if is_empty(event_date):
        return _prerequisites(f"{term} is 366 and no value was provided for dwc:eventDate.")
    try:
        interval = DateInterval.parse(event_date)
    except EventDateError:
        return _prerequisites(f"{term} is 366 and dwc:eventDate cannot be interpreted.")
    day = interval.end if use_end else interval.start
    leap = is_leap_year(day.year)
    return _result(
        leap,
        f"{term} is 366 and the year {day.year} is a leap year."
        if leap
        else f"{term} is 366 and the year {day.year} is not a leap year.",
    )


@validation(
    label="VALIDATION_STARTDAYOFYEAR_INRANGE",
    guid="85803c7e-2a5a-42e1-b8d3-299a44cafc46",
    version=_VERSION.format(guid="85803c7e-2a5a-42e1-b8d3-299a44cafc46", date="2026-11-21"),
    specification="INTERNAL_PREREQUISITES_NOT_MET if dwc:startDayOfYear is bdqval:Empty or if "
    "the value of dwc:startDayOfYear is equal to 366 and (dwc:eventDate is bdqval:Empty or "
    "the value of dwc:eventDate cannot be interpreted to find single year or a start year in "
    "a range); COMPLIANT if the value of dwc:startDayOfYear is an integer between 1 and 365, "
    "inclusive, or if the value of dwc:startDayOfYear is 366 and the start year interpreted "
    "from dwc:eventDate is a leap year; otherwise NOT_COMPLIANT",
)
def validation_startdayofyear_inrange(
    start_day_of_year: Annotated[str | None, ActedUpon("dwc:startDayOfYear")],
    event_date: Annotated[str | None, Consulted("dwc:eventDate")],
) -> DQResponse[ComplianceValue]:
    return _day_of_year_in_range(start_day_of_year, event_date, "dwc:startDayOfYear", False)


@validation(
    label="VALIDATION_ENDDAYOFYEAR_INRANGE",
    guid="9a39d88c-7eee-46df-b32a-c109f9f81fb8",
    version=_VERSION.format(guid="9a39d88c-7eee-46df-b32a-c109f9f81fb8", date="2026-11-21"),
    specification="INTERNAL_PREREQUISITES_NOT_MET if dwc:endDayOfYear is bdqval:Empty or if "
    "the value of dwc:endDayOfYear is equal to 366 and (dwc:eventDate is bdqval:Empty or the "
    "value of dwc:eventDate cannot be interpreted to find a single year or an end year in a "
    "range); COMPLIANT if the value of dwc:endDayOfYear is an integer between 1 and 365 "
    "inclusive, or if the value of dwc:endDayOfYear is 366 and the end year interpreted from "
    "dwc:eventDate is a leap year; otherwise NOT_COMPLIANT",
)
def validation_enddayofyear_inrange(
    end_day_of_year: Annotated[str | None, ActedUpon("dwc:endDayOfYear")],
    event_date: Annotated[str | None, Consulted("dwc:eventDate")],
) -> DQResponse[ComplianceValue]:
    return _day_of_year_in_range(end_day_of_year, event_date, "dwc:endDayOfYear", True)
