"""Java number reading and writing for the verbatim Amendments (Step 14).

The verbatim coordinate, depth and elevation Tests of ``DwCGeoRefDQ`` read numbers with
``Double.parseDouble`` and ``Float.parseFloat`` and write them with ``Double.toString`` and a
``NumberFormat`` of at most eight fraction digits. Their exact decimal strings, including the
digits that come from single-precision reading (``Float.parseFloat("1.1") / 100d`` is
``0.01100000023841858``), are part of the recorded behavior, so they are reproduced here with
integer and ``decimal`` arithmetic rather than Python's float formatting.
"""

import math
import re
from decimal import ROUND_HALF_EVEN, Decimal
from fractions import Fraction

_TRIMMED = "".join(map(chr, range(0x21)))
_DECIMAL = re.compile(
    r"[+-]?(?:NaN|Infinity|(?:[0-9]+\.?[0-9]*|\.[0-9]+)(?:[eE][+-]?[0-9]+)?[fFdD]?)"
)
_FLOAT_BITS = 24
_FLOAT_MIN_EXPONENT = -126
_FLOAT_MAX = 2**128


def _mantissa(text: str) -> str:
    trimmed = text.strip(_TRIMMED)
    if not _DECIMAL.fullmatch(trimmed):
        raise ValueError(f"not a number: {text!r}")
    return trimmed[:-1] if trimmed[-1] in "fFdD" else trimmed


def parse_double(text: str) -> float:
    """``Double.parseDouble`` for decimal text: ``ValueError`` where Java throws."""
    return float(_mantissa(text))


def parse_float(text: str) -> float:
    """``Float.parseFloat``: the double nearest to the single-precision value of ``text``.

    Rounds the exact decimal value once (half to even), as Java does, not via a double.
    """
    plain = _mantissa(text)
    if plain.lstrip("+-") in ("NaN", "Infinity"):
        return float(plain)
    mantissa, _, exponent_text = plain.lower().partition("e")
    if exponent_text and abs(int(exponent_text)) > 400 and mantissa.strip("+-0.") != "":
        # Far outside the single-precision range, and too large to expand exactly.
        sign = -1.0 if plain.startswith("-") else 1.0
        return sign * (math.inf if int(exponent_text) > 0 else 0.0)
    exact = Fraction(plain)
    if exact == 0:
        return float(plain)
    negative = exact < 0
    exact = abs(exact)
    exponent = exact.numerator.bit_length() - exact.denominator.bit_length()
    if exact < Fraction(2) ** exponent:
        exponent -= 1
    exponent = max(exponent, _FLOAT_MIN_EXPONENT)
    quantum = Fraction(2) ** (exponent - _FLOAT_BITS + 1)
    steps = exact / quantum
    whole = steps.numerator // steps.denominator
    remainder = steps - whole
    if remainder > Fraction(1, 2) or (remainder == Fraction(1, 2) and whole % 2 == 1):
        whole += 1
    value = whole * quantum
    result = math.inf if value >= _FLOAT_MAX else float(value)
    return -result if negative else result


def java_double_string(number: float) -> str:
    """``Double.toString`` (JDK 19 and later): shortest digits, with at least two."""
    if math.isnan(number):
        return "NaN"
    if math.isinf(number):
        return "Infinity" if number > 0 else "-Infinity"
    sign = "-" if math.copysign(1.0, number) < 0 else ""
    if number == 0:
        return sign + "0.0"
    digits, exponent = _digits(abs(number))
    if 1e-3 <= abs(number) < 1e7:
        point = exponent + 1
        if point <= 0:
            text = "0." + "0" * -point + digits
        elif point >= len(digits):
            text = digits + "0" * (point - len(digits)) + ".0"
        else:
            text = digits[:point] + "." + digits[point:]
        return sign + text
    fraction = digits[1:] or "0"
    return f"{sign}{digits[0]}.{fraction}E{exponent}"


def _digits(number: float) -> tuple[str, int]:
    """The significant digits (no trailing zeros, at least one) and the decimal exponent of the
    first digit, for a positive finite ``number``."""
    shortest = Decimal(repr(number))
    sign, digits, exponent = shortest.normalize().as_tuple()
    assert isinstance(exponent, int)
    if len(digits) == 1:
        # Java picks the closest two-digit decimal when one digit would do.
        shortest = Decimal(number).quantize(
            Decimal(1).scaleb(Decimal(number).adjusted() - 1), rounding=ROUND_HALF_EVEN
        )
        sign, digits, exponent = shortest.normalize().as_tuple()
        assert isinstance(exponent, int)
    text = "".join(map(str, digits))
    return text, exponent + len(text) - 1


def java_number_format(number: float) -> str:
    """``NumberFormat`` with at most eight fraction digits and no grouping separators.

    Rounds half to even. Java's default instance also groups thousands with the default locale's
    separator (``1,524.0`` in English); that is not reproduced (see the Step 14 discrepancies).
    """
    if math.isnan(number):
        return "NaN"
    if math.isinf(number):
        return "-\u221e" if number < 0 else "\u221e"
    shortest = Decimal(repr(number))
    exponent = shortest.as_tuple().exponent
    assert isinstance(exponent, int)
    if exponent < -8:
        shortest = Decimal(number).quantize(Decimal("1e-8"), rounding=ROUND_HALF_EVEN)
    text = format(shortest, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    if text in ("0", "-0") and math.copysign(1.0, number) > 0:
        return "0"
    return text
