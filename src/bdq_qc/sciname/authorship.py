"""Authorship comparison: a port of the Java ``AuthorNameComparator`` family.

The Taxon Tests of Step 12 compare the authorship of a record with that of an
authority's name usage. ``compare`` is the ICZN comparator (animals), ``compare_icnafp``
the ICNafp comparator (algae, fungi and plants), and ``comparator_code`` and
``compare_for`` choose between them as the Java ``authorNameComparatorFactory`` does:
ICNafp for dwc:kingdom Plantae or Fungi, or when the authorship has an ``ex`` or
sanctioning (``:``) author, otherwise ICZN. The match types are the Java
``NameComparison`` strings.

The ICNafp comparator, like the Java one, asks IPNI (``ipni.py``) whether two citations
are standard forms of the same author; where IPNI does not decide (unreachable, or neither
citation is a standard form) it uses the offline abbreviation rules.
"""

import re
import unicodedata
from typing import NamedTuple

from . import ipni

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
MATCH_STRONGDISSIMILAR = "Author Strongly Dissimilar"
MATCH_PARTSDIFFER = "Authorship botanical parts tokenize differently"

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
    remark: str = ""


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


# ---- ICNafp -------------------------------------------------------------------------

_KNOWN_ABBREVIATIONS = {
    "DC": "de Candolle",
    "Mendoza-García": "M Mendoza G",
    "L f": "C Linnaeus f",
    "Müll Arg": "J. Müller Arg",
    "Ruiz": "H Ruíz L",
    "Germ": "J N E Germain S-P",
    "Müll Berol": "K Müller Berol",
    "Chick": "J W Chickering, Jr",
    "Velez-Nauer": "C Vélez N",
    "Ibarra-Manr": "G Ibarra M",
    "Vera-Caletti": "P Vera C",
    "Cházaro": "M J Chazaro B",
    "Sahagun": "E Sahagún G",
    "Marrero Rodr": "A Marrero R",
    "Magalh": "C T Magalhães G",
    "Lucas Rodr": "R L Rodriguez C",
    "M Schultz": "Schultz, M",
    "Hechav": "L Hechavarría S",
    "FrancGut": "J A Francisco Gut",
    "Karnk": "A Karnkowska-Ish",
    "Sm": "J E Smith",
    "Hue": "A-M Hue",
    "Day": "M A Day",
    "Fr": "E M Fries",
}


def comparator_code(authorship: str | None, kingdom: str | None) -> str:
    """``"ICNafp"`` or ``"ICZN"``: the comparator the Java factory would choose."""
    if kingdom is not None and kingdom.lower() in ("plantae", "fungi"):
        return "ICNafp"
    if authorship is not None and (" ex " in authorship or ":" in authorship):
        animal = (
            re.fullmatch(r"[0-9]{4}", authorship) is not None
            or authorship.startswith("(")
            and authorship.endswith(")")
        )
        if not animal:
            return "ICNafp"
    return "ICZN"


def compare_for(taxon_authorship: str | None, other: str | None, kingdom: str | None) -> Comparison:
    """Compare the record's authorship with an authority's, using the comparator for the taxon."""
    if comparator_code(taxon_authorship, kingdom) == "ICNafp":
        return compare_icnafp(taxon_authorship, other)
    return compare(taxon_authorship, other)


def without_year(authorship: str) -> str:
    """Remove a year of publication: ``L. (1753)`` gives ``L.``, ``F.Muell., 1859`` ``F.Muell.``."""
    text = re.sub(r"\s*\(\s*1[5-9][0-9]{2}\s*\)", "", authorship)
    text = re.sub(r",?\s*\b1[5-9][0-9]{2}\b", "", text)
    return re.sub(r"\s+", " ", text).strip()


def _java_split(text: str, separator: str) -> list[str]:
    parts = text.split(separator)
    while parts and parts[-1] == "":
        parts.pop()
    return parts or [text]


def tokenize_authorship(authorship: str | None) -> list[str]:
    """Split a botanical authorship on parenthetical, ex and sanctioning authors."""
    if not authorship:
        return []
    bits: list[str] = []
    if re.fullmatch(r"(?s)\(.*\).+", authorship):
        parts = _java_split(authorship, ")")
        bits.append(re.sub(r"^\(", "", parts[0], count=1))
        bits.append(parts[1] if len(parts) > 1 else "")
    else:
        bits.append(authorship)
    sub_bits: list[str] = []
    for bit in bits:
        if " ex " in bit:
            ex_bits = bit.split(" ex ")
            sub_bits.extend(ex_bits[:2])
        else:
            sub_bits.append(bit)
    result: list[str] = []
    for bit in sub_bits:
        if ":" in bit:
            colon_bits = bit.split(":")
            result.extend(colon_bits[:2])
        else:
            result.append(bit)
    return [bit.strip() for bit in result]


