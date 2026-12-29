"""Matching a scientific name against a name authority, as the Java ``Validator.validate`` does.

A port of the scientific name comparison (``ScientificNameComparator.compareWithoutAuthor``), of
``COLService.validate`` and ``lookupSimilarNames``, and of ``lookupAndCompare`` of ``WoRMSService``
and ``IRMNGService``, which ``validationScientificnameFound`` reads. A result is an exact match, a
match to be told apart by its descriptions, or a fuzzy match (a possible misspelling), which is
reported in comments and is never an exact match.

The Python parser does not keep the epithet qualifiers (``cf.``, ``aff.``) that the Java name
comparison looks at, so two names are never reported as differing only in their qualifiers.
"""

import urllib.parse
from dataclasses import dataclass

from bdq_qc.ffdq import Context, Request, ServiceUnavailable

from .authority import COL_SEARCH, Kind, Source, _json
from .authorship import compare_for, levenshtein, similarity_of_author
from .name_usage import Usage, _aphia_usage, _col_usage, aphia_lookup, col_lookup
from .parser import ParsedName, UnparsableName
from .parser import parse as parse_name

MATCH_EXACT = "Exact Match"
MATCH_ERROR = "Error in making comparison"
MATCH_FUZZY_SCINAME = "Fuzzy Match on Scientific Name"
MATCH_MULTIPLE = "Multiple Matches:"
SNMATCH_SUBGENUS = "Same name, but with subgenus present in one case."
SNMATCH_ONGENUS = "Exact match on genus, but not on specific/infraspecific epithet."
SNMATCH_ONHIGHER = "Match is of genus or higher rank taxon."
SNMATCH_GENUSTOLOWER = "Match of genus to contained lower rank taxon."
SNMATCH_DISSIMILAR = "Scientific name dissimilar."
SNMATCH_GENUSDIFFERENT = "Difference only in generic name."
SNMATCH_GENUSSPECIFIC = "Difference only in specific name."
SNMATCH_GENUSSUBSPECIFIC = "Difference only in subspecific name."
_PLAUSIBLE = frozenset(
    {
        SNMATCH_SUBGENUS,
        SNMATCH_ONGENUS,
        SNMATCH_GENUSSPECIFIC,
        SNMATCH_GENUSSUBSPECIFIC,
        SNMATCH_ONHIGHER,
    }
)

MAX_EDIT_DISTANCE = 2
MIN_SIMILARITY = 0.8
FUZZY_LIMIT = "50"
APHIA_BY_MATCH_NAMES = {
    Kind.WORMS: "https://www.marinespecies.org/rest/AphiaRecordsByMatchNames",
    Kind.IRMNG: "https://www.irmng.org/rest/AphiaRecordsByMatchNames",
}


def is_plausible(match_type: str) -> bool:
    """Is this name match type a plausible match (not exact, not dissimilar)?"""
    return match_type in _PLAUSIBLE


def name_similarity(one: str, two: str) -> float:
    """1 for the same strings, down to 0, by the edit distance scaled to the longer string."""
    longer, shorter = (two, one) if len(one) < len(two) else (one, two)
    if not longer:
        return 1.0
    return (len(longer) - levenshtein(longer, shorter)) / len(longer)


def _terminal(parsed: ParsedName) -> str | None:
    return parsed.infraspecific if parsed.infraspecific is not None else parsed.specific


