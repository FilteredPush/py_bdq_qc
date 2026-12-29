"""Port of the GBIF name parser's scientific-name parsing (version 3.8.5).

The Java reference implementation of ``VALIDATION_POLYNOMIAL_CONSISTENT`` (sci_name_qc)
delegates to ``NameParserGBIF.parse(name, Rank.UNRANKED, null)`` and reads the genus, specific
epithet, infraspecific epithet, uninomial and rank of the result.  This module reproduces that
computation: the ``ParsingJob`` pipeline (pre-cleaning, special cases, the incremental
normalisation, the main ``NAME_PATTERN`` match and the rank logic).  Only what can change those
five fields is ported: authorship splitting, name types, warnings and nomenclatural codes are
not, which is not observable through the Polynomial Test.

The regular expressions are the Java ones, generated into ``_gbif_data`` and translated at first
use to Python ``re`` (ASCII mode, matching Java 21's ``\\b``/``\\w``/``\\s``/CASE_INSENSITIVE):
``\\p{Lu}``/``\\p{Ll}`` become explicit ranges, ``.`` and ``$`` get Java's line-terminator
semantics, and the variable-width negative lookbehind of the epithet pattern is split into one
fixed-width lookbehind per alternative.  Differences remain where Python's Unicode database
differs from Java's, and Python has no per-parse timeout (Java abandons a parse after one
second, which the Test treats like an unparsable name).
"""

from __future__ import annotations

import html.entities
import re
import unicodedata
from dataclasses import dataclass
from functools import cache
from typing import NamedTuple

from . import _gbif_data as D


class UnparsableName(Exception):
    """The name cannot be represented as a parsed name (Java ``UnparsableNameException``)."""


@dataclass
class ParsedName:
    """The fields of the Java ``ParsedName`` that the Polynomial Test reads, plus parse state."""

    rank: str = "UNRANKED"
    genus: str | None = None
    uninomial: str | None = None
    infrageneric: str | None = None
    specific: str | None = None
    infraspecific: str | None = None
    cultivar: str | None = None
    phrase: str | None = None
    voucher: str | None = None
    code: str | None = None
    authorship: str | None = None
    unparsed: str | None = None

    def __setattr__(self, name: str, value: object) -> None:
        # the Java setters of the name parts drop a leading hybrid marker
        if name in _HYBRID_STRIPPED and isinstance(value, str) and value.startswith("×"):
            value = value[1:]
        super().__setattr__(name, value)


_HYBRID_STRIPPED = frozenset({"genus", "uninomial", "infrageneric", "specific", "infraspecific"})


class _Rank(NamedTuple):
    name: str
    supraspecific: bool
    species_or_below: bool
    infrageneric_strictly: bool
    infrageneric: bool
    infraspecific: bool
    infrasubspecific: bool
    uncomparable: bool
    other_or_unranked: bool
    cultivar: bool
    code: str | None


def _make_rank(row: tuple[object, ...]) -> _Rank:
    flags = [bool(x) for x in row[2:11]]
    code = row[11]
    return _Rank(
        str(row[0]),
        flags[0],
        flags[1],
        flags[2],
        flags[3],
        flags[4],
        flags[5],
        flags[6],
        flags[7],
        flags[8],
        code if isinstance(code, str) else None,
    )


_RANKS: dict[str, _Rank] = {str(r[0]): _make_rank(r) for r in D.RANKS}
_MARKER_MAP = dict(D.MARKER_MAPS["ALL"])
_DIVISION2PHYLUM = {
    "SUPERDIVISION": "SUPERPHYLUM",
    "DIVISION": "PHYLUM",
    "SUBDIVISION": "SUBPHYLUM",
    "INFRADIVISION": "INFRAPHYLUM",
}

# ---- Java string and regex emulation -------------------------------------------------------

_JAVA_WS_EXTRA = frozenset("\t\n\x0b\x0c\r\x1c\x1d\x1e\x1f")
_NO_BREAK_SPACES = frozenset("\u00a0\u2007\u202f")
_EOL = r"(?=(?:\r\n|[\n\r\u0085\u2028\u2029])?\Z)"
_DOT = r"[^\n\r\u0085\u2028\u2029]"
_LOOKBEHIND_WORDS = (
    r"(?<!(?:\b(?:ex|l[ae]|v[ao]n|fil|filius|hort|jun|junior|sen|senior)\.?"
    r"|\b(?:aff|and|cf|des|from|ms|of|the|where)"
    r"|bacilliform|coliform|coryneform|cytoform|chemoform|biovar|serovar|genomovar|agamovar"
    r"|cultivar|genotype|serotype|subtype|ribotype|isolate))"
)