def known_match(one: str, other: str) -> bool:
    """A name and its unusual standard abbreviation (``DC.`` for de Candolle)."""
    m1 = _KNOWN_ABBREVIATIONS.get(one.replace(".", ""))
    m2 = _KNOWN_ABBREVIATIONS.get(other.replace(".", ""))
    return (m1 is not None and m1 == other) or (m2 is not None and m2 == one)


def extract_initials(name: str) -> str:
    spaced = name.replace(".", ". ")
    return "".join(
        re.sub(r"[^A-Z]", "", m.group()) for m in re.finditer(r"(^| |\()[A-Z]\.", spaced)
    )


def initials_are_different(one: str, other: str) -> bool:
    first, second = extract_initials(one), extract_initials(other)
    return first != second and len(first) == len(second) and len(first) > 0


def shorter_but_not_abbreviation(one: str, other: str) -> bool:
    shorter, longer = (other, one) if len(one) > len(other) else (one, other)
    return len(shorter) < len(longer) and not shorter.endswith(".") and "." not in longer


def compare_same_or_starts_with(one: str, other: str) -> bool:
    if one == other:
        return True
    shorter, longer = (other, one) if len(one) > len(other) else (one, other)
    result = longer.replace(".", "").startswith(shorter.replace(".", ""))
    if known_match(shorter.replace(".", ""), longer.replace(".", "")):
        result = True
    if shorter.replace(".", "") == "L" and longer == "Lamarck":
        result = False
    return result


def _strip_single_letters(bit: str) -> str:
    if not re.fullmatch(r"[A-Z]", bit.strip()):
        bit = re.sub(r"^[A-Z] ", " ", bit)
        bit = re.sub(r" [A-Z] ", " ", bit)
        bit = re.sub(r" [A-Z]$", " ", bit)
    return bit


def matched_on_words_in_tokens(one: str, other: str) -> bool:
    """Each part (parenthetical, ex, sanctioning author) is the same or an abbreviation."""
    first, second = tokenize_authorship(one), tokenize_authorship(other)
    if len(first) != len(second):
        return False
    mismatch = False
    for bit_a, bit_b in zip(first, second, strict=True):
        if shorter_but_not_abbreviation(bit_a, bit_b):
            mismatch = True
        if bit_a == bit_b:
            continue
        if initials_are_different(bit_a, bit_b):
            mismatch = True
        bit_a = re.sub(r"[^A-Za-z :]", " ", bit_a)
        bit_b = re.sub(r"[^A-Za-z :]", " ", bit_b)
        if (bit_a.strip() == "L" and bit_b == "Lamarck") or (
            bit_a.strip() == "Lamarck" and bit_b == "L"
        ):
            mismatch = True
        bit_a = _strip_single_letters(bit_a).strip().replace("  ", " ").strip()
        bit_b = _strip_single_letters(bit_b).strip().replace("  ", " ").strip()
        if known_match(bit_a, bit_b):
            continue
        words_a, words_b = bit_a.split(" "), bit_b.split(" ")
        if len(words_a) != len(words_b):
            mismatch = True
        else:
            for word_a, word_b in zip(words_a, words_b, strict=True):
                if not compare_same_or_starts_with(word_a, word_b):
                    mismatch = True
    return not mismatch


def authors_in_part(part: str) -> list[str]:
    pieces = re.split(r"\s*(?:&|,|;|\s+et\s+)\s*", part.strip())
    return [piece.strip() for piece in pieces if piece.strip()]


def _surname_agrees(author: ipni.IPNIAuthor, citation: str) -> bool | None:
    parts = _author_parts(citation)
    if len(parts) != 1:
        return False
    surname, initials = parts[0]
    if surname.endswith("."):
        # an abbreviation that is not a standard form in IPNI: IPNI does not decide
        return None
    if initials and author.forename and initials[0].upper() != author.forename[0].upper():
        return False
    return _same_or_abbreviated_surname(surname, author.surname)


def ipni_same_author(one: str, other: str) -> bool | None:
    """Do both citations name one IPNI author? None if IPNI does not decide."""
    first, second = ipni.lookup_standard_form(one), ipni.lookup_standard_form(other)
    if first is not None and second is not None:
        return first.id == second.id
    if first is not None:
        return _surname_agrees(first, other)
    if second is not None:
        return _surname_agrees(second, one)
    return None


def same_authors_botanical(one: str, other: str) -> bool:
    """Same authors by IPNI standard forms where IPNI decides, else allowing abbreviation."""
    first, second = authors_in_part(one), authors_in_part(other)
    if not first or len(first) != len(second):
        return False
    for a, b in zip(first, second, strict=True):
        decided = ipni_same_author(a, b)
        if decided is not None:
            if not decided:
                return False
        elif not same_authors_abbreviated(a, b):
            return False
    return True


