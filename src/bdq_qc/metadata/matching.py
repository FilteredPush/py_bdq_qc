"""Matching a provided value to the literals of a small closed vocabulary.

Used where the standard defines the vocabulary locally (``dc:type``,
``dwc:basisOfRecord``). The steps follow the Java implementation in
``DwCMetadataDQ`` and are tried for each literal in turn, in the order the
literals are given: exact, trimmed, punctuation removed, case and spaces
ignored, an IRI instead of a literal, a unique Soundex code, one edit away,
and (optionally) a unique substring. A Soundex code or substring shared by
several literals is not a match.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass

_SOUNDEX_CODES = "01230120022455012623010202"  # A-Z, US English simplified (no H/W rule)


def soundex(text: str) -> str:
    """The four character Soundex code (commons-codec ``US_ENGLISH_SIMPLIFIED``).

    Characters other than A-Z, in either case, are ignored; text with none
    encodes as the empty string.
    """
    letters = [c for c in text.upper() if "A" <= c <= "Z"]
    if not letters:
        return ""
    code = [letters[0]]
    last = _SOUNDEX_CODES[ord(letters[0]) - 65]
    for letter in letters[1:]:
        if len(code) == 4:
            break
        digit = _SOUNDEX_CODES[ord(letter) - 65]
        if digit != "0" and digit != last:
            code.append(digit)
        last = digit
    return "".join(code).ljust(4, "0")


def edit_distance(a: str, b: str) -> int:
    """The Levenshtein distance: insertions, deletions and substitutions."""
    if len(a) < len(b):
        a, b = b, a
    previous = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        current = [i]
        for j, cb in enumerate(b, 1):
            current.append(min(previous[j] + 1, current[j - 1] + 1, previous[j - 1] + (ca != cb)))
        previous = current
    return previous[-1]


@dataclass(frozen=True)
class LiteralMatch:
    """The literal a value was matched to and a description of how."""

    literal: str
    how: str


def match_literal(
    value: str,
    literals: Sequence[str],
    *,
    iri_prefix: "re.Pattern[str]",
    ignore_spaces: bool = False,
    punctuation: bool = False,
    substring: bool = False,
) -> LiteralMatch | None:
    """Find the one literal that a value that is not already a literal stands for.

    ``iri_prefix`` matches the start of an IRI that identifies a literal (the
    rest is the literal). ``ignore_spaces`` and ``punctuation`` allow spaces
    and non-letters to be dropped from the value; ``substring`` allows a
    unique fragment of more than four characters. Returns None if no literal
    can be chosen unambiguously.
    """
    if value.strip() in literals:
        return LiteralMatch(value.strip(), "trimmed")
    if punctuation:
        letters = re.sub("[^A-Za-z]", "", value)
        if letters in literals:
            return LiteralMatch(letters, "removed punctuation")

    def squeeze(text: str) -> str:
        return text.replace(" ", "") if ignore_spaces else text

    value_soundex = soundex(squeeze(value.strip()) if ignore_spaces else value)
    for literal in literals:
        if squeeze(value.strip()).upper() == squeeze(literal).upper():
            return LiteralMatch(literal, "corrected")
        if iri_prefix.sub("", value.strip()).upper() == literal.upper():
            return LiteralMatch(literal, "iri")
        literal_soundex = soundex(squeeze(literal))
        if value_soundex == literal_soundex:
            if sum(soundex(other) == value_soundex for other in literals) == 1:
                return LiteralMatch(literal, "sounds like")
        elif edit_distance(value, literal) == 1:
            return LiteralMatch(literal, "one edit away")
        elif (
            substring
            and len(value) > 4
            and value.lower() in literal.lower()
            and sum(value.lower() in other.lower() for other in literals) == 1
        ):
            return LiteralMatch(literal, "unique substring")
    return None
