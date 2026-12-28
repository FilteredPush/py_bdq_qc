# ruff: noqa: SIM102
"""The later families of ``DateUtils.extractDateFromVerbatimER`` (Step 8).

Month names in many languages, ranges of months or of days with month names or
Roman numerals, ``19 3/viii 25``, ``05-XXX-1884`` and the generic ISO 8601
interval. The blocks run in the order of the Java method, each only while no
earlier block has produced a result, and carry its quirks: where a Java loop
never stops after a match, the last matching pattern wins, and the text some
blocks rewrite is the text the following blocks test.
"""

import re
from collections.abc import Callable

from bdq_qc.date.civil import CivilDate
from bdq_qc.date.cleanmonth import clean_month
from bdq_qc.date.interval import DateInterval, EventDateError
from bdq_qc.date.javafmt import parse_with, year_of_era_text, yyyy_mm, yyyy_mm_dd
from bdq_qc.date.month_names import LOCALES

_NL = r"[^\n\r\u0085\u2028\u2029]"
_STYLES = ("st", "nd", "rd", "th")


def _locale_patterns() -> tuple[tuple[str, tuple[str, ...]], ...]:
    out = []
    for locale in LOCALES:
        patterns = [
            "uuuu'-'LLL'-'d",
            "uuuu'-'LLLL'-'d",
            "uuuu'-'LLL'-'d'st'",
            "uuuu'-'LLLL'-'d'st'",
            "uuuu'-'LLL'-'d'nd'",
            "uuuu'-'LLLL'-'d'nd'",
            "uuuu'-'LLL'-'d'rd'",
            "uuuu'-'LLLL'-'d'rd'",
            "uuuu'-'LLL'-'d'th'",
            "uuuu'-'LLLL'-'d'th'",
            "LLL'-'d'-'uuuu",
            "LLL,'-'d'-'uuuu",
            "LLLL'-'d'-'uuuu",
        ]
        for suffix in ("st", "nd", "rd", "d", "th"):
            patterns.append(f"LLL'-'d'{suffix}-'uuuu")
            patterns.append(f"LLLL'-'d'{suffix}-'uuuu")
        patterns += [
            "LLL'-'d'''-'uuuu",
            "LLLL'-'d'''-'uuuu",
            "LLL'-'d'''''-'uuuu",
            "LLLL'-'d'''''-'uuuu",
            "d'-'LLL'-'uuuu",
            "d'-'LLLL'-'uuuu",
        ]
        for suffix in ("st", "nd", "rd", "th"):
            patterns.append(f"d'{suffix}-'LLL'-'uuuu")
            patterns.append(f"d'{suffix}-'LLLL'-'uuuu")
        patterns += [
            "uuuu'-'LLLd",
            "LLLd'-'uuuu",
            "dLLL'-'uuuu",
            "uuuuLLLd",
            "LLLduuuu",
            "dLLLuuuu",
            "uuuu'-'LLLLd",
            "LLLLd'-'uuuu",
            "dLLLL'-'uuuu",
            "uuuuLLLLd",
            "dLLLLuuuu",
        ]
        out.append((locale, tuple(patterns)))
    return tuple(out)


_LOCALE_PATTERNS = _locale_patterns()


def locale_loop(verbatim: str) -> str | None:
    """The ``yyyy-MM-dd`` of the first locale and pattern that reads ``verbatim``."""
    cleaned = clean_month(verbatim)
    for old in ("/", ".", " ", ":", ";", ","):
        cleaned = cleaned.replace(old, "-")
    cleaned = re.sub(r"-+", "-", cleaned)
    cleaned = re.sub(r"-\Z", "", cleaned)
    for locale, patterns in _LOCALE_PATTERNS:
        if (date := parse_with(patterns, cleaned, locale)) is not None:
            return yyyy_mm_dd(date)
    return None


def _split(text: str, separator: str) -> list[str]:
    """``String.split`` with a literal separator: trailing empty strings are dropped."""
    bits = text.split(separator)
    while bits and bits[-1] == "":
        bits.pop()
    return bits


