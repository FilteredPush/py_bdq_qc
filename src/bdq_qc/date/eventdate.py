# ruff: noqa: SIM102
"""The eventDate Validations, Amendment and Measure (Step 7).

Java reference: ``DwCEventDQ`` in event_date_qc (``validationEventdateStandard``,
``validationEventdateInrange``, ``amendmentEventdateStandardized``,
``measureEventdateDurationinseconds``). A value is valid when
:class:`DateInterval` reads it (day granularity, ``start <= end``).

The duration counts wall-clock seconds between the first and last instant
written in the value: time zones are ignored, as in Java, and leap seconds are
never counted (a seconds value of 60 is not a valid time). See
``IMPLEMENTATION_PLAN.md`` (Step 7) for the discrepancies.
"""

import re
from fractions import Fraction
from typing import Annotated

from bdq_qc.date import temporal
from bdq_qc.date.civil import CivilDate
from bdq_qc.date.interval import DateInterval, EventDateError
from bdq_qc.date.verbatim import State, extract_date_from_verbatim
from bdq_qc.ffdq import (
    ActedUpon,
    AmendmentValue,
    ComplianceValue,
    DQResponse,
    MeasureValue,
    Parameter,
    ResultState,
    amendment,
    is_empty,
    measure,
    validation,
)

_VERSION = "https://rs.tdwg.org/bdqtest/terms/version/{guid}-{date}"
_IPNM = ResultState.INTERNAL_PREREQUISITES_NOT_MET

_DEFAULT_EARLIEST = "1582-11-15"
_DAY_SECONDS = 86400


def _parse(event_date: str | None) -> DateInterval | None:
    try:
        return DateInterval.parse(event_date)
    except EventDateError:
        return None


@validation(
    label="VALIDATION_EVENTDATE_STANDARD",
    guid="4f2bf8fd-fc5c-493f-a44c-e7b16153c803",
    version=_VERSION.format(guid="4f2bf8fd-fc5c-493f-a44c-e7b16153c803", date="2026-11-20"),
    specification="INTERNAL_PREREQUISITES_NOT_MET if dwc:eventDate is bdqval:Empty; COMPLIANT if "
    "the value of dwc:eventDate is a valid ISO 8601 date; otherwise NOT_COMPLIANT",
)
def validation_eventdate_standard(
    event_date: Annotated[str | None, ActedUpon("dwc:eventDate")],
) -> DQResponse[ComplianceValue]:
    if is_empty(event_date):
        return DQResponse(_IPNM, None, "No value provided for dwc:eventDate.")
    if _parse(event_date) is None:
        return DQResponse(
            ResultState.RUN_HAS_RESULT,
            ComplianceValue.NOT_COMPLIANT,
            "dwc:eventDate is not a valid ISO 8601 date.",
        )
    return DQResponse(
        ResultState.RUN_HAS_RESULT,
        ComplianceValue.COMPLIANT,
        "dwc:eventDate is a valid ISO 8601 date.",
    )


@validation(
    label="VALIDATION_EVENTDATE_INRANGE",
    guid="3cff4dc4-72e9-4abe-9bf3-8a30f1618432",
    version=_VERSION.format(guid="3cff4dc4-72e9-4abe-9bf3-8a30f1618432", date="2026-11-21"),
    specification="INTERNAL_PREREQUISITES_NOT_MET if dwc:eventDate is bdqval:Empty or if the "
    "value of dwc:eventDate is not a valid ISO 8601 date; COMPLIANT if the range of "
    "dwc:eventDate is entirely within the range bdqval:earliestValidDate to "
    "bdqval:latestValidDate, inclusive, otherwise NOT_COMPLIANT",
)
def validation_eventdate_inrange(
    event_date: Annotated[str | None, ActedUpon("dwc:eventDate")],
    earliest_valid_date: Annotated[
        str | None, Parameter("bdqval:earliestValidDate")
    ] = _DEFAULT_EARLIEST,
    latest_valid_date: Annotated[
        str | None, Parameter("bdqval:latestValidDate")
    ] = "{current year}",
) -> DQResponse[ComplianceValue]:
    if is_empty(event_date):
        return DQResponse(_IPNM, None, "No value provided for dwc:eventDate.")
    interval = _parse(event_date)
    if interval is None:
        return DQResponse(_IPNM, None, "dwc:eventDate is not a valid ISO 8601 date.")
    earliest = _DEFAULT_EARLIEST if is_empty(earliest_valid_date) else earliest_valid_date
    latest = (
        f"{temporal._current_year():04d}-12-31"
        if is_empty(latest_valid_date) or latest_valid_date == "{current year}"
        else latest_valid_date
    )
    bounds = _parse(f"{earliest}/{latest}")
    if bounds is None:
        return DQResponse(
            _IPNM,
            None,
            f"The range {earliest} to {latest} from bdqval:earliestValidDate and "
            "bdqval:latestValidDate is not a valid ISO 8601 date range.",
        )
    inside = bounds.contains(interval)
    return DQResponse(
        ResultState.RUN_HAS_RESULT,
        ComplianceValue.COMPLIANT if inside else ComplianceValue.NOT_COMPLIANT,
        f"dwc:eventDate is {'' if inside else 'not '}within {earliest} to {latest}.",
    )


