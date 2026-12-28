"""Numbers in the SPACE Tests (Step 13a).

Java reference: ``GEOUtil.isNumericCharacters`` followed by ``Double.parseDouble`` in
``DwCGeoRefDQ``. A value is a number only if, after removing characters up to U+0020, it
consists of ASCII digits, ``.`` and ``-`` with at least one digit, and then reads as a decimal
number. So ``1e2``, ``+5``, ``NaN``, ``Infinity``, ``12,5`` (decimal comma) and ``5d`` are not
numbers. A magnitude beyond the double range reads as infinity, as in Java. Java's own check
also rejects a value with a line terminator anywhere (its ``.*`` does not cross one).
"""

import re

from bdq_qc.ffdq import parse_float

_NUMERIC_CHARACTERS = re.compile(r"[0-9.-]+")
_LINE_TERMINATORS = re.compile("[\n\r\u0085\u2028\u2029]")
_STRIPPED = "".join(map(chr, range(0x21)))


def read_number(value: str, term: str) -> float:
    """The value of ``term`` as a float; ``ValueError`` carries the reason it is not a number."""
    text = value.strip(_STRIPPED)
    if (
        not _NUMERIC_CHARACTERS.fullmatch(text)
        or not any(character.isdigit() for character in text)
        or _LINE_TERMINATORS.search(value)
    ):
        raise ValueError(f"The value provided for {term} contains non-numeric characters.")
    try:
        return parse_float(text, allow_overflow=True)
    except ValueError:
        raise ValueError(f"The value provided for {term} cannot be parsed as a number.") from None


def read_parameter(value: str | None, default: float) -> float:
    """A numeric parameter; ``None`` or Empty gives the default, anything unreadable raises."""
    if value is None or not value.strip(_STRIPPED):
        return default
    return parse_float(value)