def _interval(text: str) -> DateInterval | None:
    try:
        return DateInterval.parse(text)
    except EventDateError:
        return None


def month_year(verbatim: str) -> tuple[str, str] | None:
    """``jan.-1992``: a month and a year, as a month range of one month."""
    if re.fullmatch(rf"{_NL}*[A-Za-z]{_NL}+[0-9]{{4}}", verbatim) is None:
        return None
    cleaned = clean_month(verbatim)
    for old in ("/", ".", ",", " "):
        cleaned = cleaned.replace(old, "-")
    cleaned = "01-" + re.sub(r"-(-)+", "-", cleaned)
    date = parse_with(("dd'-'LLL'-'uuuu", "dd'-'LLLL'-'uuuu"), cleaned)
    return ("RANGE", yyyy_mm(date)) if date else None


def _is_disjunct_month_pair(result: str) -> bool:
    interval = _interval(result)
    if interval is None:
        return False
    return not (
        interval.start.month + 1 == interval.end.month and interval.start.year == interval.end.year
    )


def _is_disjunct_day_pair(result: str) -> bool:
    interval = _interval(result)
    if interval is None:
        return False
    return not (
        interval.end.day_of_year - 1 == interval.start.day_of_year
        and interval.start.month == interval.end.month
        and interval.start.year == interval.end.year
    )


def month_range(verbatim: str) -> tuple[tuple[str, str] | None, str]:
    """``Jan to Feb 1882``, ``Jan-Feb. 1882``, ``Jan and Feb 1882`` (rewrites ``verbatim``)."""
    if not re.fullmatch(
        r"[A-Za-z]+[.]?( et | & | and | to |[-][ ]?| [-] )[A-Za-z]+[.]?(, |[/ .])[0-9]{4}",
        verbatim,
    ):
        return None, verbatim
    verbatim = verbatim.replace(", ", " ")
    if re.fullmatch(r"[A-Za-z]+[.]?[-][A-Za-z]+[.]?[.][0-9]{4}", verbatim):
        verbatim = verbatim[:-5] + "/" + verbatim[-4:]
    if re.fullmatch(r"[A-Za-z]+[.]?[ ][-][ ][A-Za-z]+[.]?[/ .][0-9]{4}", verbatim):
        verbatim = verbatim.replace(" - ", "-")
    if re.fullmatch(r"[A-Za-z]+[.]?[-][ ][A-Za-z]+[.]?[/ .][0-9]{4}", verbatim):
        verbatim = verbatim.replace("- ", "-")
    disjunct = False
    if re.fullmatch(r"[A-Za-z]+[.]?( and | et | & )[A-Za-z]+[.]?[/ .][0-9]{4}", verbatim):
        verbatim = verbatim.replace(" and ", "-").replace(" et ", "-").replace(" & ", "-")
        disjunct = True
    if re.fullmatch(r"[A-Za-z]+[.]? to [A-Za-z]+[.]?[/ .][0-9]{4}", verbatim):
        verbatim = verbatim.replace(" to ", "-")
    result: tuple[str, str] | None = None
    bits = _split(verbatim.replace(" ", "/"), "-")
    patterns = (
        "dd'-'LLL'/'uuuu",
        "dd'-'LLLL'/'uuuu",
        "dd'-'LLL'./'uuuu",
        "dd'-'LLLL'./'uuuu",
    )
    if len(bits) == 2:
        year = verbatim[-4:]
        start_bit = "01-" + clean_month(bits[0] + "/" + year).replace("./", "/")
        end_bit = "01-" + clean_month(bits[1]).replace("./", "/")
        for pat in patterns:
            start = parse_with((pat,), start_bit)
            if start is None:
                continue
            for end_pat in patterns:
                end = parse_with((end_pat,), end_bit)
                if end is None:
                    continue
                text = f"{yyyy_mm(start)}/{yyyy_mm(end)}"
                state = "RANGE"
                if disjunct and _is_disjunct_month_pair(text):
                    state = "DISJUNCT_RANGE"
                result = (state, text)
            break
    return result, verbatim


