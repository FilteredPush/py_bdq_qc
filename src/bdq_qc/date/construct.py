"""The Amendments that construct dwc:eventDate and the event fields (Step 8).

Java reference: ``DwCEventDQ`` in event_date_qc
(``amendmentEventdateFromVerbatim``, ``amendmentEventDateFromYearMonthDay``,
``amendmentEventdateFromYearstartdayofyearenddayofyear``,
``amendmentEventFromEventdate``) and ``DateUtils.createEventDateFromParts``.
The Java quirks kept are listed in ``IMPLEMENTATION_PLAN.md`` (Step 8).
"""

import re
from typing import Annotated

from bdq_qc.date.civil import CivilDate
from bdq_qc.date.integers import is_day_in_range, is_month_in_range, parse_int32
from bdq_qc.date.interval import DateInterval, EventDateError
from bdq_qc.date.verbatim import State, extract_date_from_verbatim
from bdq_qc.ffdq import (
    ActedUpon,
    AmendmentValue,
    Consulted,
    DQResponse,
    ResultState,
    amendment,
    is_empty,
)

_VERSION = "https://rs.tdwg.org/bdqtest/terms/version/{guid}-{date}"
_IPNM = ResultState.INTERNAL_PREREQUISITES_NOT_MET
_ROMAN_MONTHS = {
    "I": 1,
    "II": 2,
    "III": 3,
    "IV": 4,
    "V": 5,
    "VI": 6,
    "VII": 7,
    "VIII": 8,
    "IX": 9,
    "X": 10,
    "XI": 11,
    "XII": 12,
}
_YEAR4 = re.compile(r"[0-9]{4}")
_ONE_OR_TWO_DIGITS = re.compile(r"[0-9]{1,2}")


def _parse(event_date: str | None) -> DateInterval | None:
    try:
        return DateInterval.parse(event_date)
    except EventDateError:
        return None


def _normalized(text: str) -> str | None:
    """``new LocalDateInterval(text).toString()``, None when it does not parse."""
    interval = _parse(text)
    return None if interval is None else interval.to_string(year_of_era=True)


@amendment(
    label="AMENDMENT_EVENTDATE_FROM_VERBATIM",
    guid="6d0a0c10-5e4a-4759-b448-88932f399812",
    version=_VERSION.format(guid="6d0a0c10-5e4a-4759-b448-88932f399812", date="2026-11-20"),
    specification="INTERNAL_PREREQUISITES_NOT_MET if dwc:eventDate is bdqval:NotEmpty or the "
    "value of dwc:verbatimEventDate is bdqval:Empty; FILLED_IN the value of dwc:eventDate if an "
    "unambiguous ISO 8601 date is interpreted from dwc:verbatimEventDate; otherwise NOT_AMENDED",
)
def amendment_eventdate_from_verbatim(
    event_date: Annotated[str | None, ActedUpon("dwc:eventDate")],
    verbatim_event_date: Annotated[str | None, Consulted("dwc:verbatimEventDate")],
) -> DQResponse[AmendmentValue]:
    if not is_empty(event_date):
        return DQResponse(_IPNM, None, "eventDate contains a value, not changing.")
    if is_empty(verbatim_event_date):
        return DQResponse(_IPNM, None, "verbatimEventDate does not contains a value.")
    assert verbatim_event_date is not None
    extracted = extract_date_from_verbatim(verbatim_event_date)
    if extracted.state in (State.DATE, State.RANGE) and extracted.result is not None:
        return DQResponse(
            ResultState.FILLED_IN,
            {"dwc:eventDate": extracted.result},
            f"Proposed value to fill in empty dwc:eventDate with value interpreted "
            f"[{extracted.result}] from dwc:verbatimEventDate [{verbatim_event_date}]",
        )
    if extracted.state is State.AMBIGUOUS:
        return DQResponse(
            ResultState.NOT_AMENDED,
            None,
            f"Supplied verbatimEventDate [{verbatim_event_date}] is ambiguous.",
        )
    if extracted.state is State.SUSPECT:
        return DQResponse(
            ResultState.NOT_AMENDED,
            None,
            f"Interpretation of verbatimEventDate [{verbatim_event_date}] is suspect.",
        )
    return DQResponse(_IPNM, None, f"Unable to extract a date from {verbatim_event_date}")


