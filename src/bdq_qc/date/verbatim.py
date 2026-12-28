# ruff: noqa: SIM102
"""Reading a verbatim event date into an ISO 8601 date or range (Step 7).

Java reference: ``DateUtils.extractDateFromVerbatimER`` in event_date_qc, with
the English month words of ``DateUtils.cleanMonth``. Only the families listed
here are ported; the Java method also reads dates in other languages, month
and day ranges (``Jan to Feb 1882``, ``Jan 15-18 1882``, Roman numeral
months), two-digit years and a few others. A value in a family that is not
ported is reported as ``NOT_RUN``, which the Amendments treat as not amended.
``IMPLEMENTATION_PLAN.md`` (Step 7) lists what is deferred.
"""

import re
from dataclasses import dataclass
from enum import Enum

from bdq_qc.date.civil import CivilDate
from bdq_qc.ffdq import is_empty

YEAR_BEFORE_SUSPECT = 1000


class State(Enum):
    NOT_RUN = "NOT_RUN"
    DATE = "DATE"
    RANGE = "RANGE"
    AMBIGUOUS = "AMBIGUOUS"
    SUSPECT = "SUSPECT"


@dataclass(frozen=True)
class Extracted:
    state: State
    result: str | None = None


_NOT_RUN = Extracted(State.NOT_RUN)

_MONTHS = (
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
)
_MONTH_BY_NAME = {name: number for number, name in enumerate(_MONTHS, 1)}
_MONTH_BY_NAME.update({name[:3]: number for number, name in enumerate(_MONTHS, 1)})
_WEEKDAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
_WEEKDAY_BY_NAME = {name: number for number, name in enumerate(_WEEKDAYS)}
_WEEKDAY_BY_NAME.update({name[:3]: number for number, name in enumerate(_WEEKDAYS)})

_ALL_CAPS_MONTHS = tuple((name.upper(), name) for name in _MONTHS)
_SHOUTED_ABBREVIATIONS = tuple((name[:3].upper(), name[:3]) for name in _MONTHS)


def clean_month(text: str) -> str:
    """``DateUtils.cleanMonth`` for English: spelling and case variants of month names."""
    cleaned = text
    for old, new in (
        ("Sept.", "Sep."),
        ("sEPT.", "Sep."),
        ("SEpt.", "Sep."),
        ("Sept ", "Sep. "),
        ("Sept-", "Sep-"),
        ("Sept,", "Sep.,"),
        ("Sept/", "Sep./"),
    ):
        cleaned = cleaned.replace(old, new)
    cleaned = cleaned.replace("  ", " ").strip(_JAVA_BLANK)
    cleaned = cleaned.replace(" ,", ",").replace(" - ", "-").replace("- ", "-").replace(" -", "-")
    if re.fullmatch(r"(?s).*[0-9]{4}\.", cleaned):
        cleaned = cleaned[:-1]
    for old, new in (
        ("Jly. ", "July "),
        ("Jly ", "July "),
        ("Febr.", "February"),
        ("Jully ", "July "),
        ("Septmber", "September"),
        ("Febuary", "February"),
        ("Janauary", "January"),
    ):
        cleaned = cleaned.replace(old, new)
    for upper, title in _ALL_CAPS_MONTHS:
        cleaned = cleaned.replace(upper, title)
    for upper, title in _SHOUTED_ABBREVIATIONS:
        cleaned = cleaned.replace(upper, title)
    for name in _MONTHS:
        cleaned = cleaned.replace(name.lower(), name)
    for name in _MONTHS:
        cleaned = cleaned.replace(name[:3].lower() + " ", name[:3] + " ")
    return cleaned


_JAVA_BLANK = "".join(chr(code) for code in range(0x21))


def _date(year: int, month: int, day: int) -> CivilDate | None:
    try:
        return CivilDate(year, month, day)
    except ValueError:
        return None


def _iso(date: CivilDate) -> str:
    return date.iso()


def _year_text(year: int) -> str:
    return f"{abs(year) if year > 0 else 1 - year:04d}"


_YEAR4 = r"[0-9]{4}"

_ISO_OFFSET = r"(?:Z|[+-](?:0[0-9]|1[0-7]):[0-5][0-9](?::[0-5][0-9])?|[+-]18:00(?::00)?)"
_ISO_TIME = r"T[0-9]{2}:[0-9]{2}(?::[0-9]{2}(?:\.[0-9]{1,9})?)?"
_ISO_FULL = re.compile(
    rf"(?P<y>{_YEAR4})-(?P<m>[0-9]{{2}})-(?P<d>[0-9]{{2}})(?:{_ISO_TIME})?{_ISO_OFFSET}?"
)