def day_month_range(verbatim: str) -> tuple[tuple[str, str] | None, str]:
    """``05/Jan/1882-03/Feb/1885``, ``9.ii-10.iii.2000``."""
    if not re.fullmatch(
        r"[0-9]{1,2}[ /.]?[A-Za-z]+[.]?( - |[-])[0-9]{1,2}[ /.]?[A-Za-z]+[.]?[/ -.][0-9]{4}",
        verbatim,
    ):
        return None, verbatim
    for tail in (r"[-]", r"[.]"):
        if re.fullmatch(
            rf"[0-9]{{1,2}}[ /.]?[A-Za-z]+[.]?[-][0-9]{{1,2}}[ /.]?[A-Za-z]+[.]?{tail}[0-9]{{4}}",
            verbatim,
        ):
            verbatim = verbatim[:-5] + "/" + verbatim[-4:]
    bits = _split(verbatim.replace(" - ", "-").replace(" ", "/"), "-")
    if len(bits) != 2:
        return None, verbatim
    year = verbatim[-4:]

    def squeeze(text: str) -> str:
        text = clean_month(text)
        for old in ("/", " ", "."):
            text = text.replace(old, "-")
        return text.replace("--", "-").replace("--", "-")

    start_bit = squeeze(bits[0] + "-" + year)
    end_bit = squeeze(bits[1])
    patterns = ("dd'-'LLL'-'uuuu", "dd'-'LLLL'-'uuuu", "ddLLL'-'uuuu", "ddLLLL'-'uuuu")
    for pat in patterns:
        start = parse_with((pat,), start_bit)
        if start is None:
            continue
        for end_pat in patterns:
            end = parse_with((end_pat,), end_bit)
            if end is not None:
                return ("RANGE", f"{yyyy_mm_dd(start)}/{yyyy_mm_dd(end)}"), verbatim
        return None, verbatim
    return None, verbatim


_MONTH_DAY_RANGE_PATTERNS = (
    "LLL'/'d'/'uuuu",
    "LLL'./'d'/'uuuu",
    "LLL'./'d'-'uuuu",
    "LLL'.'d'/'uuuu",
    "LLLL'/'d'/'uuuu",
    "LLLL'./'d'/'uuuu",
    "LLLL'.'d'/'uuuu",
)


def month_day_range(verbatim: str) -> tuple[str, str] | None:
    """``Aug. 5 - Sept. 8, 1943``; the last matching pattern wins."""
    if not re.fullmatch(
        r"[A-Za-z]+[.]?[ ]?[0-9]{1,2}( - |[-]| to | and | et | & )"
        r"[A-Za-z]+[.]?[ ]?[0-9]{1,2}[/ .,][ ]?[0-9]{4}",
        verbatim,
    ):
        return None
    bits = _split(
        verbatim.replace(" to ", "-")
        .replace(" - ", "-")
        .replace(" and ", "-")
        .replace(" et ", "-")
        .replace(", ", " ")
        .replace(" ", "/"),
        "-",
    )
    if len(bits) != 2:
        return None
    start_bit = bits[0] + "/" + verbatim[-4:]
    result = None
    for pat in _MONTH_DAY_RANGE_PATTERNS:
        start = parse_with((pat,), clean_month(start_bit))
        end = parse_with((pat,), clean_month(bits[1]))
        if start is None or end is None:
            continue
        state = "DISJUNCT_RANGE" if re.fullmatch(r"(?s).*( and | et | & ).*", verbatim) else "RANGE"
        result = (state, f"{yyyy_mm_dd(start)}/{yyyy_mm_dd(end)}")
    return result


_DAY_MONTH_SLASH_PATTERNS = tuple(
    f"d'{day}'{month}'{tail}'uuuu"
    for day in ("/", ".")
    for month, tails in (("LLL", ("/", "./-", "./")), ("LLLL", ("/", "./", "./-")))
    for tail in tails
)