def _is_java_whitespace(c: str) -> bool:
    if c in _JAVA_WS_EXTRA:
        return True
    return unicodedata.category(c) in ("Zs", "Zl", "Zp") and c not in _NO_BREAK_SPACES


def _java_trim(s: str) -> str:
    """``String.trim()``: strips characters up to U+0020."""
    start, end = 0, len(s)
    while start < end and s[start] <= " ":
        start += 1
    while end > start and s[end - 1] <= " ":
        end -= 1
    return s[start:end]


def _is_blank(s: str | None) -> bool:
    return s is None or all(_is_java_whitespace(c) for c in s)


def _trim_to_null(s: str | None) -> str | None:
    if s is None:
        return None
    s = _java_trim(s)
    return s or None


_UNALLOWED_ENDINGS = (
    *("bacilliform", "coliform", "coryneform", "cytoform", "chemoform", "biovar", "serovar"),
    *("genomovar", "agamovar", "cultivar", "genotype", "serotype", "subtype", "ribotype"),
    "isolate",
)


def _lookbehind_alternatives() -> str:
    words = ("ex", "l[ae]", "v[ao]n", "fil", "filius", "hort", "jun", "junior", "sen", "senior")
    parts = [f"(?<!\\b{w})(?<!\\b{w}\\.)" for w in words]
    parts += [
        f"(?<!\\b{w})" for w in ("aff", "and", "cf", "des", "from", "ms", "of", "the", "where")
    ]
    ends = _UNALLOWED_ENDINGS
    parts += [f"(?<!{w})" for w in ends]
    return "".join(parts)


@cache
def _category_ranges(category: str) -> str:
    out: list[str] = []
    start = prev = -2
    for cp in range(0x110000):
        if unicodedata.category(chr(cp)) == category:
            if cp == prev + 1:
                prev = cp
                continue
            if start >= 0:
                out.append(_range(start, prev))
            start = prev = cp
    out.append(_range(start, prev))
    return "".join(out)


def _range(a: int, b: int) -> str:
    return _esc_class(chr(a)) if a == b else f"{_esc_class(chr(a))}-{_esc_class(chr(b))}"


def _esc_class(c: str) -> str:
    return "\\" + c if c in "[]\\^-&|~" else c


def _property(name: str) -> str:
    if name not in ("Lu", "Ll"):
        raise ValueError(f"unsupported property {name}")
    return _category_ranges(name)


def _translate_class(java: str, i: int) -> tuple[str, int]:
    """Translate the character class starting at ``java[i] == '['``."""
    i += 1
    negate = java[i] == "^"
    if negate:
        i += 1
    atoms: list[tuple[str, str]] = []  # (kind, text): lit (single char or escape), prop
    first = True
    while True:
        c = java[i]
        if c == "]" and not first:
            i += 1
            break
        first = False
        if c == "\\":
            n = java[i + 1]
            if n in "pP":
                end = java.index("}", i)
                atoms.append(("prop", _property(java[i + 3 : end])))
                i = end + 1
            else:
                atoms.append(("esc", java[i : i + 2]))
                i += 2
        elif c == "[":
            raise ValueError("nested character class")
        else:
            atoms.append(("lit", c))
            i += 1
    out: list[str] = []
    k = 0
    while k < len(atoms):
        kind, text = atoms[k]
        if kind == "prop":
            out.append(text)
            k += 1
            continue
        if k + 2 < len(atoms) and atoms[k + 1] == ("lit", "-") and atoms[k + 2][0] != "prop":
            hi = atoms[k + 2][1]
            out.append(f"{_atom(kind, text)}-{_atom(atoms[k + 2][0], hi)}")
            k += 3
            continue
        out.append(_atom(kind, text))
        k += 1
    return "[" + ("^" if negate else "") + "".join(out) + "]", i


def _atom(kind: str, text: str) -> str:
    return text if kind == "esc" else _esc_class(text)