def _time_ok(text: str) -> bool:
    match = re.search(r"T([0-9]{2}):([0-9]{2})(?::([0-9]{2}))?", text)
    if match is None:
        return True
    return int(match[1]) <= 23 and int(match[2]) <= 59 and int(match[3] or 0) <= 59


def _first_iso_family(text: str) -> Extracted | None:
    """``yyyy-M-d``-like values with a numeric or English month, optionally with a time."""
    if match := _ISO_FULL.fullmatch(text):
        if _time_ok(text) and (date := _date(int(match["y"]), int(match["m"]), int(match["d"]))):
            return Extracted(State.DATE, _iso(date))
    if match := re.fullmatch(rf"({_YEAR4})-([0-9]{{1,2}})-([0-9]{{1,2}})", text):
        if date := _date(int(match[1]), int(match[2]), int(match[3])):
            return Extracted(State.DATE, _iso(date))
    if match := re.fullmatch(rf"({_YEAR4})-([A-Za-z]+)-([0-9]{{2}})", text):
        month = _MONTH_BY_NAME.get(match[2])
        if month and (date := _date(int(match[1]), month, int(match[3]))):
            return Extracted(State.DATE, _iso(date))
    return None


def _slash_family(text: str) -> Extracted | None:
    if match := re.fullmatch(rf"({_YEAR4})/([0-9]{{1,2}})/([0-9]{{1,2}})", text):
        if date := _date(int(match[1]), int(match[2]), int(match[3])):
            return Extracted(State.DATE, _iso(date))
    if re.fullmatch(rf"{_YEAR4}/(?:[0-9]{{1,2}}|[A-Za-z]+)/[0-9]{{1,2}}T.*", text):
        return _first_iso_family(text.replace("/", "-"))
    return None


def _year_day_month(text: str) -> Extracted | None:
    """``yyyy-dd-mm`` with dd from 13 to 31, ``yyyy.dd.mm`` and the ambiguous ``yyyy.mm.dd``."""
    if match := re.fullmatch(rf"({_YEAR4})-([2-3][0-9]|1[3-9])-([0-9]{{2}})", text):
        if (date := _date(int(match[1]), int(match[3]), int(match[2]))) and match[3] != "00":
            return Extracted(State.DATE, _iso(date))
    dotted = (
        text.replace(",", ".")
        if re.fullmatch(rf"{_YEAR4}[.,][0-9]{{1,2}}[.,][0-9]{{1,2}}", text)
        else None
    )
    if dotted is None:
        return None
    year, first, second = dotted.split(".")
    if re.fullmatch(rf"{_YEAR4}\.([2-3][0-9]|1[3-9])\.([0-9]|0[0-9]|1[0-2])", dotted):
        if date := _date(int(year), int(second), int(first)):
            return Extracted(State.DATE, _iso(date))
    month_first = _date(int(year), int(first), int(second))
    day_first = _date(int(year), int(second), int(first))
    return _either(
        month_first, day_first, ordered=re.fullmatch(rf"{_YEAR4}\.[0-9]{{2}}\.[0-9]{{1,2}}", dotted)
    )


def _either(
    month_first: CivilDate | None, day_first: CivilDate | None, ordered: object = None
) -> Extracted | None:
    if month_first and not day_first:
        return Extracted(State.DATE, _iso(month_first))
    if day_first and not month_first:
        return Extracted(State.DATE, _iso(day_first))
    if month_first and day_first:
        if month_first == day_first or ordered:
            return Extracted(State.DATE, _iso(month_first if ordered else day_first))
        low, high = sorted((month_first, day_first))
        return Extracted(State.AMBIGUOUS, f"{_iso(low)}/{_iso(high)}")
    return None


def _year_decade(text: str) -> Extracted | None:
    if match := re.fullmatch(r"([12][0-9])00'?s", text):
        century = int(match[1]) * 100
        return Extracted(State.RANGE, f"{century:04d}-01-01/{century + 99:04d}-12-31")
    if match := re.fullmatch(r"([12][0-9]{2})0'?s", text):
        decade = int(match[1]) * 10
        return Extracted(State.RANGE, f"{decade:04d}-01-01/{decade + 9:04d}-12-31")
    return None


