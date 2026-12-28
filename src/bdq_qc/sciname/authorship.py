"""Authorship comparison: a port of the Java ``ICZNAuthorNameComparator``.

The Taxon Tests of Step 12 compare the authorship of a record with that of an
authority's name usage. The Java ``NameUsage`` constructor gives every usage the ICZN
comparator and nothing in these Tests replaces it, so that is the one ported. The
match types are the Java ``NameComparison`` strings.
"""

import re
import unicodedata
from typing import NamedTuple

MATCH_EXACT = "Exact Match"
MATCH_ERROR = "Error in making comparison"
MATCH_EXORSANCTIONINGOMITTED = "Same Author, ex or sanctioning author omitted"
MATCH_DISSIMILAR = "Author Dissimilar"
MATCH_SOWERBYEXACTYEAR = "Specifying Which Sowerby, Year Exact"
MATCH_L_EXACTYEAR = "Ambiguous L., Year Exact"
MATCH_L = "Ambiguous L."
MATCH_ADDSINITIALEXACTYEAR = "Authorship adds initial, Year Exact"
MATCH_WEAKEXACTYEAR = "Slightly Similar Author, Year Exact"
MATCH_SIMILAREXACTYEAR = "Similar Author, Year Exact"
MATCH_DIFFERANDEXACTYEAR = "Author only differs in form of and, Year Exact"
MATCH_EXACTDIFFERENTYEAR = "Exact Author, Years Different"
MATCH_EXACTMISSINGYEAR = "Exact Author, Year Removed"
MATCH_EXACTADDSYEAR = "Exact Author, Year Added"
MATCH_PARENTHESIESDIFFER = "Differ only in Parenthesies"
MATCH_PARENYEARDIFFER = "Differ in Parenthesies and Year"
MATCH_AUTHSIMILAR = "Author Similar"
MATCH_ADDSAUTHOR = "Author Added"
MATCH_SAMEBUTABBREVIATED = "Same Author, but abbreviated differently."

_PLAUSIBLE = frozenset(
    {
        MATCH_ADDSAUTHOR,
        MATCH_EXACT,
        "Exact Match except for square brackets",
        MATCH_EXACTADDSYEAR,
        MATCH_SAMEBUTABBREVIATED,
        MATCH_EXORSANCTIONINGOMITTED,
        MATCH_L,
        MATCH_L_EXACTYEAR,
        MATCH_SOWERBYEXACTYEAR,
        MATCH_ADDSINITIALEXACTYEAR,
        MATCH_DIFFERANDEXACTYEAR,
        MATCH_EXACTMISSINGYEAR,
    }
)
_PARTICLES = frozenset(
    {"de", "d'", "du", "da", "di", "van", "von", "der", "den", "la", "le", "dos", "des"}
)
SIMILARITY_THRESHOLD = 0.75
WEAK_THRESHOLD = 0.5


class Comparison(NamedTuple):
    match_type: str
    similarity: float = 0.0


def levenshtein(a: str, b: str) -> int:
    if len(a) < len(b):
        a, b = b, a
    previous = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        current = [i]
        for j, cb in enumerate(b, 1):
            current.append(min(previous[j] + 1, current[j - 1] + 1, previous[j - 1] + (ca != cb)))
        previous = current
    return previous[-1]


def string_similarity(one: str, two: str) -> float:
    longer, shorter = (two, one) if len(one) < len(two) else (one, two)
    if not longer:
        return 1.0
    return (len(longer) - levenshtein(longer, shorter)) / len(longer)


def similarity_of_author(one: str, other: str) -> float:
    return string_similarity(re.sub(r"[, ]", "", other.lower()), re.sub(r"[, ]", "", one.lower()))


def _alpha(text: str) -> str:
    return re.sub(r"[^A-Za-z]", "", text.lower())


def similarity_of_author_alpha(one: str, other: str) -> float:
    return string_similarity(_alpha(other), _alpha(one))


def similarity_of_year(one: str, other: str) -> float:
    return string_similarity(
        re.sub(r"[^0-9]", "", other.lower()), re.sub(r"[^0-9]", "", one.lower())
    )