def compare_without_author(a_name: str | None, to_other: str | None) -> tuple[str, float]:
    """Compare two names without authorship: the match type and the similarity of the strings."""
    if a_name is None or to_other is None:
        return MATCH_ERROR, 0.0
    if a_name == to_other or a_name.lower().strip() == to_other.lower().strip():
        return MATCH_EXACT, 1.0
    try:
        one = parse_name(a_name)
        other = parse_name(to_other)
    except UnparsableName:
        return MATCH_ERROR, 0.0
    similarity = name_similarity(a_name, to_other)
    if one.uninomial is not None and other.uninomial is not None:
        return SNMATCH_ONHIGHER, similarity
    if one.uninomial is not None or other.uninomial is not None:
        uninomial, genus = (
            (one.uninomial, other.genus)
            if one.uninomial is not None
            else (other.uninomial, one.genus)
        )
        return (SNMATCH_GENUSTOLOWER if uninomial == genus else SNMATCH_DISSIMILAR), similarity
    same_genus = one.genus == other.genus
    if (
        same_genus
        and one.rank == other.rank
        and one.specific == other.specific
        and _terminal(one) == _terminal(other)
        and one.infrageneric != other.infrageneric
    ):
        return SNMATCH_SUBGENUS, similarity
    if same_genus and one.specific != other.specific:
        if one.infraspecific is not None and one.infraspecific == other.infraspecific:
            return SNMATCH_GENUSSUBSPECIFIC, similarity
        return SNMATCH_ONGENUS, similarity
    if (
        same_genus
        and one.specific == other.specific
        and one.infraspecific is not None
        and one.infraspecific != other.infraspecific
    ):
        return SNMATCH_GENUSSPECIFIC, similarity
    if (
        not same_genus
        and one.specific == other.specific
        and one.infraspecific == other.infraspecific
    ):
        return SNMATCH_GENUSDIFFERENT, similarity
    return SNMATCH_DISSIMILAR, similarity


@dataclass(frozen=True)
class Match:
    """What the name matched in an authority, with the descriptions of the match."""

    usage: Usage
    description: str
    name_description: str | None
    name_distance: float | None
    authorship_distance: float | None


def _status(usage: Usage) -> str:
    return usage.status.lower()


def describe_similar(similar: list[Match]) -> str:
    """Similar names, as a comment lists them: ``Morus L. (genus, accepted, col:5VCQ); ...``."""
    parts = []
    for match in similar:
        usage = match.usage
        text = usage.canonical + (f" {usage.authorship}" if usage.authorship.strip() else "")
        parts.append(f"{text} ({usage.rank}, {_status(usage)}, {usage.guid})")
    return "; ".join(parts)


def col_similar_names(
    context: Context, source: Source, name: str, rank: str | None = None
) -> list[Match]:
    """Names in the Catalogue of Life that may be misspellings of ``name``, most similar first.

    A fuzzy search whose answers have the same number of words, an edit distance of at most
    two and a similarity of at least 0.8, other than the name itself.
    """
    target = name.strip()
    if not target:
        return []
    params = {"q": target, "type": "FUZZY", "content": "SCIENTIFIC_NAME", "limit": FUZZY_LIMIT}
    if rank and rank.strip():
        params["rank"] = rank.strip().lower()
    request = Request.of(COL_SEARCH.format(key=urllib.parse.quote(source.key, safe="")), params)
    data = _json(context.provider(source.provider), request, source.name, missing_ok=True)
    if data is None:
        return []
    if not isinstance(data, dict):
        raise ServiceUnavailable(f"{source.name}: unexpected answer")
    found = []
    words = len(target.split())
    for item in data.get("result") or []:
        if not isinstance(item, dict):
            continue
        usage = _col_usage(item.get("usage"), item.get("classification"))
        if usage is None:
            continue
        candidate = usage.canonical
        if candidate.lower() == target.lower() or len(candidate.split()) != words:
            continue
        if rank and rank.strip() and usage.rank.lower() != rank.strip().lower():
            continue
        distance = levenshtein(target.lower(), candidate.lower())
        similarity = 1.0 - distance / max(len(target), len(candidate))
        if distance <= MAX_EDIT_DISTANCE and similarity >= MIN_SIMILARITY:
            found.append(Match(usage, "", MATCH_FUZZY_SCINAME, similarity, None))
    return sorted(found, key=lambda m: -(m.name_distance or 0.0))


def aphia_fuzzy(context: Context, source: Source, name: str, authorship: str) -> list[Usage]:
    """Records WoRMS or IRMNG offers for a name with no exact match (by match names)."""
    request = Request.of(
        APHIA_BY_MATCH_NAMES[source.kind],
        {"scientificnames[]": f"{name} {authorship}", "marine_only": "false"},
    )
    data = _json(
        context.provider(source.provider), request, source.name, missing_ok=True, empty_ok=True
    )
    if data is None:
        return []
    if not isinstance(data, list):
        raise ServiceUnavailable(f"{source.name}: unexpected answer")
    first = data[0] if data else []
    if not isinstance(first, list):
        raise ServiceUnavailable(f"{source.name}: unexpected answer")
    return [_aphia_usage(record, source.kind) for record in first if isinstance(record, dict)]