def _month_year_numeric(text: str) -> Extracted | None:
    """``mm/yyyy`` (also with ``-`` or a space)."""
    if match := re.fullmatch(rf"([0-9]{{1,2}})[-/ ]({_YEAR4})", text):
        if date := _date(int(match[2]), int(match[1]), 1):
            return Extracted(State.RANGE, _iso(date)[:7])
    return None


def _cjk(text: str) -> Extracted | None:
    if match := re.fullmatch(r"([0-9]{4})年([0-9]{1,2})月([0-9]{1,2})[日号]", text):
        if date := _date(int(match[1]), int(match[2]), int(match[3])):
            return Extracted(State.DATE, _iso(date))
    return None


def _ordinal_range(text: str) -> Extracted | None:
    if match := re.fullmatch(r"([0-9]{4})-([0-9]{3})/([0-9]{4})-([0-9]{3})", text):
        try:
            first = CivilDate.from_year_day(int(match[1]), int(match[2]))
            last = CivilDate.from_year_day(int(match[3]), int(match[4]))
        except ValueError:
            return None
        if first == last:
            return Extracted(State.DATE, _iso(first))
        return Extracted(State.RANGE, f"{_iso(first)}/{_iso(last)}")
    return None


def _word_month_year(text: str) -> Extracted | None:
    """``Jan-1980``, ``June, 1980``, ``January 1980``."""
    cleaned = re.sub(r"-(-)+", "-", re.sub(r"[/.,\s]", "-", clean_month(text)))
    if match := re.fullmatch(rf"([A-Za-z]+)-({_YEAR4})", cleaned):
        month = _MONTH_BY_NAME.get(match[1])
        if month and (date := _date(int(match[2]), month, 1)):
            return Extracted(State.RANGE, _iso(date)[:7])
    return None


def _numeric_day_month_year(text: str, assume_month_first: bool | None) -> Extracted | None:
    """``04/03/1994`` (ambiguous), ``04/20/1994`` and ``20/04/1994``."""
    cleaned = text.replace("/", "-").replace(" ", "-").replace(".", "-").replace("--", "-")
    match = re.fullmatch(rf"([0-9]{{1,2}})-([0-9]{{1,2}})(?:,-|,|-)({_YEAR4})", cleaned)
    if match is None:
        return None
    first, second, year = int(match[1]), int(match[2]), int(match[3])
    month_first = _date(year, first, second) if assume_month_first in (None, True) else None
    day_first = _date(year, second, first) if assume_month_first in (None, False) else None
    return _either(month_first, day_first)


def _weekday_ordinal(text: str) -> Extracted | None:
    """``Friday 29th Oct. 2021``."""
    pattern = rf"([A-Z][A-Za-z]+) ([0-9]{{1,2}})(?:st|nd|rd|th|) ([A-Za-z]+)\.?,? ({_YEAR4})"
    if re.fullmatch(r"[A-Z][A-Za-z]+ [0-9]{1,2}[stndrh]{2} [A-Za-z]+.?,? [0-9]{4}", text) is None:
        return None
    cleaned = clean_month(text.replace(",", "")).replace(".", "")
    match = re.fullmatch(pattern, cleaned)
    if match is None:
        return None
    weekday = _WEEKDAY_BY_NAME.get(match[1])
    month = _MONTH_BY_NAME.get(match[3])
    if weekday is None or month is None:
        return None
    date = _date(int(match[4]), month, int(match[2]))
    if date is None or (date.to_ordinal() + 3) % 7 != weekday:
        return None
    return Extracted(State.DATE, _iso(date))


_SUFFIX = r"(?:st|nd|rd|th|d)?"


def _word_day_month_year(text: str) -> Extracted | None:
    """``03/Jan/1982``, ``Jan-03-1982``, ``Jan 03, 1982``, ``3 Jan, 1982``."""
    if not re.fullmatch(
        r"([0-9]{1,2}|[A-Za-z]+)[-/. ]{1,2}([0-9]{1,2}|[A-Za-z]+),?[-/., ]{1,2}[0-9]{4}", text
    ):
        return None
    cleaned = clean_month(text)
    cleaned = (
        cleaned.replace("/", "-")
        .replace(".", "-")
        .replace(" ", "-")
        .replace("--", "-")
        .replace(",", "-")
    )
    cleaned = cleaned.replace("--", "-").replace("--", "-")
    if match := re.fullmatch(rf"([0-9]{{1,2}})-([A-Za-z]+)-({_YEAR4})", cleaned):
        day, name, year = match[1], match[2], match[3]
    elif match := re.fullmatch(rf"([A-Za-z]+)-([0-9]{{1,2}})-({_YEAR4})", cleaned):
        name, day, year = match[1], match[2], match[3]
    else:
        return None
    month = _MONTH_BY_NAME.get(name)
    if month and (date := _date(int(year), month, int(day))):
        return Extracted(State.DATE, _iso(date))
    return None


