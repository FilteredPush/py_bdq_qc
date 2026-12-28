"""The day and month Amendments (Step 6).

Java reference: ``DwCEventDQ.amendmentDayStandardized`` and
``amendmentMonthStandardized`` in event_date_qc, with the ``DateUtils``
word tables. Values are read with the strict 32-bit integer of
:mod:`bdq_qc.date.integers`. A value that is already the canonical integer
text is NOT_AMENDED. Unlike Java, a proposed value outside the range the
specification requires (1 to 31, 1 to 12) is never AMENDED. See
``IMPLEMENTATION_PLAN.md`` (Step 6) for the discrepancies.
"""

import re
from typing import Annotated

from bdq_qc.date.integers import is_day_in_range, is_month_in_range, parse_int32
from bdq_qc.ffdq import (
    ActedUpon,
    AmendmentValue,
    DQResponse,
    ResultState,
    amendment,
    is_empty,
)

_VERSION = "https://rs.tdwg.org/bdqtest/terms/version/{guid}-{date}"

_JAVA_BLANK = "".join(chr(code) for code in range(0x21))

_DAY_WORDS = {
    "one": 1,
    "first": 1,
    "two": 2,
    "second": 2,
    "three": 3,
    "third": 3,
    "four": 4,
    "fourth": 4,
    "five": 5,
    "fifth": 5,
    "six": 6,
    "sixth": 6,
    "seven": 7,
    "seventh": 7,
    "eight": 8,
    "eighth": 8,
    "nine": 9,
    "ninth": 9,
    "ten": 10,
    "tenth": 10,
    "eleven": 11,
    "eleventh": 11,
    "twelve": 12,
    "twelfth": 12,
    "thirteen": 13,
    "thirteenth": 13,
    "fourteen": 14,
    "fourteenth": 14,
    "fifteen": 15,
    "fifteenth": 15,
    "sixteen": 16,
    "sixteenth": 16,
    "seventeen": 17,
    "seventeenth": 17,
    "eightteen": 18,
    "eighteenth": 18,
    "nineteen": 19,
    "ninteenth": 19,
    "twenty": 20,
    "twentyone": 21,
    "twentyfirst": 21,
    "twentytwo": 22,
    "twentysecond": 22,
    "twentythree": 23,
    "twentythird": 23,
    "twentyfour": 24,
    "twentyfourth": 24,
    "twentyfive": 25,
    "twentyfifth": 25,
    "twentysix": 26,
    "twentysixth": 26,
    "twentyseven": 27,
    "twentyseventh": 27,
    "twentyeight": 28,
    "twentyeighth": 28,
    "twentynine": 29,
    "twentyninth": 29,
    "thirty": 30,
    "thirtyeth": 30,
    "thirtyone": 31,
    "thirtyfirst": 31,
}

_ROMAN_MONTHS = {
    "I": "1",
    "II": "2",
    "III": "3",
    "IV": "4",
    "V": "5",
    "VI": "6",
    "VII": "7",
    "VIII": "8",
    "IX": "9",
    "X": "10",
    "XI": "11",
    "XII": "12",
}

_MONTH_WORDS = {
    "one": "1",
    "two": "2",
    "three": "3",
    "four": "4",
    "five": "5",
    "six": "6",
    "seven": "7",
    "eight": "8",
    "nine": "9",
    "ten": "10",
}

# Applied in this order, as in Java: the two-character forms come before 十.
_CJK_MONTHS = (
    ("月", ""),
    ("五", "5"),
    ("六", "6"),
    ("七", "7"),
    ("八", "8"),
    ("九", "9"),
    ("十一", "11"),
    ("十二", "12"),
    ("十", "10"),
    ("一", "1"),
    ("二", "2"),
    ("三", "3"),
    ("四", "4"),
)

_ORDINAL_WEEKDAY = re.compile(r"[0-9]{1,2}[stndrh]{2}\.? [A-Za-z]+")
_TRAILING_NON_DIGITS = re.compile(r"[^0-9]+\Z")
_NON_DIGITS = re.compile(r"[^0-9]")


def _int_or_none(value: str) -> int | None:
    try:
        return parse_int32(value)
    except ValueError:
        return None


def _not_amended(comment: str) -> DQResponse[AmendmentValue]:
    return DQResponse(ResultState.NOT_AMENDED, None, comment)