def translate_regex(java: str) -> str:
    """Translate a Java regular expression of the name parser to Python ``re`` syntax."""
    java = java.replace(_LOOKBEHIND_WORDS, _lookbehind_alternatives())
    java = java.replace("(?<=forma? )", "(?:(?<=form )|(?<=forma ))")
    out: list[str] = []
    i = 0
    while i < len(java):
        c = java[i]
        if c == "\\":
            n = java[i + 1]
            if n in "pP":
                end = java.index("}", i)
                out.append(f"[{_property(java[i + 3 : end])}]")
                i = end + 1
            else:
                out.append(java[i : i + 2])
                i += 2
        elif c == "[":
            text, i = _translate_class(java, i)
            out.append(text)
        elif c == ".":
            out.append(_DOT)
            i += 1
        elif c == "$":
            out.append(_EOL)
            i += 1
        else:
            out.append(c)
            i += 1
    return "".join(out)


@cache
def _pattern(name: str) -> re.Pattern[str]:
    flags, java = D.PATTERNS[name]
    return re.compile(translate_regex(java), re.ASCII | (re.IGNORECASE if flags & 2 else 0))


def _expand(template: str, m: re.Match[str]) -> str:
    """Java ``Matcher.appendReplacement`` expansion of ``$n`` and ``\\x``."""
    out: list[str] = []
    i = 0
    ngroups = m.re.groups
    while i < len(template):
        c = template[i]
        if c == "\\":
            i += 1
            if i >= len(template):
                raise ValueError("character to be escaped is missing")
            out.append(template[i])
            i += 1
        elif c == "$":
            i += 1
            if i >= len(template) or not template[i].isdigit() or not template[i].isascii():
                raise ValueError("illegal group reference")
            num = int(template[i])
            if num > ngroups:
                raise ValueError(f"no group {num}")
            i += 1
            while i < len(template) and template[i].isascii() and template[i].isdigit():
                nxt = num * 10 + int(template[i])
                if nxt > ngroups:
                    break
                num = nxt
                i += 1
            g = m.group(num)
            if g is not None:
                out.append(g)
        else:
            out.append(c)
            i += 1
    return "".join(out)


def _replace(name: str, text: str, template: str, count: int = 0) -> str:
    return _pattern(name).sub(lambda m: _expand(template, m), text, count=count)


def _find(name: str, text: str) -> re.Match[str] | None:
    return _pattern(name).search(text)


_HTML_ENTITY = re.compile(r"&(?:#([xX][0-9a-fA-F]+|[0-9]+)|([A-Za-z][A-Za-z0-9]*));")


def _unescape_html4(text: str) -> str:
    def repl(m: re.Match[str]) -> str:
        num, ent = m.group(1), m.group(2)
        if num is not None:
            value = int(num[1:], 16) if num[0] in "xX" else int(num)
            return chr(value)
        cp = html.entities.name2codepoint.get(ent)
        return m.group(0) if cp is None else chr(cp)

    return _HTML_ENTITY.sub(repl, text)


def _replace_homoglyphs(text: str, keep: str) -> str:
    out: list[str] = []
    for ch in text:
        cp = ord(ch)
        if ch in keep:
            out.append(ch)
        elif cp in D.HYPHEN_HOMOGLYPHS:
            out.append("-")
        else:
            out.append(D.HOMOGLYPHS.get(cp, ch))
    return "".join(out)


def pre_clean(name: str) -> str:
    """Careful cleaning that tries to keep all parsable name parts (``ParsingJob.preClean``)."""
    m = _find("XML_ENTITY_STRIP", name)
    if m:
        name = _replace("XML_ENTITY_STRIP", name, "&$1;")
    name = _unescape_html4(name)
    name = _replace("AMPERSAND_ENTITY", name, "&")
    name = _replace("XML_TAGS", name, "")
    name = _replace_homoglyphs(name, "⍺").replace("¡", "i")
    name = _java_trim(name)
    for q in ('"', "'", '"', "'"):
        idx = 0
        while idx < len(name) and (name[idx] == q or _is_java_whitespace(name[idx])):
            idx += 1
        if idx > 0:
            end = 0
            while name[len(name) - 1 - end] == q and (len(name) - idx - end) > 0:
                end += 1
            name = name[idx : len(name) - end]
    name = _replace("NORM_WHITESPACE", name, " ")
    name = _replace("NORM_APOSTROPHES", name, "'")
    return _java_trim(name)


# ---- Rank helpers ---------------------------------------------------------------------------