def _x_forms(text: str) -> Extracted | None:
    """``XX-04-1982``, ``XX-Jan-1995``, ``XX-XXX-1995``, ``**-**-1995``."""
    if re.fullmatch(rf"[X*]{{2}}[-/. ](?:[0-9]{{1,2}}|[A-Za-z]+)[-/. ]{_YEAR4}", text):
        cleaned = text[:3] + clean_month(text[3:])
        cleaned = cleaned.replace("/", "-").replace(".", "-").replace(" ", "-").replace("--", "-")
        cleaned = cleaned.replace(",", "")
        match = re.fullmatch(rf"(?:XX|\*\*)-([0-9]{{1,2}}|[A-Za-z]+)-({_YEAR4})", cleaned)
        if match:
            month = int(match[1]) if match[1].isdigit() else _MONTH_BY_NAME.get(match[1])
            if month and (date := _date(int(match[2]), month, 1)):
                return Extracted(State.RANGE, _iso(date)[:7])
    if re.fullmatch(rf"[X*]{{2,3}}[-/. ][X*]{{2,3}}[-/. ]{_YEAR4}", text):
        cleaned = text.replace("/", "-").replace(".", "-").replace(" ", "-").replace("--", "-")
        cleaned = cleaned.replace(",", "")
        for old in ("XX-XX-", "XX-XXX-", "XXX-XX-", "**-**-", "**-***-", "***-**-"):
            cleaned = cleaned.replace(old, "01-01-")
        if match := re.fullmatch(rf"01-01-({_YEAR4})", cleaned):
            if date := _date(int(match[1]), 1, 1):
                return Extracted(State.RANGE, _year_text(date.year))
    return None


def _ordinal_date(text: str) -> Extracted | None:
    if match := re.fullmatch(r"([0-9]{4})-([0-9]{3})", text):
        try:
            return Extracted(
                State.DATE, _iso(CivilDate.from_year_day(int(match[1]), int(match[2])))
            )
        except ValueError:
            return None
    return None


def _year_month(text: str) -> Extracted | None:
    """``1933-Mar``, ``1983-05`` and the year-range reading of ``1884-85``."""
    cleaned = clean_month(text)
    cleaned = cleaned.replace("/", "-").replace(".", "-").replace(" ", "-").replace("--", "-")
    cleaned = re.sub(r"-$", "", cleaned.replace(",", ""))
    match = re.fullmatch(rf"({_YEAR4})-([0-9]{{1,2}}|[A-Za-z]+)", cleaned)
    if match:
        month = int(match[2]) if match[2].isdigit() else _MONTH_BY_NAME.get(match[2])
        if month and (date := _date(int(match[1]), month, 1)):
            result = _iso(date)[:7]
            if re.fullmatch(rf"{_YEAR4}-[0-9]{{2}}", text):
                century, end_bits = text[:2], text[5:7]
                if int(text[:4]) >= int(century + end_bits):
                    return Extracted(State.RANGE, result)
                return Extracted(State.SUSPECT, result)
            return Extracted(State.RANGE, result)
    if re.fullmatch(rf"{_YEAR4}-[0-9]{{2}}", text):
        first, last = int(text[:4]), int(text[:2] + text[5:7])
        if first <= last:
            return Extracted(State.RANGE, f"{first:04d}/{last:04d}")
    return None


def _basic_date(text: str) -> Extracted | None:
    if re.fullmatch(r"[0-9]{8}", text) and not text.endswith("0000"):
        if date := _date(int(text[:4]), int(text[4:6]), int(text[6:])):
            return Extracted(State.DATE, _iso(date))
    return None


def _word_year_day(text: str) -> Extracted | None:
    """``yyyy-Mon-d`` and ``d-Mon-yyyy`` in separator variants, with ordinal suffixes."""
    cleaned = clean_month(text)
    for old in ("/", ".", " ", ":", ";", ","):
        cleaned = cleaned.replace(old, "-")
    cleaned = re.sub(r"-+", "-", cleaned)
    cleaned = re.sub(r"-$", "", cleaned)
    if match := re.fullmatch(rf"({_YEAR4})-([A-Za-z]+)-([0-9]{{1,2}}){_SUFFIX}", cleaned):
        year, name, day = match[1], match[2], match[3]
    elif match := re.fullmatch(rf"([A-Za-z]+)-([0-9]{{1,2}}){_SUFFIX}-({_YEAR4})", cleaned):
        name, day, year = match[1], match[2], match[3]
    elif match := re.fullmatch(rf"([0-9]{{1,2}}){_SUFFIX}-([A-Za-z]+)-({_YEAR4})", cleaned):
        day, name, year = match[1], match[2], match[3]
    else:
        return None
    month = _MONTH_BY_NAME.get(name)
    if month and (date := _date(int(year), month, int(day))):
        return Extracted(State.DATE, _iso(date))
    return None