def _closest(hits: list[Usage], authorship: str) -> Usage:
    closest = hits[0]
    for hit in hits:
        if similarity_of_author(closest.authorship, authorship) < similarity_of_author(
            hit.authorship, authorship
        ):
            closest = hit
    return closest


def _validate_col(
    context: Context, source: Source, name: str, authorship: str, kingdom: str | None
) -> Match | None:
    hits = col_lookup(context, source, name, None)
    if not hits:
        similar = col_similar_names(context, source, name)
        if not similar:
            return None
        best = similar[0]
        comparison = compare_for(authorship, best.usage.authorship, kingdom)
        description = (
            f"{MATCH_FUZZY_SCINAME}; authorship {comparison.match_type}; similar names in "
            f"{source.name}: {describe_similar(similar)}"
        )
        return Match(
            best.usage, description, MATCH_FUZZY_SCINAME, best.name_distance, comparison.similarity
        )
    for hit in hits:
        if hit.canonical == name and (not authorship.strip() or authorship == hit.authorship):
            return Match(hit, MATCH_EXACT, MATCH_EXACT, 1.0, 1.0)
    if len(hits) == 1:
        hit = hits[0]
        comparison = compare_for(authorship, hit.authorship, kingdom)
        name_type, name_similarity_ = compare_without_author(name, hit.canonical)
        return Match(hit, comparison.match_type, name_type, name_similarity_, comparison.similarity)
    listing = "".join(f"; {h.canonical} {h.authorship} {h.status}" for h in hits)
    closest = _closest(hits, authorship)
    return Match(
        closest,
        f"{MATCH_MULTIPLE} {listing}",
        MATCH_EXACT,
        1.0,
        similarity_of_author(authorship, closest.authorship),
    )


def _validate_aphia(
    context: Context, source: Source, name: str, authorship: str, kingdom: str | None
) -> Match | None:
    if name.strip() == "?" or name.strip().startswith("? "):
        return None  # the service refuses these
    hits = aphia_lookup(context, source, name)
    if len(hits) > 1:
        for hit in hits:
            if hit.canonical == name and hit.authorship == authorship:
                return Match(hit, MATCH_EXACT, MATCH_EXACT, 1.0, 1.0)
        plausible = [h for h in hits if is_plausible(compare_without_author(name, h.canonical)[0])]
        if not plausible:
            return None
        closest = _closest(plausible, authorship)
        listing = "".join(f"; {h.canonical} {h.authorship} {h.status}" for h in plausible)
        return Match(
            closest,
            f"{MATCH_MULTIPLE} {listing}",
            None,
            1.0,
            similarity_of_author(authorship, closest.authorship),
        )
    if hits:
        hit = hits[0]
        if hit.canonical != name:
            return None
        if hit.authorship == authorship:
            return Match(hit, MATCH_EXACT, MATCH_EXACT, 1.0, 1.0)
        if hit.authorship:
            comparison = compare_for(authorship, hit.authorship, kingdom)
            name_type, similarity = compare_without_author(name, hit.canonical)
            return Match(hit, comparison.match_type, name_type, similarity, comparison.similarity)
        return None  # a record without authorship has nothing to compare
    candidates = []
    for usage in aphia_fuzzy(context, source, name, authorship):
        name_type, similarity = compare_without_author(name, usage.canonical)
        if is_plausible(name_type):
            candidates.append(
                Match(
                    usage,
                    "",
                    name_type,
                    similarity,
                    similarity_of_author(authorship, usage.authorship),
                )
            )
    if len(candidates) != 1:
        return None
    best = candidates[0]
    comparison = compare_for(authorship, best.usage.authorship, kingdom)
    return Match(
        best.usage,
        f"{MATCH_FUZZY_SCINAME}; authorship {comparison.match_type}",
        best.name_description,
        best.name_distance,
        best.authorship_distance,
    )


def validate(
    context: Context, source: Source, name: str, authorship: str, kingdom: str | None = None
) -> Match | None:
    """The match of a name and authorship in the authority: None if there is none.

    Raises ServiceUnavailable if the authority cannot be queried.
    """
    if not name.strip():
        return None
    if source.kind is Kind.COL:
        return _validate_col(context, source, name, authorship, kingdom)
    return _validate_aphia(context, source, name, authorship, kingdom)