@amendment(
    label="AMENDMENT_EVENTDATE_FROM_YEARMONTHDAY",
    guid="3892f432-ddd0-4a0a-b713-f2e2ecbd879d",
    version=_VERSION.format(guid="3892f432-ddd0-4a0a-b713-f2e2ecbd879d", date="2026-11-21"),
    specification="INTERNAL_PREREQUISITES_NOT_MET if dwc:eventDate is not EMPTY or dwc:year is "
    "EMPTY or is not interpretable as an integer; FILLED_IN the value of dwc:eventDate if an "
    "ISO 8601 date was interpreted from the values in dwc:year, dwc:month and dwc:day; "
    "otherwise NOT_AMENDED",
)
def amendment_eventdate_from_yearmonthday(
    event_date: Annotated[str | None, ActedUpon("dwc:eventDate")],
    year: Annotated[str | None, Consulted("dwc:year")],
    month: Annotated[str | None, Consulted("dwc:month")],
    day: Annotated[str | None, Consulted("dwc:day")],
) -> DQResponse[AmendmentValue]:
    if is_empty(year):
        return DQResponse(_IPNM, None, "No value for dwc:year was provided.")
    if not is_empty(event_date):
        return DQResponse(_IPNM, None, "A value exists in dwc:eventDate, amendment not attempted.")
    assert year is not None
    try:
        parse_int32(year)
    except ValueError:
        return DQResponse(_IPNM, None, f"Value provided for year [{year}] is not a number.")
    month_text = _month_text(month)
    has_month = month_text is not None
    has_day = False
    if not is_empty(day):
        assert day is not None
        try:
            has_day = is_day_in_range(parse_int32(day))
        except ValueError:
            has_day = False
    if has_month and has_day:
        constructed = _from_parts(year, month_text, day or "")
    elif has_month:
        constructed = _from_parts(year, month_text, "")
    else:
        constructed = _from_parts(year, "", "")
    if constructed is None or _parse(constructed) is None:
        return DQResponse(
            ResultState.NOT_AMENDED,
            None,
            f"Unable to construct an unambiguous ISO date from year [{year}], "
            f"month [{month}] and day [{day}].",
        )
    return DQResponse(
        ResultState.FILLED_IN,
        {"dwc:eventDate": constructed},
        f"Proposed value to fill in empty dwc:eventDate [{constructed}] from the provided "
        "values of dwc:year, dwc:month, and dwc:day.",
    )


def _month_text(month: str | None) -> str | None:
    """The month as the text ``createEventDateFromParts`` gets, None when unusable."""
    if is_empty(month):
        return None
    assert month is not None
    if re.fullmatch(r"[XIVxiv]+", month):
        number = _ROMAN_MONTHS.get(month.upper())
        return None if number is None else str(number)
    try:
        number = parse_int32(month)
    except ValueError:
        return None
    return month if is_month_in_range(number) else None


def _from_parts(year: str, month: str | None, day: str) -> str | None:
    """``DateUtils.createEventDateFromParts("", "", "", year, month, day)``."""
    result = None
    if _YEAR4.fullmatch(year) and not month and not day:
        result = year
    if _YEAR4.fullmatch(year) and month and _ONE_OR_TWO_DIGITS.fullmatch(month) and not day:
        result = f"{int(year):04d}-{int(month):02d}"
    if (
        _YEAR4.fullmatch(year)
        and month
        and _ONE_OR_TWO_DIGITS.fullmatch(month)
        and _ONE_OR_TWO_DIGITS.fullmatch(day)
    ):
        result = f"{int(year):04d}-{int(month):02d}-{int(day):02d}"
    return None if not result else _normalized(result)