def _year_range(text: str) -> Extracted | None:
    if re.fullmatch(rf"{_YEAR4}(?:[- ]+| to |[/ ]+){_YEAR4}", text):
        cleaned = text.replace(" to ", "/").replace("-", "/").replace(" ", "")
        bits = cleaned.split("/")
        if len(bits) == 2 and int(bits[0]) <= int(bits[1]):
            return Extracted(State.RANGE, f"{bits[0]}/{bits[1]}")
    return None


def _preprocess(text: str) -> str:
    text = text.replace("[no date]", "").replace("[no year]", "")
    if text.startswith("[") and text.endswith("]"):
        text = text[1:-1]
    if re.fullmatch(r"(?s).*\[[0-9]+\].*", text):
        text = text.replace("[", "").replace("]", "")
    if text.startswith('"') and text.endswith('"') and len(text) >= 2:
        text = text[1:-1]
    if text.startswith(" ") or text.endswith(" "):
        text = text.strip(_JAVA_BLANK)
    if re.fullmatch(r"(?s).*[0-9]\.", text):
        text = text[:-1]
    for pattern, separator in (
        (r"[0-9]{4}-[0-9]{2}-[0-9]{2}/[0-9]{4}-[0-9]{2}-[0-9]{2}", "/"),
        (r"[0-9]{4}/[0-9]{2}/[0-9]{2}-[0-9]{4}/[0-9]{2}/[0-9]{2}", "-"),
        (r"[0-9]{1,2}[-. ][0-9]{1,2}[-. ][0-9]{4}/[0-9]{1,2}[-. ][0-9]{1,2}[-. ][0-9]{4}", "/"),
        (r"[0-9]{1,2}[./ ][0-9]{1,2}[./ ][0-9]{4}-[0-9]{1,2}[./ ][0-9]{1,2}[./ ][0-9]{4}", "-"),
    ):
        if re.fullmatch(pattern, text):
            bits = text.split(separator)
            if len(bits) == 2 and bits[0] == bits[1]:
                text = bits[0]
    return text


def _start_year(result: str) -> int | None:
    match = re.match(r"-?[0-9]{4}", result)
    return int(match.group()) if match else None


def extract_date_from_verbatim(
    text: str | None, assume_month_first: bool | None = None
) -> Extracted:
    """Read ``text`` into a date or range; ``NOT_RUN`` when no ported family applies."""
    if text is None:
        return _NOT_RUN
    text = _preprocess(text)
    if is_empty(text):
        return _NOT_RUN
    result = _classify(text, assume_month_first)
    if result.state is State.NOT_RUN or result.result is None:
        return result
    start = _start_year(result.result)
    if start is None or start < YEAR_BEFORE_SUSPECT:
        return Extracted(State.SUSPECT, result.result)
    if not re.search(r"[0-9]{4}", text):
        return _NOT_RUN
    return result


def _classify(text: str, assume_month_first: bool | None) -> Extracted:
    for family in (
        _first_iso_family,
        _slash_family,
        _year_day_month,
        _month_year_numeric,
        _cjk,
        _ordinal_range,
    ):
        if (found := family(text)) is not None:
            return found
    if text.endswith("0000") and re.fullmatch(r"[0-9]{4}0000", text):
        text = text[:4]
    if re.fullmatch(r"[0-9]{4}", text) and (date := _date(int(text), 1, 1)):
        return Extracted(State.RANGE, _year_text(date.year))
    for family in (_year_decade, _word_month_year):
        if (found := family(text)) is not None:
            return found
    if (found := _numeric_day_month_year(text, assume_month_first)) is not None:
        return found
    for family in (
        _weekday_ordinal,
        _word_day_month_year,
        _x_forms,
        _ordinal_date,
        _year_month,
        _basic_date,
    ):
        if (found := family(text)) is not None:
            return found
    for family in (_word_year_day, _year_range):
        if (found := family(text)) is not None:
            return found
    return _NOT_RUN
