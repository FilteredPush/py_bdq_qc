"""Strict integers for day, month and year values.

Darwin Core date terms arrive as strings. The Java implementation
(``NumberUtils.parseInt``) accepts an optional sign, surrounding characters up
to U+0020, and decimal or scientific notation that is exactly an integer
(``"29.0"``, ``"1E2"``). Values are 32-bit, as there. Unlike Java, nothing is
accepted that is not plain ASCII notation: no digit grouping, ``1.0d``
suffixes, or non-ASCII digits. Failures raise ``ValueError``.
"""

from bdq_qc.ffdq import parse_int as _parse_int

INT_MIN = -(2**31)
INT_MAX = 2**31 - 1


def parse_int32(value: str | None) -> int:
    """Parse a 32-bit integer; ``None`` and Empty values raise ``ValueError``."""
    number = _parse_int(value)
    if not INT_MIN <= number <= INT_MAX:
        raise ValueError(f"{value!r} is out of range")
    return number


def is_day_in_range(day: int) -> bool:
    """True for 1 to 31 inclusive."""
    return 1 <= day <= 31


def is_month_in_range(month: int) -> bool:
    """True for 1 to 12 inclusive."""
    return 1 <= month <= 12