@amendment(
    label="AMENDMENT_EVENTDATE_FROM_YEARSTARTDAYOFYEARENDDAYOFYEAR",
    guid="eb0a44fa-241c-4d64-98df-ad4aa837307b",
    version=_VERSION.format(guid="eb0a44fa-241c-4d64-98df-ad4aa837307b", date="2026-11-21"),
    specification="INTERNAL_PREREQUISITES_NOT_MET if dwc:eventDate is bdqval:NotEmpty or any of "
    "dwc:year, dwc:startDayOfYear, or dwc:endDayOfYear are bdqval:Empty; FILLED_IN the value of "
    "dwc:eventDate from values in dwc:year, dwc:startDayOfYear and dwc:endDayOfYear if the "
    "values in each are independently interpretable and if the value of dwc:startDayOfYear is "
    "less than the value of dwc:endDayOfYear; otherwise NOT_AMENDED",
)
def amendment_eventdate_from_yearstartdayofyearenddayofyear(
    event_date: Annotated[str | None, ActedUpon("dwc:eventDate")],
    year: Annotated[str | None, Consulted("dwc:year")],
    start_day_of_year: Annotated[str | None, Consulted("dwc:startDayOfYear")],
    end_day_of_year: Annotated[str | None, Consulted("dwc:endDayOfYear")],
) -> DQResponse[AmendmentValue]:
    if is_empty(year) or is_empty(start_day_of_year) or is_empty(end_day_of_year):
        return DQResponse(
            _IPNM, None, "One of year, startDayOfYear, or endDayOfYear was not provided."
        )
    if not is_empty(event_date):
        return DQResponse(_IPNM, None, "A value exists in dwc:eventDate, amendment not attempted.")
    assert year is not None and start_day_of_year is not None and end_day_of_year is not None
    try:
        year_number = parse_int32(year)
        start = parse_int32(start_day_of_year)
        end = parse_int32(end_day_of_year)
    except ValueError:
        return DQResponse(
            _IPNM,
            None,
            f"One of startDayOfYear [{start_day_of_year}], year [{year}], or endDayOfYear "
            f"[{end_day_of_year}] is not a number.",
        )
    for value, text, term in (
        (start, start_day_of_year, "startDayOfYear"),
        (end, end_day_of_year, "endDayOfYear"),
    ):
        if not 1 <= value <= 366:
            return DQResponse(
                _IPNM, None, f"{term} [{text}] is out of range for possible days of the year."
            )
    constructed = _year_day_range(year_number, start, end)
    if constructed is None:
        return DQResponse(
            ResultState.NOT_AMENDED,
            None,
            f"Unable to construct a valid ISO date from startDayOfYear [{start_day_of_year}], "
            f"year [{year}], and endDayOfYear [{end_day_of_year}].",
        )
    return DQResponse(
        ResultState.FILLED_IN,
        {"dwc:eventDate": constructed},
        f"FILLED IN EMPTY dwc:eventDate from startDayOfYear [{start_day_of_year}], "
        f"year [{year}], and endDayOfYear [{end_day_of_year}].",
    )


def _year_day_range(year: int, start: int, end: int) -> str | None:
    """``createEventDateFromParts("", start, end, year, "", "")``: ``yyyy-DDD/yyyy-DDD``."""
    text = f"{year:04d}-{start:03d}/{year:04d}-{end:03d}"
    return _normalized(text)


