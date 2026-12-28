"""Parsing and representing Darwin Core ``dwc:eventDate`` values as day intervals.

The grammar follows ``LocalDateInterval`` in event_date_qc (ISO 8601 dates,
ordinal dates, ranges with ``/``, ranges abbreviated to the changing end,
BCE years), accepted only in the exact forms below. Differences from the Java
implementation, all stricter:

- a trailing ``/`` (``"a/b/"``) is an error;
- time-of-day zone names (``UTC``, ``GMT``, regions) and a lower-case ``z``
  are errors; only ``Z`` and numeric offsets of at most 18:00 are accepted;
- hour 24 is accepted only with zero minutes, seconds and fraction;
- a fraction separator without digits (``T10:30:15.``) is an error;
- offsets of more than 18:00 on a date (``+19:00``) are errors.
"""

import re
from dataclasses import dataclass

from bdq_qc.date.civil import MAX_YEAR, CivilDate, is_leap_year
from bdq_qc.date.javafmt import year_of_era_text
from bdq_qc.ffdq import is_empty


class EventDateError(ValueError):
    """Base for event date parse failures."""


class EmptyDateError(EventDateError):
    """The value, or one end of a range, is Empty."""


class DateParseError(EventDateError):
    """The value is not a recognized date or range."""


class DateOrderError(DateParseError):
    """The end of a range is before its start."""


_OFFSET = r"(?:Z|[+-][0-9]{2}(?::[0-9]{2}(?::[0-9]{2})?|[0-9]{2})?)"
_TIME = re.compile(
    r"(?:(?P<h>[0-9]{2})"
    r"(?::(?P<m>[0-9]{2})(?::(?P<s>[0-9]{2})(?:\.[0-9]{1,9})?)?)?" + _OFFSET + r"?"
    r"|[0-9]{2}(?::[0-9]{2})?[.,][0-9]+)"
)
_OFFSET_PARTS = re.compile(
    r"(?:Z|[+-](?P<h>[0-9]{2})(?::(?P<m>[0-9]{2})(?::(?P<s>[0-9]{2}))?|(?P<n>[0-9]{2}))?)\Z"
)
_YEAR = r"(?:[0-9]{4}|-[0-9]{4,10}|\+[0-9]{5,10})"
_EXT_DATE = re.compile(
    rf"(?P<y>{_YEAR})-(?P<m>[0-9]{{2}})-(?P<d>[0-9]{{2}})(?P<off>Z|[+-][0-9]{{2}}:[0-9]{{2}}(?::[0-9]{{2}})?)?"
)
_BASIC_DATE = re.compile(
    r"(?P<y>[0-9]{4})(?P<m>[0-9]{2})(?P<d>[0-9]{2})(?P<off>Z|[+-][0-9]{2}(?:[0-9]{2})?)?"
)
_ORDINAL = re.compile(r"(?P<y>[0-9]{4})-(?P<d>[0-9]{3})")
_MONTH = re.compile(r"(?P<y>[0-9]{4})-(?P<m>[0-9]{2})")
_YEAR_ONLY = re.compile(r"[0-9]{4}")
_BCE = re.compile(r"(?P<n>[0-9]{3,4}) BCE")
_NEG_YEAR = re.compile(r"-(?P<n>[0-9]{1,4})")
_ABBREV_DAY = re.compile(r"[0-9]{2}")
_ABBREV_MONTH_DAY = re.compile(r"(?P<m>[0-9]{2})-(?P<d>[0-9]{2})")
_START_DATE = re.compile(r"(?P<y>[0-9]{4})-(?P<m>[0-9]{2})(?:-(?P<d>[0-9]{2}))?")


def _valid_offset(text: str) -> bool:
    match = _OFFSET_PARTS.match(text)
    if match is None:
        return False
    if text == "Z":
        return True
    hours = int(match["h"])
    minutes = int(match["m"] or match["n"] or 0)
    seconds = int(match["s"] or 0)
    return minutes < 60 and seconds < 60 and (hours * 3600 + minutes * 60 + seconds) <= 18 * 3600


def _valid_time(text: str) -> bool:
    match = _TIME.fullmatch(text)
    if match is None:
        return False
    if match["h"] is None:  # fractional hour or minute
        hours = int(text[:2])
        return hours <= 23 and (len(text) < 5 or text[2] != ":" or int(text[3:5]) <= 59)
    hours = int(match["h"])
    minutes = int(match["m"] or 0)
    seconds = int(match["s"] or 0)
    if hours > 24 or minutes > 59 or seconds > 59:
        return False
    fraction = re.search(r"\.([0-9]+)", text)
    if hours == 24 and (minutes or seconds or (fraction and int(fraction.group(1)) != 0)):
        return False
    offset = re.search(r"(?:Z|[+-][0-9].*)\Z", text)
    if offset is None:
        return True
    if match["s"] is not None and ":" not in offset.group() and offset.group() != "Z":
        return len(offset.group()) == 3 and _valid_offset(offset.group())  # no +HHMM after seconds
    return _valid_offset(offset.group())


def _year_value(text: str) -> int:
    year = int(text)
    if abs(year) > MAX_YEAR:
        raise DateParseError(f"Year out of range: {text!r}")
    return year