_NORMALIZE_RANK_MARKER = re.compile(r"(?:[._ -]+|\b(?:notho|agamo))", re.ASCII)


def infer_rank_from_marker(marker: str | None) -> str | None:
    if marker is None:
        return None
    return _MARKER_MAP.get(_NORMALIZE_RANK_MARKER.sub("", marker.lower()))


def _parse_rank(marker: str | None) -> str | None:
    return infer_rank_from_marker(_trim_to_null(marker))


@cache
def _suffixes(code: str | None) -> tuple[tuple[str, str], ...]:
    return D.SUFFIX_MAPS["GLOBAL"] if code is None else D.SUFFIX_MAPS.get(code, ())


def _infer_rank_from_name(pn: ParsedName) -> str:
    if pn.infraspecific is not None:
        return "INFRASPECIFIC_NAME"
    if pn.specific is not None:
        return "SPECIES"
    if pn.infrageneric is not None:
        return "INFRAGENERIC_NAME"
    if pn.uninomial is not None:
        for suffix, rank in _suffixes(pn.code):
            if pn.uninomial.endswith(suffix):
                return rank
    return "UNRANKED"


# ---- The parsing job ------------------------------------------------------------------------


class _Job:
    def __init__(self, scientific_name: str) -> None:
        self.scientific_name = scientific_name
        self.pn = ParsedName()
        self.ignore_authorship = False
        self.cleaned = pre_clean(scientific_name)
        self.name = self.cleaned

    def unparsable(self) -> UnparsableName:
        return UnparsableName(self.scientific_name)

    def run(self) -> ParsedName:
        if not self.special_cases():
            self.parse()
        return self.pn

    def set_rank(self, marker: str | None, force: bool = False) -> None:
        rank = _parse_rank(marker)
        if rank is None or _RANKS[rank].other_or_unranked:
            return
        assert marker is not None
        if force:
            self.pn.rank = rank
        else:
            self.set_rank_if_not_contradicting(rank)
        if marker.lower().startswith("subsp"):
            self.pn.code = "BOTANICAL"

    def set_rank_if_not_contradicting(self, rank: str) -> None:
        current = self.pn.rank
        if not _RANKS[current].uncomparable:
            return
        new = _RANKS[rank]
        if current == "INFRAGENERIC_NAME" and not new.infrageneric_strictly:
            return
        if current in ("INFRAGENERIC_NAME", "INFRASPECIFIC_NAME") and not new.infraspecific:
            return
        if (
            current in ("INFRAGENERIC_NAME", "INFRASPECIFIC_NAME", "INFRASUBSPECIFIC_NAME")
            and not new.infrasubspecific
        ):
            return
        self.pn.rank = rank

    def determine_rank(self) -> None:
        pn = self.pn
        if _RANKS[pn.rank].other_or_unranked:
            pn.rank = _infer_rank_from_name(pn)
        if pn.rank in _DIVISION2PHYLUM and pn.code != "ZOOLOGICAL":
            pn.rank = _DIVISION2PHYLUM[pn.rank]

    def special_cases(self) -> bool:
        pn, name = self.pn, self.name
        m = _find("OTU_PATTERN", name)
        if m:
            pn.uninomial = m.group(1).upper()
            pn.rank = "UNRANKED"
            return True
        if _find("GTDB_MONOMIAL_PATTERN", name):
            pn.uninomial = name
            pn.rank = "UNRANKED"
            return True
        m = _find("GTDB_BINOMIAL_PATTERN", name)
        if m:
            pn.genus = m.group(1)
            pn.specific = m.group(2)
            pn.rank = "SPECIES"
            return True
        m = _find("BOLD_PLACEHOLDERS", name)
        if m:
            pn.uninomial = m.group(1)
            pn.phrase = m.group(2)
            self.determine_rank()
            return True
        m = _find("UNPARSABLE_GROUP", name)
        if m:
            if m.group(2) is not None:
                pn.genus = m.group(1)
                pn.specific = _java_trim(m.group(2))
                pn.rank = "SPECIES_AGGREGATE"
                return True
            raise self.unparsable()
        return False

    def is_phrase_name(self) -> bool:
        pn = self.pn
        return bool(pn.phrase) and bool(pn.voucher)

    def has_name(self) -> bool:
        pn = self.pn
        return any(
            x is not None
            for x in (
                pn.uninomial,
                pn.genus,
                pn.infrageneric,
                pn.specific,
                pn.infraspecific,
                pn.phrase,
                pn.cultivar,
            )
        )

    def is_indetermined(self) -> bool:
        pn = self.pn
        if self.is_phrase_name():
            return False
        r = _RANKS[pn.rank]
        return (
            (
                r.infrageneric_strictly
                and pn.uninomial is None
                and pn.infrageneric is None
                and pn.specific is None
            )
            or (r.species_or_below and not r.cultivar and pn.specific is None)
            or (r.infraspecific and not r.cultivar and pn.infraspecific is None)
            or (r.cultivar and pn.cultivar is None)
        )

    def parse(self) -> None:
        pn = self.pn
        m = _find("EXTINCT_PATTERN", self.name)
        if m:
            self.name = _replace("EXTINCT_PATTERN", self.name, "", 1)

        m = _find("IS_CANDIDATUS_QUOTE_PATTERN", self.scientific_name)
        if m:
            self.name = _replace("IS_CANDIDATUS_QUOTE_PATTERN", self.scientific_name, m.group(2), 1)

        self.preparse_nom_ref()
        self.name = _replace("TYPE_TO_VAR", self.name, "$1var")

        infraspec_epithet: str | None = None
        m = _find("INFRASPEC_UPPER", self.name)
        if m:
            infraspec_epithet = m.group(1)
            self.name = _replace("INFRASPEC_UPPER", self.name, "vulgaris", 1)

        self.remove_placeholder_author()
        if _find("REMOVE_PLACEHOLDER_INFRAGENERIC", self.name):
            self.name = _replace("REMOVE_PLACEHOLDER_INFRAGENERIC", self.name, "", 1)

        if _find("PLACEHOLDER_GENUS", self.name):
            self.name = _replace("PLACEHOLDER_GENUS", self.name, "? ", 1)

        if _find("PLACEHOLDER", self.name) or _find("INFORMAL_UNPARSABLE", self.name):
            raise self.unparsable()
        if _find("IS_VIRUS_PATTERN", self.name) or _find(
            "IS_VIRUS_PATTERN_CASE_SENSITIVE", self.name
        ):
            raise self.unparsable()

        m = _find("PHRASE_NAME", self.name)
        if m:
            self.name = m.group(1)
            rank = infer_rank_from_marker(m.group(2))
            if rank is None:
                raise self.unparsable()
            pn.rank = rank
            pn.phrase = _strip_surround(m.group(3), "'", "'")
            pn.voucher = m.group(4)

        self.name = self.normalize(self.name)
        if _is_blank(self.name):
            raise self.unparsable()

        m = _find("FAMILY_PREFIX", self.name)
        if m:
            self.name = _replace("FAMILY_PREFIX", self.name, "$1", 1)

        m = _find("SUPRA_RANK_PREFIX", self.name)
        if m:
            rank = _MARKER_MAP.get(m.group(1).replace(".", ""))
            if rank is None:
                raise self.unparsable()
            pn.rank = rank
            self.name = _replace("SUPRA_RANK_PREFIX", self.name, "", 1)

        m = _find("CULTIVAR_GROUP", self.name)
        if m:
            pn.cultivar = m.group(1)
            group = m.group(2)
            self.name = _replace("CULTIVAR_GROUP", self.name, " ", 1)
            pn.rank = "GREX" if group.lower() in ("grex", "gx") else "CULTIVAR_GROUP"
        m = _find("CULTIVAR", self.name)
        if m:
            pn.cultivar = m.group(2)
            self.name = _replace("CULTIVAR", self.name, "$1", 1)
            pn.rank = "CULTIVAR"

        if _find("NO_LETTERS", self.name):
            raise self.unparsable()
        if _find("HYBRID_FORMULA_PATTERN", self.name):
            raise self.unparsable()

        m = _find("IS_CANDIDATUS_PATTERN", self.name)
        if m:
            self.name = _replace("IS_CANDIDATUS_PATTERN", self.name, "", 1)

        self.extract_nom_status()

        epithet: str | None = None
        m = _find("MANUSCRIPT_NAMES", self.name)
        if m:
            epithet = m.group(0)
            self.set_rank(m.group(1).replace("indet", "sp"))
            self.name = _replace("MANUSCRIPT_NAMES", self.name, "", 1)

        m = _find("STRAIN", self.name)
        if m:
            self.name = _replace("STRAIN", self.name, m.group(1), 1)
            # the phrase is only recorded for informal names

        self.extract_sec_reference()

        m = _find("RANK_MARKER_AT_END", self.name)
        if m and not _find("FILIUS_AT_END", self.name):
            self.ignore_authorship = True
            if pn.cultivar is None:
                self.set_rank(m.group(2))
            self.name = _replace("RANK_MARKER_AT_END", self.name, "")

        self.extract_published_in()

        m = _find("ABREV_AUTHOR_PREFIXES", self.name)
        if m:
            self.name = _pattern("ABREV_AUTHOR_PREFIXES").sub(
                lambda mm: _expand(mm.group(2), mm), self.name
            )

        m = _find("REMOVE_INTER_RANKS", self.name)
        if m:
            self.name = _replace("REMOVE_INTER_RANKS", self.name, "$2", 1)

        preparsing_rank = pn.rank

        senior_species = False
        m = _find("SENIOR_EPITHET", self.name)
        if m:
            self.name = _replace("SENIOR_EPITHET", self.name, "$1 zenior", 1)
            senior_species = True

        name_strongly = self.normalize_strong(self.name)
        if _is_blank(name_strongly):
            if self.has_name():
                return
            raise self.unparsable()

        if not self.parse_normalised_name(name_strongly):
            raise self.unparsable()

        if senior_species:
            pn.specific = "senior"
        if epithet is not None:
            if pn.specific is None:
                pn.specific = epithet
            else:
                pn.infraspecific = epithet
        if infraspec_epithet is not None:
            pn.infraspecific = infraspec_epithet
        if preparsing_rank != "UNRANKED":
            pn.rank = preparsing_rank
        self.determine_rank()

    def preparse_nom_ref(self) -> None:
        for pat in ("NOM_REFS", "NOM_REF_VOLUME"):
            if _find(pat, self.name):
                self.name = _replace(pat, self.name, "", 1)
                return

    def remove_placeholder_author(self) -> None:
        m = _find("BAD_AUTHORSHIP", self.name)
        if m and len(m.group(0)) > 2:
            self.name = _replace("BAD_AUTHORSHIP", self.name, " $1", 1)

    def extract_sec_reference(self) -> None:
        if _find("EXTRACT_SENSU", self.name):
            self.name = _replace("EXTRACT_SENSU", self.name, "", 1)

    def extract_published_in(self) -> None:
        m = _find("REPL_IN_REF", self.name)
        if m:
            self.name = _replace("REPL_IN_REF", self.name, m.group(3), 1)

    def extract_nom_status(self) -> None:
        pat = _pattern("EXTRACT_NOMSTATUS")
        out: list[str] = []
        last = 0
        found = False
        for m in pat.finditer(self.name):
            note = _trim_to_null(m.group(1))
            if note is None:
                continue
            found = True
            out.append(self.name[last : m.start()])
            out.append(" ")
            last = m.end()
            rm = _find("NOV_RANK_MARKER", note)
            if rm:
                self.set_rank(rm.group(1), True)
        if found:
            out.append(self.name[last:])
            self.name = "".join(out)

    def normalize(self, name: str) -> str:
        if _find("FORM_SPECIALIS", name):
            name = _replace("FORM_SPECIALIS", name, "fsp")
        if _find("SENSU_LATU", name):
            name = _replace("SENSU_LATU", name, "sl")
        name = _replace("NORM_YEAR", name, "$1")
        if _find("NORM_IMPRINT_YEAR", name):
            name = _replace("NORM_IMPRINT_YEAR", name, "$1")
        name = _replace("REPL_UNDERSCORE", name, " ")
        name = _replace("NORM_PUNCTUATIONS", name, "$1")
        name = _replace("NORM_AND", name, "&")
        if _find("COMMA_AFTER_BASYEAR", name):
            name = _replace("COMMA_AFTER_BASYEAR", name, "$1)", 1)
        name = _replace("NORM_BRACKETS_OPEN", name, "$1")
        name = _replace("NORM_BRACKETS_CLOSE", name, "$1")
        name = _replace("NORM_HYBRID_HOMOGLYPHS", name, "×")
        if _find("NORM_HYBRIDS_GENUS", name):
            name = _replace("NORM_HYBRIDS_GENUS", name, "×$1", 1)
        if _find("NORM_HYBRIDS_EPITH", name):
            name = _replace("NORM_HYBRIDS_EPITH", name, "$1 ×$2", 1)
        if _find("NORM_HYBRIDS_FORMULA", name):
            name = _replace("NORM_HYBRIDS_FORMULA", name, " × ")
        if _find("NORM_ANON", name):
            name = _replace("NORM_ANON", name, "Anon.", 1)
        name = _pattern("NORM_UPPERCASE_WORDS").sub(lambda m: m.group(1) + m.group(2).lower(), name)
        m = _find("NORM_LOWERCASE_BINOMIAL", name)
        if m:
            replacement = _capitalize(m.group(1)) + " " + m.group(2)
            name = _pattern("NORM_LOWERCASE_BINOMIAL").sub(
                lambda mm: _expand(replacement, mm), name, count=1
            )
        name = _replace("NORM_WHITESPACE", name, " ")
        return _java_trim(name)

    def normalize_strong(self, name: str) -> str:
        name = _replace("NORM_EX_HORT", name, "hort.ex ")
        name = _replace("NORM_QUOTES", name, "'")
        name = _replace("REPL_GENUS_QUOTE", name, "$1 ", 1)
        name = _replace("NO_Q_MARKS", name, "$1")
        name = _replace("REPL_RANK_PREFIXES", name, "")
        if _find("NORM_TF_GENUS", name):
            name = _replace("NORM_TF_GENUS", name, "$1$2 ")
        name = _replace("NORM_BRACKETS_OPEN_STRONG", name, "(")
        name = _replace("NORM_BRACKETS_CLOSE_STRONG", name, ")")
        if _find("STARTING_EPITHET", name):
            name = _replace("STARTING_EPITHET", name, "? $1", 1)
        m = _find("NORM_SUBGENUS", name)
        if m and _parse_rank(m.group(3)) is None and not _find("AUTHOR_SUFFIX_P", m.group(3)):
            name = _replace("NORM_SUBGENUS", name, "$1($2)$3")
        name = _replace("NORM_PUNCTUATIONS", name, "$1")
        name = _replace("NORM_WHITESPACE", name, " ")
        name = _replace("REPL_FINAL_PUNCTUATIONS", name, "")
        return _java_trim(name)

    def set_uninomial_or_genus(self, m: re.Match[str]) -> None:
        pn = self.pn
        monomial = _trim_to_null(m.group(1))
        if (
            m.group(2) is not None
            or m.group(4) is not None
            or m.group(6) is not None
            or m.group(10) is not None
            or _RANKS[pn.rank].species_or_below
        ):
            pn.genus = monomial
        elif _RANKS[pn.rank].infrageneric_strictly:
            pn.infrageneric = monomial
        else:
            pn.uninomial = monomial

    def parse_normalised_name(self, name: str) -> bool:
        m = _find("NAME_PATTERN", name)
        if not m:
            return False
        pn = self.pn
        self.set_uninomial_or_genus(m)
        bracket_subrank_found = False
        if m.group(2) is not None:
            bracket_subrank_found = True
            pn.infrageneric = _trim_to_null(m.group(2))
        elif m.group(4) is not None:
            self.set_rank(m.group(3))
            pn.infrageneric = _trim_to_null(m.group(4))
        pn.specific = _trim_to_null(m.group(6))
        g7 = m.group(7)
        if g7 is not None and len(g7) > 1 and "null" not in g7:
            pn.rank = "INFRASUBSPECIFIC_NAME"
        self.set_rank(m.group(9))
        pn.infraspecific = _trim_to_null(m.group(10))

        if m.group(11) is not None:
            self.set_rank(m.group(11))
            pn.infraspecific = m.group(12)

        if m.group(13) is not None:
            self.set_rank(m.group(13))
            self.ignore_authorship = True

        self.look_for_irregular_rank_marker()

        if self.is_indetermined():
            self.ignore_authorship = True

        remainder = name[m.end() :]
        if not _is_blank(remainder):
            pn.unparsed = remainder
        if not self.ignore_authorship and m.group(14) is not None:
            pn.authorship = _authorship_of(m)
            basionym_empty = m.group(15) is None and m.group(16) is None and m.group(18) is None
            if (
                bracket_subrank_found
                and basionym_empty
                and pn.specific is None
                and pn.infraspecific is None
                and not _RANKS[pn.rank].infrageneric_strictly
                and not _find("LATIN_ENDINGS", pn.infrageneric or "")
            ):
                pn.infrageneric = None
                if pn.genus is not None and pn.specific is None and pn.infraspecific is None:
                    pn.uninomial = pn.genus
                    pn.genus = None
        return True

    def look_for_irregular_rank_marker(self) -> None:
        pn = self.pn
        if _RANKS[pn.rank].other_or_unranked:
            if pn.infraspecific is not None and _find("RANK_MARKER_ONLY", pn.infraspecific):
                self.set_rank(pn.infraspecific)
                pn.infraspecific = None
            if pn.specific is not None and _find("RANK_MARKER_ONLY", pn.specific):
                self.set_rank(pn.specific)
                pn.specific = None
        elif pn.rank == "SPECIES" and pn.infraspecific is not None:
            pn.rank = "SUBSPECIES"


