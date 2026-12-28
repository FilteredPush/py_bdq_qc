"""The few ``java.time.format.DateTimeFormatter`` patterns the verbatim date reader uses.

``DateUtils.extractDateFromVerbatimER`` tries lists of patterns such as
``dd'-'LLL'-'uuuu`` with a locale and ``ResolverStyle.STRICT``, taking the first
that parses the whole text. This module reproduces that for the pattern letters
it needs: ``u`` (year), ``M`` and ``MM`` (month number), ``LLL`` and ``LLLL``
(short and full standalone month names), ``d`` and ``dd`` (day), and quoted
literals. As in Java, text and literals are case sensitive, a field takes what
it can and the formatter never backtracks, a year is four digits (or a sign and
more, ``+`` only past four), and the date must exist.
"""

from functools import cache

from bdq_qc.date.civil import CivilDate
from bdq_qc.date.month_names import FULL_MONTHS, SHORT_MONTHS

_MAX_DIGITS = 19


def _tokens(pattern: str) -> tuple[tuple[str, str], ...]:
    tokens: list[tuple[str, str]] = []
    i = 0
    while i < len(pattern):
        char = pattern[i]
        if char == "'":
            if pattern[i + 1 : i + 2] == "'":
                tokens.append(("lit", "'"))
                i += 2
                continue
            i += 1
            text = ""
            while True:
                if pattern[i] == "'":
                    if pattern[i + 1 : i + 2] == "'":
                        text += "'"
                        i += 2
                        continue
                    i += 1
                    break
                text += pattern[i]
                i += 1
            tokens.append(("lit", text))
        elif char in "uMLd":
            count = 1
            while pattern[i + count : i + count + 1] == char:
                count += 1
            tokens.append((char, str(count)))
            i += count
        else:
            tokens.append(("lit", char))
            i += 1
    return tuple(tokens)


def _digits(text: str, start: int, limit: int = _MAX_DIGITS) -> int:
    end = start
    while end < len(text) and end - start < limit and "0" <= text[end] <= "9":
        end += 1
    return end


class Pattern:
    """A parsed pattern for one locale."""

    def __init__(self, pattern: str, locale: str = "en") -> None:
        self.tokens = _tokens(pattern)
        self.locale = locale

    def _names(self, width: int) -> tuple[tuple[str, int], ...]:
        return _name_table(self.locale, width)

    def parse(self, text: str) -> CivilDate | None:
        """The date, or ``None`` where Java throws ``DateTimeParseException``."""
        year: int | None = None
        month: int | None = None
        day: int | None = None
        pos = 0
        for kind, arg in self.tokens:
            if kind == "lit":
                if not text.startswith(arg, pos):
                    return None
                pos += len(arg)
            elif kind == "u":
                parsed = _parse_year(text, pos, int(arg))
                if parsed is None:
                    return None
                year, pos = parsed
            elif kind in "Md":
                width = int(arg)
                end = _digits(text, pos, width if width == 2 else _MAX_DIGITS)
                if end - pos < (width if width == 2 else 1):
                    return None
                value = int(text[pos:end])
                pos = end
                if kind == "M":
                    month = value
                else:
                    day = value
            else:  # L
                for name, number in self._names(int(arg)):
                    if text.startswith(name, pos):
                        month = number
                        pos += len(name)
                        break
                else:
                    return None
        if pos != len(text) or year is None or month is None or day is None:
            return None
        try:
            return CivilDate(year, month, day)
        except ValueError:
            return None


def _parse_year(text: str, pos: int, width: int) -> tuple[int, int] | None:
    """``u`` with SignStyle.EXCEEDS_PAD in strict mode, ``width`` digits minimum."""
    sign = ""
    if pos < len(text) and text[pos] in "+-":
        sign = text[pos]
        pos += 1
    end = _digits(text, pos)
    count = end - pos
    if count < width:
        return None
    if sign == "+":
        if count <= width:
            return None
    elif count > width:
        return None
    value = int(text[pos:end])
    if sign == "-":
        if value == 0:
            return None
        value = -value
    return value, end


@cache
def _name_table(locale: str, width: int) -> tuple[tuple[str, int], ...]:
    names = (SHORT_MONTHS if width == 3 else FULL_MONTHS)[locale]
    pairs = [(name, number) for number, name in enumerate(names, 1)]
    return tuple(sorted(pairs, key=lambda pair: -len(pair[0])))


@cache
def pattern(text: str, locale: str = "en") -> Pattern:
    return Pattern(text, locale)


def parse_with(patterns: tuple[str, ...], text: str, locale: str = "en") -> CivilDate | None:
    """The first of ``patterns`` that parses ``text``."""
    for each in patterns:
        if (date := pattern(each, locale).parse(text)) is not None:
            return date
    return None


def year_of_era_text(year: int) -> str:
    """The year as Java's ``yyyy`` prints it: the year of the era, ``+`` past four digits."""
    era_year = year if year >= 1 else 1 - year
    return f"+{era_year}" if era_year > 9999 else f"{era_year:04d}"


def yyyy_mm_dd(date: CivilDate) -> str:
    return f"{year_of_era_text(date.year)}-{date.month:02d}-{date.day:02d}"


def yyyy_mm(date: CivilDate) -> str:
    return f"{year_of_era_text(date.year)}-{date.month:02d}"