def has_year(authorship: str | None) -> bool:
    return bool(
        authorship and re.fullmatch(r"(?s)(^|.*[^0-9]+)[12][0-9]{3}([^0-9]+.*|$)", authorship)
    )


def has_paren(authorship: str | None) -> bool:
    return bool(authorship) and re.sub(r"[^()]", "", authorship or "") == "()"


def is_plausible_author_match(match_type: str) -> bool:
    return match_type in _PLAUSIBLE


def known_abbreviation(one: str, other: str) -> bool:
    a = re.sub(r"[^A-Za-z'é]", "", one)
    b = re.sub(r"[^A-Za-z'é]", "", other)
    shorter, longer = (b, a) if len(b) < len(a) else (a, b)
    return (shorter, longer) in {
        ("Linne", "Linnaeus"),
        ("Linné", "Linnaeus"),
        ("Linnæus", "Linnaeus"),
        ("Linné", "Linnæus"),
        ("d'Orb.", "d'Orbigny"),
    }


def _strip_accents(value: str) -> str:
    decomposed = unicodedata.normalize("NFD", value)
    return "".join(c for c in decomposed if not unicodedata.category(c).startswith("M"))


def _transliterate_umlauts(value: str) -> str:
    for old, new in (("ü", "ue"), ("ö", "oe"), ("ä", "ae"), ("Ü", "Ue"), ("Ö", "Oe"), ("Ä", "Ae")):
        value = value.replace(old, new)
    return value


def _author_parts(authorship: str) -> list[tuple[str, str]]:
    text = re.sub(r"[()\[\]0-9]", " ", authorship)
    text = re.sub(r"\s+(&|and|et)\s+", ",", text).replace("&", ",").replace(";", ",")
    text = text.replace(".", ". ")
    parts: list[tuple[str, str]] = []
    for segment in text.split(","):
        surname = ""
        initials = ""
        for token in segment.strip().split():
            if re.fullmatch(r"[A-Z][a-z]?\.", token) and not surname:
                initials += token[0]
            elif token.lower() in _PARTICLES:
                continue
            else:
                surname = f"{surname} {token}" if surname else token
        if not surname and initials:
            surname = initials[-1] + "."
            initials = initials[:-1]
        if surname:
            parts.append((surname, initials))
    return parts


def _same_or_abbreviated(one: str, other: str) -> bool:
    a = _strip_accents(one).lower().strip()
    b = _strip_accents(other).lower().strip()
    if a.replace(".", "") == b.replace(".", ""):
        return True
    for first, second in ((a, b), (b, a)):
        if first.endswith("."):
            stem = first[:-1].replace(".", "")
            if (
                len(stem) >= 2
                and re.fullmatch(r"[a-z' -]+", stem)
                and second.replace(".", "").startswith(stem)
            ):
                return True
    return False


def _same_or_abbreviated_surname(one: str, other: str) -> bool:
    if _same_or_abbreviated(_strip_accents(one), _strip_accents(other)) or _same_or_abbreviated(
        _transliterate_umlauts(one), _transliterate_umlauts(other)
    ):
        return True
    one_words = re.split(r"\s+", one.strip())
    other_words = re.split(r"\s+", other.strip())
    if len(one_words) != len(other_words) and 1 in (len(one_words), len(other_words)):
        compound = one_words if len(one_words) > 1 else other_words
        for word in compound[:-1]:
            letters = sum(1 for c in word if c.isalpha())
            if not (word == word.lower() or letters >= 3) or word.endswith("."):
                return False
        return _same_or_abbreviated_surname(one_words[-1], other_words[-1])
    return False


def same_authors_abbreviated(one: str, other: str) -> bool:
    first, second = _author_parts(one), _author_parts(other)
    if not first or len(first) != len(second):
        return False
    for (surname_a, initials_a), (surname_b, initials_b) in zip(first, second, strict=True):
        if not _same_or_abbreviated_surname(surname_a, surname_b):
            return False
        if initials_a and initials_b and initials_a != initials_b:
            return False
        # a one letter abbreviation (L.) is ambiguous, handled elsewhere
        if bool(re.fullmatch(r"[A-Z]\.", surname_a)) != bool(re.fullmatch(r"[A-Z]\.", surname_b)):
            return False
    return True