def _team(authors: str | None) -> str:
    """Render a team of authors: ``A&B&C`` as ``A, B & C`` (the Java ``Authorship.toString``)."""
    names = [a.strip() for a in re.split(r"[&,]", authors or "") if a.strip()]
    if len(names) > 1:
        joiner = " et " if names[-1] == "al." else " & "
        return ", ".join(names[:-1]) + joiner + names[-1]
    return names[0] if names else ""


def _authorship_part(
    ex: str | None, authors: str | None, year: str | None, sanctioning: str | None = None
) -> str:
    text = _team(authors)
    if sanctioning:
        text = f"{text} : {_team(sanctioning)}"
    if ex:
        text = f"{_team(ex)} ex {text}" if text else _team(ex)
    if year:
        text = f"{text}, {year}" if text else year
    return text


def _authorship_of(m: re.Match[str]) -> str | None:
    """The authorship of a NAME_PATTERN match, as ``ParsedName.authorshipComplete()`` renders it."""
    basionym = _authorship_part(m.group(15), m.group(16), m.group(18))
    combination = _authorship_part(m.group(19), m.group(20), m.group(22), m.group(21))
    text = f"({basionym}) {combination}".strip() if basionym else combination
    return text or None


_MARKERS = {
    "SUBSPECIES": "subsp.",
    "VARIETY": "var.",
    "SUBVARIETY": "subvar.",
    "FORM": "f.",
    "SUBFORM": "subf.",
}