@amendment(
    label="AMENDMENT_EVENT_FROM_EVENTDATE",
    guid="710fe118-17e1-440f-b428-88ba3f547d6d",
    version=_VERSION.format(guid="710fe118-17e1-440f-b428-88ba3f547d6d", date="2026-11-21"),
    specification="INTERNAL_PREREQUISITES_NOT_MET if dwc:eventDate is bdqval:Empty or contains "
    "an invalid value according to ISO 8601; FILLED_IN if any of (1) dwc:day from dwc:eventDate "
    "if dwc:day is bdqval:Empty and dwc:eventDate has a precision of a day or finer and is "
    "within a single day, (2) dwc:month from dwc:eventDate if dwc:month is bdqval:Empty and "
    "dwc:eventDate has a precision of a single month or finer and is within a single month, "
    "(3) dwc:year from dwc:eventDate if dwc:year is bdqval:Empty and dwc:eventDate has a "
    "precision of a single year or finer and is within a single year, (4) dwc:startDayOfYear "
    "and dwc:endDayOfYear if they are bdqval:Empty and dwc:eventDate has a precision of a day "
    "or better; otherwise NOT_AMENDED.",
)
def amendment_event_from_eventdate(
    event_date: Annotated[str | None, Consulted("dwc:eventDate")],
    year: Annotated[str | None, ActedUpon("dwc:year")],
    month: Annotated[str | None, ActedUpon("dwc:month")],
    day: Annotated[str | None, ActedUpon("dwc:day")],
    start_day_of_year: Annotated[str | None, ActedUpon("dwc:startDayOfYear")],
    end_day_of_year: Annotated[str | None, ActedUpon("dwc:endDayOfYear")],
) -> DQResponse[AmendmentValue]:
    if is_empty(event_date):
        return DQResponse(
            _IPNM, None, "No value for dwc:eventDate was provided, no data to fill in from."
        )
    assert event_date is not None
    interval = _parse(event_date)
    if interval is None:
        return DQResponse(
            _IPNM,
            None,
            f"Provided value for dwc:eventDate [{event_date}] could not be interpreted.",
        )
    values: dict[str, str] = {}
    spans_years = interval.start.year != interval.end.year
    if not spans_years:
        single_day = interval.is_single_day
        if is_empty(day) and single_day:
            values["dwc:day"] = str(interval.start.day)
        if is_empty(month) and (
            single_day
            or (interval.start.month == interval.end.month and interval.duration_days <= 31)
        ):
            values["dwc:month"] = str(interval.start.month)
        if is_empty(year) and (single_day or _within_a_year(interval)):
            values["dwc:year"] = str(interval.start.year)
    if _has_resolution_day_or_finer(event_date):
        if is_empty(start_day_of_year):
            values["dwc:startDayOfYear"] = str(interval.start.day_of_year)
        if is_empty(end_day_of_year):
            values["dwc:endDayOfYear"] = str(interval.end.day_of_year)
    if not values:
        return DQResponse(
            ResultState.NOT_AMENDED,
            None,
            "No changes proposed, all candidate fields to fill in contain values.",
        )
    return DQResponse(
        ResultState.FILLED_IN,
        values,
        f"Filled in {', '.join(values)} from dwc:eventDate [{event_date}].",
    )


def _within_a_year(interval: DateInterval) -> bool:
    """Java ``specificToYearScale``: 365 days, 366 when the range includes a leap day."""
    allowed = 366 if _includes_leap_day(interval) else 365
    return interval.duration_days <= allowed


def _includes_leap_day(interval: DateInterval) -> bool:
    """Java ``includesLeapDay``; it builds ``<year>-02-29``, so years 0 to 999 never match."""
    for year in range(interval.start.year, interval.end.year + 1):
        if 0 <= year < 1000:
            continue
        leap_day = CivilDate(year, 2, 29) if _is_leap(year) else None
        if leap_day is not None and interval.start <= leap_day <= interval.end:
            return True
    return False


def _is_leap(year: int) -> bool:
    return year % 4 == 0 and (year % 100 != 0 or year % 400 == 0)


_DAY_FORMS = (
    re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}"),
    re.compile(r"[0-9]{4}-[0-9]{3}"),
)


def _has_resolution_day_or_finer(event_date: str) -> bool:
    """Java ``hasResolutionDayOrFiner``: every ``/`` part is a day, finer or a day of year."""
    if "/" in event_date:
        bits = event_date.split("/")
        while bits and bits[-1] == "":
            bits.pop()
        return all(_has_resolution_day_or_finer(bit) for bit in bits)
    if "T" in event_date:
        event_date = re.sub(r"T.*$", "", event_date).strip("".join(map(chr, range(0x21))))
    return any(form.fullmatch(event_date) for form in _DAY_FORMS)