@amendment(
    label="AMENDMENT_EVENTDATE_STANDARDIZED",
    guid="718dfc3c-cb52-4fca-b8e2-0e722f375da7",
    version=_VERSION.format(guid="718dfc3c-cb52-4fca-b8e2-0e722f375da7", date="2026-11-20"),
    specification="INTERNAL_PREREQUISITES_NOT_MET if dwc:eventDate is bdqval:Empty; AMENDED if "
    "the value of dwc:eventDate is not a properly formatted ISO 8601 date but is unambiguous, "
    "and altered to be a valid ISO 8601 date; otherwise NOT_AMENDED",
)
def amendment_eventdate_standardized(
    event_date: Annotated[str | None, ActedUpon("dwc:eventDate")],
) -> DQResponse[AmendmentValue]:
    if is_empty(event_date):
        return DQResponse(_IPNM, None, "No value provided for dwc:eventDate.")
    if _parse(event_date) is not None:
        return DQResponse(
            ResultState.NOT_AMENDED, None, "dwc:eventDate is already a valid ISO 8601 date."
        )
    extracted = extract_date_from_verbatim(event_date)
    if extracted.state in (State.DATE, State.RANGE) and extracted.result is not None:
        if _parse(extracted.result) is not None:
            return DQResponse(
                ResultState.AMENDED,
                {"dwc:eventDate": extracted.result},
                f"Interpreted dwc:eventDate [{event_date}] as [{extracted.result}].",
            )
    return DQResponse(
        ResultState.NOT_AMENDED,
        None,
        "dwc:eventDate could not be unambiguously interpreted as an ISO 8601 date.",
    )


_TIME = re.compile(
    r"(?P<h>[0-9]{2})(?::(?P<m>[0-9]{2})(?::(?P<s>[0-9]{2})(?:\.(?P<f>[0-9]{1,9}))?)?)?"
    r"(?:[.,](?P<fr>[0-9]+))?(?:Z|[+-][0-9].*)?"
)
_DATE_PART = re.compile(r"(?P<y>-?[0-9]{4,10}|\+[0-9]{5,10})-(?P<m>[0-9]{2})-(?P<d>[0-9]{2})")


def _instant(bit: str) -> Fraction | None:
    """Wall-clock seconds from the epoch day of an ``yyyy-MM-ddThh...`` value, or None."""
    date_text, separator, time_text = bit.partition("T")
    date_match = _DATE_PART.fullmatch(date_text)
    time_match = _TIME.fullmatch(time_text)
    if not separator or date_match is None or time_match is None:
        return None
    date = CivilDate(int(date_match["y"]), int(date_match["m"]), int(date_match["d"]))
    seconds = Fraction(int(time_match["h"]) * 3600)
    if time_match["m"] is not None:
        seconds += int(time_match["m"]) * 60
    if time_match["s"] is not None:
        seconds += int(time_match["s"])
    if time_match["f"] is not None:
        seconds += Fraction(int(time_match["f"]), 10 ** len(time_match["f"]))
    if time_match["fr"] is not None:
        scale = 3600 if time_match["m"] is None else 60
        seconds += Fraction(int(time_match["fr"]), 10 ** len(time_match["fr"])) * scale
    return date.to_ordinal() * _DAY_SECONDS + seconds


@measure(
    label="MEASURE_EVENTDATE_DURATIONINSECONDS",
    guid="56b6c695-adf1-418e-95d2-da04cad7be53",
    version=_VERSION.format(guid="56b6c695-adf1-418e-95d2-da04cad7be53", date="2026-11-24"),
    specification="INTERNAL_PREREQUISITES_NOT_MET if dwc:eventDate is bdqval:Empty or if the "
    "value of dwc:eventDate is not a valid ISO 8601 date; otherwise RUN_HAS_RESULT with the "
    "result being the duration (sensu ISO 8601) expressed in the dwc:eventDate, in seconds.",
)
def measure_eventdate_durationinseconds(
    event_date: Annotated[str | None, ActedUpon("dwc:eventDate")],
) -> DQResponse[MeasureValue]:
    if is_empty(event_date):
        return DQResponse(_IPNM, None, "No value provided for dwc:eventDate.")
    interval = _parse(event_date)
    if interval is None:
        return DQResponse(_IPNM, None, "dwc:eventDate is not a valid ISO 8601 date.")
    assert event_date is not None
    if "T" not in event_date:
        seconds = interval.duration_days * _DAY_SECONDS
        return DQResponse(
            ResultState.RUN_HAS_RESULT,
            seconds,
            f"The duration of dwc:eventDate is {seconds} seconds.",
        )
    instants = [_instant(bit) for bit in event_date.split("/")]
    if any(instant is None for instant in instants):
        return DQResponse(_IPNM, None, "dwc:eventDate mixes dates with and without a time of day.")
    first, last = instants[0], instants[-1]
    assert first is not None and last is not None
    if last < first:
        return DQResponse(_IPNM, None, "The end of dwc:eventDate is before its start.")
    seconds = int(last - first)
    return DQResponse(
        ResultState.RUN_HAS_RESULT, seconds, f"The duration of dwc:eventDate is {seconds} seconds."
    )