def _bit_interval(bit: str) -> tuple[CivilDate, CivilDate]:
    """The first and last day of one date (not a range)."""
    if is_empty(bit):
        raise EmptyDateError("Empty date")
    if "T" in bit:
        date_part, time_part = bit.split("T", 1)
        if _EXT_DATE.fullmatch(date_part) is None or "Z" in date_part or not _valid_time(time_part):
            raise DateParseError(f"Not a date: {bit!r}")
        bit = date_part
    try:
        if match := _EXT_DATE.fullmatch(bit):
            if match["off"] and not _valid_offset(match["off"]):
                raise DateParseError(f"Not a date: {bit!r}")
            day = CivilDate(_year_value(match["y"]), int(match["m"]), int(match["d"]))
            return day, day
        if match := _BASIC_DATE.fullmatch(bit):
            if match["off"] and not _valid_offset(match["off"]):
                raise DateParseError(f"Not a date: {bit!r}")
            day = CivilDate(int(match["y"]), int(match["m"]), int(match["d"]))
            return day, day
        if match := _ORDINAL.fullmatch(bit):
            day = CivilDate.from_year_day(int(match["y"]), int(match["d"]))
            return day, day
        if match := _MONTH.fullmatch(bit):
            first = CivilDate(int(match["y"]), int(match["m"]), 1)
            return first, first.last_of_month()
        if _YEAR_ONLY.fullmatch(bit):
            first = CivilDate(int(bit), 1, 1)
            return first, first.last_of_year()
        if match := _BCE.fullmatch(bit):
            return _bce(match["n"])
    except ValueError as error:
        if isinstance(error, EventDateError):
            raise
        raise DateParseError(str(error)) from error
    raise DateParseError(f"Not a date: {bit!r}")


def _bce(digits: str) -> tuple[CivilDate, CivilDate]:
    n = int(digits)
    if n == 0:
        raise DateParseError("Year 0 BCE does not exist")
    first = CivilDate(-n, 1, 1)
    return first, first.last_of_year()


@dataclass(frozen=True)
class DateInterval:
    """An inclusive range of days, ``start <= end``."""

    start: CivilDate
    end: CivilDate

    def __post_init__(self) -> None:
        if self.end < self.start:
            raise DateOrderError(f"End {self.end.iso()} is before start {self.start.iso()}")

    @classmethod
    def parse(cls, text: str | None) -> "DateInterval":
        """Parse an event date; raises ``EventDateError`` subclasses."""
        if text is None or is_empty(text):
            raise EmptyDateError("Empty date")
        if "/" not in text:
            return cls(*_single(text))
        bits = text.split("/")
        if len(bits) != 2:
            raise DateParseError(f"Not a range: {text!r}")
        if is_empty(bits[0]) or is_empty(bits[1]):
            raise EmptyDateError("Empty end of range")
        first, last = bits
        abbreviated = _START_DATE.fullmatch(first)
        if abbreviated:
            year = abbreviated["y"]
            if abbreviated["d"] and _ABBREV_DAY.fullmatch(last):
                last = f"{year}-{abbreviated['m']}-{last}"
            elif abbreviated["d"] and (md := _ABBREV_MONTH_DAY.fullmatch(last)):
                last = f"{year}-{md['m']}-{md['d']}"
            elif not abbreviated["d"] and _ABBREV_DAY.fullmatch(last):
                last = f"{year}-{last}"
        return cls(_single(first)[0], _single(last)[1])

    @property
    def is_single_day(self) -> bool:
        return self.start == self.end

    @property
    def duration_days(self) -> int:
        """Number of days covered, counting both ends."""
        return self.end.to_ordinal() - self.start.to_ordinal() + 1

    def contains(self, other: "DateInterval") -> bool:
        return self.start <= other.start and other.end <= self.end

    def overlaps(self, other: "DateInterval") -> bool:
        return self.start <= other.end and other.start <= self.end

    def to_string(self, year_of_era: bool = False) -> str:
        """A whole year ``yyyy`` (``yyyy/yyyy`` over several), a whole month, else dates.

        ``year_of_era`` prints years as Java's ``yyyy`` does (year 0 as ``0001``,
        2000 BCE as ``2001``), as ``LocalDateInterval.toString`` does.
        """
        if self.is_single_day:
            return self.start.iso()
        start, end = self.start, self.end

        def year_text(year: int) -> str:
            return year_of_era_text(year) if year_of_era else CivilDate(year, 1, 1).iso()[:-6]

        if start.month == 1 and start.day == 1 and end.month == 12 and end.day == 31:
            if start.year == end.year:
                return year_text(start.year)
            if year_of_era:
                return f"{year_text(start.year)}/{year_text(end.year)}"
        elif (start.year, start.month) == (end.year, end.month) and (
            start.day == 1 and end == start.last_of_month()
        ):
            return f"{year_text(start.year)}-{start.month:02d}"
        return f"{start.iso()}/{end.iso()}"

    def start_year_is_leap(self) -> bool:
        return is_leap_year(self.start.year)

    def end_year_is_leap(self) -> bool:
        return is_leap_year(self.end.year)


def _single(bit: str) -> tuple[CivilDate, CivilDate]:
    """A date, treating ``-NNN`` as a BCE year."""
    if match := _NEG_YEAR.fullmatch(bit):
        if int(match["n"]) == 0:
            raise DateParseError("Year 0 BCE does not exist")
        first = CivilDate(-int(match["n"]), 1, 1)
        return first, first.last_of_year()
    return _bit_interval(bit)