def day_month_range_slashes(verbatim: str) -> tuple[str, str] | None:
    """``5 Aug. - 8 Sept,, 1943``, ``12 Jun to 27 Jun 2013``, ``9.I-10.XII.2000``.

    Java's ``[ ]*{0,1}`` is read as ``[ ]*``; the last matching pattern wins.
    """
    if not re.fullmatch(
        rf"[0-9]{{1,2}}({_NL})?[ ]*[A-Za-z]+[.]?( - |[.]|[-]| to | and | et | & )?"
        r"[0-9]{1,2}[.]?[ ]*[A-Za-z]+[.]?[/ .,][ ]*[0-9]{4}",
        verbatim,
    ):
        return None
    bits = _split(
        verbatim.replace(" to ", "-")
        .replace(" - ", "-")
        .replace(" and ", "-")
        .replace(" et ", "-")
        .replace(", ", " ")
        .replace(" ", "/"),
        "-",
    )
    if len(bits) != 2:
        return None
    start_bit = clean_month(bits[0] + "/" + verbatim[-4:])
    end_bit = clean_month(bits[1])
    result = None
    for pattern in _DAY_MONTH_SLASH_PATTERNS:
        start = parse_with((pattern,), start_bit)
        end = parse_with((pattern,), end_bit)
        if start is None or end is None:
            continue
        state = "DISJUNCT_RANGE" if re.fullmatch(r"(?s).*( and | et | & ).*", verbatim) else "RANGE"
        result = (state, f"{yyyy_mm_dd(start)}/{yyyy_mm_dd(end)}")
    return result


def same_month_days(verbatim: str) -> tuple[str, str] | None:
    """``11 et 14 VII 1910``, ``05-02 Jan./1992``; the last matching pattern wins."""
    if not re.fullmatch(
        r"[0-9]{1,2}([ ]?[-][ ]?| and | et | to | & )[0-9]{1,2}[ /.]?[A-Za-z]+[.]?[/ -.][0-9]{4}",
        verbatim,
    ):
        return None
    check = (
        verbatim.replace(" - ", "-").replace(" et ", "-").replace(" and ", "-").replace(" to ", "-")
    )
    for tail in (r"[-]", r"[.]"):
        if re.fullmatch(rf"[0-9]{{1,2}}[-][0-9]{{1,2}}[ /.]?[A-Za-z]+[.]?{tail}[0-9]{{4}}", check):
            check = check[:-5] + "/" + check[-4:]
    bits = _split(check.replace(" ", "/"), "-")
    if len(bits) != 2:
        return None
    # Java lists each month style with the dotted variants after the plain ones
    patterns = (
        "d' 'LLL'/'uuuu",
        "d'.'LLL'/'uuuu",
        "d'/'LLL'/'uuuu",
        "dLLL'/'uuuu",
        "d' 'LLL'./'uuuu",
        "d'.'LLL'./'uuuu",
        "d'/'LLL'./'uuuu",
        "dLLL'./'uuuu",
        "d' 'LLLL'/'uuuu",
        "d'.'LLLL'/'uuuu",
        "d'/'LLLL'/'uuuu",
        "dLLLL'/'uuuu",
        "d' 'LLLL'./'uuuu",
        "d'.'LLLL'./'uuuu",
        "d'/'LLLL'./'uuuu",
        "dLLLL'./'uuuu",
    )
    result = None
    for pat in patterns:
        end = parse_with((pat,), clean_month(bits[1]))
        if end is None:
            continue
        start_bit = bits[0] + "/" + _month_year_text(end)
        start = parse_with(patterns, start_bit)
        if start is None:
            continue
        text = f"{yyyy_mm_dd(start)}/{yyyy_mm_dd(end)}"
        state = "RANGE"
        if re.fullmatch(r"(?s).*( and | et | & ).*", verbatim) and _is_disjunct_day_pair(text):
            state = "DISJUNCT_RANGE"
        result = (state, text)
    return result