def _amended(term: str, number: int, value: str) -> DQResponse[AmendmentValue]:
    return DQResponse(
        ResultState.AMENDED,
        {term: str(number)},
        f"Interpreted provided value for {term} [{value}] as [{number}].",
    )


def standardize_day(day: str) -> int | None:
    """The day of the month 1 to 31 that a non-empty ``dwc:day`` unambiguously means.

    ``None`` when it means no such day.
    """
    word = day.strip(_JAVA_BLANK).lower().replace(" ", "")
    if word in _DAY_WORDS:
        number: int | None = _DAY_WORDS[word]
    else:
        number = _int_or_none(day)
        if number is None:
            trimmed = _TRAILING_NON_DIGITS.sub("", day)
            if trimmed != day and _ORDINAL_WEEKDAY.fullmatch(day):
                return None
            number = _int_or_none(trimmed)
    if number is None or not is_day_in_range(number):
        return None
    return number


def _interpret_month_text(value: str) -> str:
    # Java removes every period and comma, so "1.2" becomes 12; only trailing ones go here.
    cleaned = value.strip(_JAVA_BLANK).rstrip(".,")
    cleaned = _ROMAN_MONTHS.get(cleaned.upper(), cleaned)
    cleaned = _MONTH_WORDS.get(cleaned.lower(), cleaned)
    for old, new in _CJK_MONTHS:
        cleaned = cleaned.replace(old, new)
    return cleaned


def standardize_month(month: str) -> int | None:
    """The month 1 to 12 that a non-empty ``dwc:month`` unambiguously means.

    Integers, Roman numerals I to XII, English number words one to ten and
    Chinese numerals; ``None`` when it means no such month. Month names and
    abbreviations are not interpreted, as in Java.
    """
    number = _int_or_none(month)
    if number is None:
        number = _int_or_none(_interpret_month_text(month).strip(_JAVA_BLANK))
    if number is None or not is_month_in_range(number):
        return None
    return number


@amendment(
    label="AMENDMENT_DAY_STANDARDIZED",
    guid="b129fa4d-b25b-43f7-9645-5ed4d44b357b",
    version=_VERSION.format(guid="b129fa4d-b25b-43f7-9645-5ed4d44b357b", date="2026-11-20"),
    specification="INTERNAL_PREREQUISITES_NOT_MET if dwc:day is bdqval:Empty; AMENDED the "
    "value of dwc:day if the value is unambiguously interpreted as an integer between 1 and "
    "31 inclusive; otherwise NOT_AMENDED",
)
def amendment_day_standardized(
    day: Annotated[str | None, ActedUpon("dwc:day")],
) -> DQResponse[AmendmentValue]:
    if day is None or is_empty(day):
        return DQResponse(
            ResultState.INTERNAL_PREREQUISITES_NOT_MET, None, "No value for dwc:day was provided."
        )
    number = standardize_day(day)
    if number is None:
        return _not_amended(
            f"Unable to interpret the value provided for dwc:day [{day}] as a day of the month."
        )
    if str(number) == day:
        return _not_amended(f"Provided value for dwc:day [{day}] is an integer from 1 to 31.")
    return _amended("dwc:day", number, day)


@amendment(
    label="AMENDMENT_MONTH_STANDARDIZED",
    guid="2e371d57-1eb3-4fe3-8a61-dff43ced50cf",
    version=_VERSION.format(guid="2e371d57-1eb3-4fe3-8a61-dff43ced50cf", date="2026-11-20"),
    specification="INTERNAL_PREREQUISITES_NOT_MET if dwc:month is bdqval:Empty; AMENDED the "
    "value of dwc:month if it can be unambiguously interpreted as a month represented as an "
    "integer between 1 and 12 inclusive; otherwise NOT_AMENDED",
)
def amendment_month_standardized(
    month: Annotated[str | None, ActedUpon("dwc:month")],
) -> DQResponse[AmendmentValue]:
    if month is None or is_empty(month):
        return DQResponse(
            ResultState.INTERNAL_PREREQUISITES_NOT_MET,
            None,
            "No value for dwc:month was provided.",
        )
    number = standardize_month(month)
    if number is None:
        return _not_amended(
            f"Unable to interpret the value provided for dwc:month [{month}] as a month."
        )
    if str(number) == month:
        return _not_amended(f"Provided value for dwc:month [{month}] is an integer from 1 to 12.")
    return _amended("dwc:month", number, month)