def canonical_name(pn: ParsedName) -> str | None:
    """The name without authorship, as ``canonicalNameWithoutAuthorship()`` renders it.

    None where the rank or the parts are not ones this renders (hybrids, cultivars, phrase
    names and the like); callers then fall back to their own splitting.
    """
    if pn.cultivar or pn.phrase or pn.voucher:
        return None
    if pn.uninomial and pn.rank in ("UNRANKED", "GENUS", "SPECIES") or (
        pn.uninomial and not pn.genus and not pn.specific
    ):
        return pn.uninomial
    if not pn.genus:
        return None
    if pn.specific is None:
        return pn.genus if pn.infrageneric is None else None
    parts = [pn.genus, pn.specific]
    if pn.infraspecific:
        marker = _MARKERS.get(pn.rank)
        if pn.rank == "SUBSPECIES" and pn.code != "BOTANICAL":
            marker = ""  # zoological subspecies carry no marker
        if marker:
            parts.append(marker)
        elif marker is None and pn.rank not in ("INFRASPECIFIC_NAME", "INFRASUBSPECIFIC_NAME"):
            return None
        parts.append(pn.infraspecific)
    return " ".join(parts)


def _capitalize(s: str) -> str:
    return s[:1].upper() + s[1:]


def _strip_surround(part: str | None, left: str, right: str) -> str | None:
    if part is None or len(part) < 2:
        return part
    if part[0] == left and part[-1] == right:
        part = _java_trim(part[1:-1])
        return part or None
    return part


def parse(scientific_name: str) -> ParsedName:
    """Parse ``scientific_name`` like ``NameParserGBIF.parse(name, Rank.UNRANKED, null)``.

    Raises :class:`UnparsableName` where the Java parser throws
    ``UnparsableNameException`` (also for internal failures, as Java does).
    """
    if _is_blank(scientific_name):
        raise UnparsableName(scientific_name)
    try:
        return _Job(scientific_name).run()
    except UnparsableName:
        raise
    except (ValueError, IndexError, OverflowError, re.error) as exc:
        raise UnparsableName(scientific_name) from exc
