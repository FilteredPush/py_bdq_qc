"""Strict parsing of numbers from Darwin Core strings.

Input is text. Surrounding characters in U+0000-U+0020 are ignored; nothing
else is accepted that is not plain ASCII decimal notation. There is no
locale, digit grouping (``1_000``), ``nan``/``inf``, or non-ASCII digits.
Failures raise ``ValueError``; callers turn that into a Response.
"""

import re
from decimal import Decimal

from .empty import is_empty

_INTEGER = re.compile(r"[+-]?[0-9]+")
_DECIMAL = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?")
_LIMIT = 2**63


def _clean(value: str | None) -> str:
    if value is None or is_empty(value):
        raise ValueError("Cannot parse an empty value as a number")
    return value.strip("".join(map(chr, range(0x21))))


def parse_int(value: str | None) -> int:
    """Parse an integer; ``"29.0"`` and ``"1.0E2"`` are accepted when they are whole numbers.

    Magnitudes of 2**63 or more are rejected.
    """
    text = _clean(value)
    if _INTEGER.fullmatch(text):
        number = int(text)
    elif _DECIMAL.fullmatch(text):
        decimal = Decimal(text)
        if decimal.adjusted() > 19:
            raise ValueError(f"{text!r} is out of range")
        if decimal != decimal.to_integral_value():
            raise ValueError(f"{text!r} does not represent an integer")
        number = int(decimal)
    else:
        raise ValueError(f"Cannot parse {text!r} as an integer")
    if abs(number) >= _LIMIT:
        raise ValueError(f"{text!r} is out of range")
    return number


def parse_float(value: str | None, *, allow_overflow: bool = False) -> float:
    """Parse a decimal number; a magnitude too large for a double is an error unless allowed.

    With ``allow_overflow`` such a value is returned as ``inf`` or ``-inf``, as Java's
    ``Double.parseDouble`` does.
    """
    text = _clean(value)
    if not _DECIMAL.fullmatch(text):
        raise ValueError(f"Cannot parse {text!r} as a number")
    number = float(text)
    if not allow_overflow and number in (float("inf"), float("-inf")):
        raise ValueError(f"{text!r} is out of range")
    return number


def parse_int_or_none(value: str | None) -> int | None:
    """As :func:`parse_int`, but an Empty value gives ``None``; a bad value still raises."""
    return None if value is None or is_empty(value) else parse_int(value)


def parse_float_or_none(value: str | None) -> float | None:
    """As :func:`parse_float`, but an Empty value gives ``None``; a bad value still raises."""
    return None if value is None or is_empty(value) else parse_float(value)