_ENGLISH_MONTHS = (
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


def _month_year_text(date: CivilDate) -> str:
    return f"{_ENGLISH_MONTHS[date.month - 1]}/{year_of_era_text(date.year)}"


def day_in_every_month(
    verbatim: str, extract: Callable[[str], tuple[str, str | None]]
) -> tuple[str, str] | None:
    """``05-XXX-1884``: day 5 of any month in 1884."""
    if not re.fullmatch(r"[0-9]{2}[-. ]XXX[-. ][0-9]{4}", verbatim):
        return None
    year = verbatim[-4:]
    state, result = extract(f"{year}-01-{verbatim[:2]}/{year}-12-{verbatim[:2]}")
    if state == "RANGE" and result is not None:
        return "RANGE", result
    return None


def century_day_month_year(verbatim: str) -> tuple[str, str] | None:
    """``19 3/viii 25``: the century and the year digits are split around the day and month."""
    if not re.fullmatch(r"[1-2][07-9] [0-9]{1,2}/([0-9]{1,2}|[IVXivx]{1,4}) [0-9]{2}", verbatim):
        return None
    cleaned = clean_month(verbatim[3:-3] + "/" + verbatim[0:2] + verbatim[-2:])
    date = parse_with(("d'/'M'/'uuuu", "d'/'LLLL'/'uuuu"), cleaned)
    return ("DATE", date.iso()) if date else None


def month_range_iso(verbatim: str) -> tuple[str, str] | None:
    """``1885-03/1886-04``."""
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}/[0-9]{4}-[0-9]{2}", verbatim):
        return None
    interval = _interval(verbatim)
    if interval is None:
        return None
    return "RANGE", f"{yyyy_mm(interval.start)}/{yyyy_mm(interval.end)}"


def generic_interval(verbatim: str) -> tuple[str, str] | None:
    """Anything ``LocalDateInterval`` reads: a day is a DATE, longer a RANGE."""
    if re.fullmatch(rf"{_NL}*[0-9]{{4}}{_NL}*", verbatim) is None:
        return None
    if re.fullmatch(r"[0-9]{1,2}/[0-9]{4}", verbatim):
        return None
    interval = _interval(verbatim.rstrip("/") if "/" in verbatim.rstrip("/") else verbatim)
    if interval is None:
        return None
    state = "DATE" if interval.is_single_day else "RANGE"
    text = interval.start.iso() if state == "DATE" else interval.to_string(year_of_era=True)
    if interval.start.year < 1000:
        state = "SUSPECT"
    return state, text


def month_day_range_with_to(
    verbatim: str, extract: Callable[[str], tuple[str, str | None]]
) -> tuple[str, str] | None:
    """``Jan,15-18 1882``, ``Jan. 17 and 18 1882``, ``Apr 22 to May 5, 1907``."""
    cleaned = verbatim.strip("".join(chr(c) for c in range(0x21)))
    if re.fullmatch(r"[A-Za-z.]+[ ,]+[0-9]{1,2}( and | et | & )[0-9]{0,2}[ ,]+[0-9]{4}", verbatim):
        cleaned = cleaned.replace(" and ", " to ").replace(" et ", " to ").replace(" & ", " to ")
    if re.fullmatch(r"[A-Za-z.]+[ ,]+[0-9]{1,2}-[0-9]{0,2}[ ,]+[0-9]{4}", verbatim):
        cleaned = cleaned.replace("-", " to ")
    if " to " not in cleaned:
        return None
    bits = _split(cleaned, " to ")
    year_match = re.fullmatch(rf"{_NL}*([0-9]{{4}}){_NL}*", cleaned)
    month_match = re.fullmatch(rf"([A-Za-z.]+){_NL}*", cleaned)
    if not (year_match and month_match and len(bits) == 2):
        return None
    year, month = year_match.group(1), month_match.group(1)
    if year not in bits[0]:
        bits[0] += " " + year
    if year not in bits[1]:
        bits[1] += " " + year
    if month not in bits[1]:
        bits[1] = month + " " + bits[1]
    first = extract(bits[0])
    if first[0] != "DATE":
        return None
    second = extract(bits[1])
    if second[0] != "DATE":
        return None
    text = f"{first[1]}/{second[1]}"
    state = "RANGE"
    if re.fullmatch(r"(?s).*( and | et | & ).*", verbatim) and _is_disjunct_day_pair(text):
        state = "DISJUNCT_RANGE"
    return state, text