def compare(an_author: str | None, to_other: str | None) -> Comparison:
    """Compare two authorship strings as the Java ICZN comparator does."""
    if an_author is None or to_other is None:
        return Comparison(MATCH_ERROR)
    if an_author == to_other or re.sub(r"[ .,]", "", an_author.lower()) == re.sub(
        r"[ .,]", "", to_other.lower()
    ):
        return Comparison(MATCH_EXACT, 1.0)
    if re.sub(r"[ \[\].,]", "", an_author.lower()) == re.sub(r"[ \[\].,]", "", to_other.lower()):
        return Comparison(MATCH_EXACT, 1.0)
    if not an_author and to_other:
        return Comparison(MATCH_ADDSAUTHOR)
    similarity = similarity_of_author(an_author, to_other)
    match = MATCH_AUTHSIMILAR if similarity > SIMILARITY_THRESHOLD else MATCH_DISSIMILAR
    alpha = similarity_of_author_alpha(an_author, to_other)
    alpha_and = similarity_of_author_alpha(
        an_author.replace("&", "and"), to_other.replace("&", "and")
    )
    year = similarity_of_year(an_author, to_other)
    paren_same = has_paren(an_author) == has_paren(to_other)
    if alpha == 1.0 and paren_same and year == 0.0:
        if has_year(an_author) and not has_year(to_other):
            match = MATCH_EXACTMISSINGYEAR
        if not has_year(an_author) and has_year(to_other):
            match = MATCH_EXACTADDSYEAR
    elif paren_same and alpha == 1.0 and year < 1.0:
        match = MATCH_EXACTDIFFERENTYEAR
    if paren_same and year == 1.0 and alpha > WEAK_THRESHOLD:
        match = MATCH_DIFFERANDEXACTYEAR if alpha_and == 1.0 else MATCH_WEAKEXACTYEAR
    if paren_same and year == 1.0 and alpha > SIMILARITY_THRESHOLD:
        match = MATCH_DIFFERANDEXACTYEAR if alpha_and == 1.0 else MATCH_SIMILAREXACTYEAR
    if paren_same and year == 1.0:
        test_one = re.sub(r"^\(", "", an_author, count=1)
        test_two = re.sub(r"^\(", "", to_other, count=1).replace(test_one, "")
        if re.fullmatch(r"[A-Z]\.([ ]?[A-Z]\.)? ", test_two):
            match = MATCH_ADDSINITIALEXACTYEAR
    if paren_same and year == 1.0 and alpha < 1.0:
        if "Sowerby," in an_author and "Sowerby I" in to_other:
            match = MATCH_SOWERBYEXACTYEAR
        if "L." in an_author and ("Lamarck" in to_other or "Linn" in to_other):
            match = MATCH_L_EXACTYEAR
    if (
        paren_same
        and year == 0.0
        and alpha < 1.0
        and "L." in an_author
        and ("Lamarck" in to_other or "Linn" in to_other)
    ):
        match = MATCH_L
    if (
        paren_same
        and year in (0.0, 1.0)
        and alpha < 1.0
        and known_abbreviation(an_author, to_other)
    ):
        if year == 0.0:
            if not has_year(an_author) and has_year(to_other):
                match = MATCH_EXACTADDSYEAR
        else:
            match = MATCH_SAMEBUTABBREVIATED
    same_years = year == 1.0 or (not has_year(an_author) and not has_year(to_other))
    if (
        paren_same
        and same_years
        and alpha < 1.0
        and not is_plausible_author_match(match)
        and same_authors_abbreviated(an_author, to_other)
    ):
        match = MATCH_SAMEBUTABBREVIATED
    if not paren_same and year == 1.0 and alpha == 1.0:
        match = MATCH_PARENTHESIESDIFFER
    if not paren_same and year < 1.0 and alpha == 1.0:
        match = MATCH_PARENYEARDIFFER
    return Comparison(match, similarity)
