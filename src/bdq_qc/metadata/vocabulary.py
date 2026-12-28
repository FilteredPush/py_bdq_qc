"""Controlled vocabularies and the shared resolver of the vocabulary Tests.

A :class:`Vocabulary` holds terms, each with the alternate labels by which
values may be recognised. It is immutable and safe to share between threads.
Resolution is separate from the Tests that use it: exact match, alternate
label (case and surrounding whitespace ignored), a unique abbreviation or
fragment, ambiguity and no match are distinct outcomes, so a Test can
decide what each means for its Response.

GBIF vocabularies are read through a provider named
:data:`GBIF_VOCABULARIES` (the ``/vocabularies/{name}/concepts`` API), so
they can be replayed from a recorded fixture, fetched live, or cached.
"""

import json
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from enum import Enum

from bdq_qc.ffdq import Context, Provider, Request, ServiceUnavailable

GBIF_VOCABULARIES = "gbif-vocabularies"
GBIF_API = "https://api.gbif.org/v1/"
PAGE_SIZE = 1000


class Match(str, Enum):
    """How a value relates to a vocabulary."""

    EXACT = "exact"  # the value is a term name
    ALTERNATE = "alternate"  # one alternate label, after trimming and lowercasing
    AMBIGUOUS = "ambiguous"  # several terms claim the value
    NONE = "none"


@dataclass(frozen=True)
class Resolution:
    match: Match
    term: str | None = None
    candidates: tuple[str, ...] = ()


@dataclass(frozen=True)
class Vocabulary:
    """Terms and their alternate labels.

    ``labels`` maps each term name to the other strings that identify it
    (labels, external definitions, case variants). The term name itself is
    always one of its own labels. Labels are compared ignoring case and
    surrounding whitespace, whatever the vocabulary holds.
    """

    name: str
    labels: Mapping[str, tuple[str, ...]]
    _index: Mapping[str, tuple[str, ...]] = field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        index: dict[str, set[str]] = {}
        for term, aliases in self.labels.items():
            for alias in (term, *aliases):
                index.setdefault(alias.strip().lower(), set()).add(term)
        object.__setattr__(self, "_index", {k: tuple(sorted(v)) for k, v in index.items()})

    @property
    def terms(self) -> tuple[str, ...]:
        return tuple(self.labels)

    def __contains__(self, value: object) -> bool:
        return value in self.labels

    def resolve(self, value: str) -> Resolution:
        """Match ``value`` exactly, or by an alternate label ignoring case and end spaces."""
        if value in self.labels:
            return Resolution(Match.EXACT, value)
        candidates = self._index.get(value.strip().lower(), ())
        if len(candidates) == 1:
            return Resolution(Match.ALTERNATE, candidates[0])
        if candidates:
            return Resolution(Match.AMBIGUOUS, None, candidates)
        return Resolution(Match.NONE)

    def fragment(self, value: str, *, terms_only: bool = False, prefix: bool = False) -> Resolution:
        """Find the one term that ``value`` abbreviates or is a long fragment of.

        An abbreviation ends in a full stop and is a prefix of a label
        (``"vag."``); a fragment of more than four characters is contained in
        one (case ignored). The match is AMBIGUOUS if the labels that qualify
        belong to different terms, and NONE if none do. With ``terms_only``
        only term names are searched, not alternate labels. With ``prefix`` any
        prefix of a term name qualifies, with or without a full stop (``"f"``
        for ``Female``), and fragments inside a name do not.
        """
        text = value.strip().lower().replace(".", "")
        abbreviation = value.endswith(".")
        found: set[str] = set()
        if prefix:
            terms_only, abbreviation = True, True
            if not text:
                return Resolution(Match.NONE)
        for term, aliases in self.labels.items():
            strings = (term,) if terms_only else (term, *aliases)
            for string in strings:
                lowered = string.lower()
                if (abbreviation and lowered.startswith(text)) or (
                    not prefix and len(text) > 4 and text in lowered
                ):
                    found.add(term)
        if len(found) == 1:
            return Resolution(Match.ALTERNATE, next(iter(found)))
        if found:
            return Resolution(Match.AMBIGUOUS, None, tuple(sorted(found)))
        return Resolution(Match.NONE)


def parse_concepts(name: str, pages: Iterable[Mapping[str, object]]) -> Vocabulary:
    """Build a vocabulary from GBIF ``/concepts`` pages.

    Each concept contributes its name, its label values and its external
    definitions, with lower case variants, as the Java implementation does.
    """
    labels: dict[str, list[str]] = {}
    for page in pages:
        for concept in page.get("results", []):  # type: ignore[attr-defined]
            term = str(concept["name"])
            aliases = labels.setdefault(term, [])
            aliases.append(term.lower())
            for label in concept.get("label", []):
                value = str(label["value"])
                aliases += [value, value.lower(), value.upper()]
            for definition in concept.get("externalDefinitions", []):
                value = str(definition)
                aliases += [value, value.lower(), value.upper()]
    return Vocabulary(
        name, {term: tuple(dict.fromkeys(aliases)) for term, aliases in labels.items()}
    )


def load_gbif_vocabulary(provider: Provider, name: str) -> Vocabulary:
    """Read every concept of a GBIF vocabulary; raise ServiceUnavailable if it cannot be read."""
    url = f"{GBIF_API}vocabularies/{name}/concepts"
    pages: list[Mapping[str, object]] = []
    offset = 0
    while True:
        response = provider.fetch(Request.of(url, {"limit": str(PAGE_SIZE), "offset": str(offset)}))
        if response.status != 200:
            raise ServiceUnavailable(f"GBIF vocabulary {name}: status {response.status}")
        try:
            page = response.json()
            results = page["results"]
        except (ValueError, KeyError, TypeError) as error:
            raise ServiceUnavailable(f"GBIF vocabulary {name}: unreadable answer") from error
        pages.append(page)
        if page.get("endOfRecords", True) or not results:
            break
        offset += PAGE_SIZE
    try:
        return parse_concepts(name, pages)
    except (KeyError, TypeError, AttributeError, json.JSONDecodeError) as error:
        raise ServiceUnavailable(f"GBIF vocabulary {name}: unexpected content") from error


class VocabularySource:
    """Load each named GBIF vocabulary once per context and share it.

    Not global: a source belongs to the Tests built for one context. A
    failure is not kept, so a later call can succeed; the provider's own cache
    decides how soon a failed request is repeated.
    """

    def __init__(self, context: Context) -> None:
        import threading

        self._context = context
        self._loaded: dict[str, Vocabulary] = {}
        self._lock = threading.Lock()

    def get(self, name: str) -> Vocabulary:
        found = self._loaded.get(name)
        if found is not None:
            return found
        with self._lock:
            if name not in self._loaded:
                provider = self._context.provider(GBIF_VOCABULARIES)
                self._loaded[name] = load_gbif_vocabulary(provider, name)
            return self._loaded[name]