def ipni_contradiction(one: str, other: str) -> str | None:
    """Why IPNI shows corresponding authors of two parts to be different people, if it does."""
    first, second = authors_in_part(one), authors_in_part(other)
    if len(first) != len(second):
        return None
    for a, b in zip(first, second, strict=True):
        if ipni_same_author(a, b) is False:
            x, y = ipni.lookup_standard_form(a), ipni.lookup_standard_form(b)
            return (
                f"Different authors by IPNI standard forms: {a}"
                + (f" is {_describe(x)}" if x else "")
                + f"; {b}"
                + (f" is {_describe(y)}" if y else "")
            )
    return None


def _describe(author: ipni.IPNIAuthor) -> str:
    return f"{author.standard_form} ({author.forename} {author.surname}, ipni:{author.id})"


def without_ex_and_sanctioning_authors(authorship: str) -> str:
    """``Planch. ex F.Muell.`` gives ``F.Muell.``; ``(Pers. : Fr.) P.Kumm.`` ``(Pers.) P.Kumm.``."""
    result = re.sub(r"\s*:\s*[^()]*", "", authorship)
    result = re.sub(r"(^|\(|\)\s*)[^()]*?\s+ex\.?\s+", r"\1", result)
    return re.sub(r"\s+", " ", result).strip()


def same_or_abbreviated_parts(one: str, other: str) -> bool:
    if re.sub(r"[ .,]", "", one.lower()) == re.sub(r"[ .,]", "", other.lower()):
        return True
    if (
        has_paren(one) != has_paren(other)
        or (" ex " in one) != (" ex " in other)
        or (":" in one) != (":" in other)
    ):
        return False
    first, second = tokenize_authorship(one), tokenize_authorship(other)
    if len(first) != len(second):
        return False
    return all(same_authors_botanical(a, b) for a, b in zip(first, second, strict=True))


def compare_icnafp(an_author: str | None, to_other: str | None) -> Comparison:
    """Compare two authorships as the Java ICNafp comparator does with its IPNI lookups."""
    if an_author is None or to_other is None:
        return Comparison(MATCH_ERROR)
    if without_year(an_author) != an_author.strip() or without_year(to_other) != to_other.strip():
        return compare_icnafp(without_year(an_author), without_year(to_other))
    if an_author == to_other or re.sub(r"[ .,]", "", an_author.lower()) == re.sub(
        r"[ .,]", "", to_other.lower()
    ):
        return Comparison(MATCH_EXACT, 1.0)
    similarity = similarity_of_author(an_author, to_other)
    if len(an_author) == 0 and len(to_other) > 0:
        return Comparison(MATCH_ADDSAUTHOR, similarity)
    if similarity > SIMILARITY_THRESHOLD:
        match = MATCH_AUTHSIMILAR
    elif similarity > WEAK_THRESHOLD:
        match = MATCH_DISSIMILAR
    else:
        match = MATCH_STRONGDISSIMILAR
    alpha = similarity_of_author_alpha(an_author, to_other)
    paren_same = has_paren(an_author) == has_paren(to_other)
    bits_a, bits_b = tokenize_authorship(an_author), tokenize_authorship(to_other)
    if len(bits_a) != len(bits_b):
        match = MATCH_PARTSDIFFER
    elif matched_on_words_in_tokens(an_author, to_other):
        match = MATCH_SAMEBUTABBREVIATED
    if (
        (" ex " in an_author and " ex " not in to_other)
        or (":" in an_author and ":" not in to_other)
        or ("(" in an_author and "(" not in to_other)
    ):
        match = MATCH_PARTSDIFFER
    if not paren_same and alpha == 1.0:
        match = MATCH_PARENTHESIESDIFFER
    if (
        paren_same
        and not is_plausible_author_match(match)
        and len(bits_a) == len(bits_b)
        and (" ex " in an_author) == (" ex " in to_other)
        and (":" in an_author) == (":" in to_other)
        and all(same_authors_botanical(a, b) for a, b in zip(bits_a, bits_b, strict=True))
    ):
        match = MATCH_SAMEBUTABBREVIATED
    remark = ""
    if match == MATCH_SAMEBUTABBREVIATED and len(bits_a) == len(bits_b):
        for a, b in zip(bits_a, bits_b, strict=True):
            contradiction = ipni_contradiction(a, b)
            if contradiction is not None:
                match, remark = MATCH_DISSIMILAR, contradiction
                break
    core_a = without_ex_and_sanctioning_authors(an_author)
    core_b = without_ex_and_sanctioning_authors(to_other)
    has_optional_a = core_a != re.sub(r"\s+", " ", an_author.strip())
    has_optional_b = core_b != re.sub(r"\s+", " ", to_other.strip())
    if (
        not is_plausible_author_match(match)
        and has_optional_a != has_optional_b
        and same_or_abbreviated_parts(core_a, core_b)
    ):
        match = MATCH_EXORSANCTIONINGOMITTED
    return Comparison(match, similarity, remark)
