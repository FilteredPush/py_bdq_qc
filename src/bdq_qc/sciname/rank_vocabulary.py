"""The GBIF taxonomic rank vocabulary (``rank.xml``) and its resolver.

The vocabulary is a GBIF thesaurus: each concept has an identifier (the term
to use in ``dwc:taxonRank``) and titles in several languages, preferred and
alternative. It is read through the ``gbif-rank-vocabulary`` provider, so it
can be replayed, fetched live or cached. Nothing is hard coded: a vocabulary
that cannot be read makes the Test EXTERNAL_PREREQUISITES_NOT_MET.
"""

import threading
import xml.etree.ElementTree as ET
from collections.abc import Mapping
from dataclasses import dataclass, field

from bdq_qc.ffdq import Context, Request, ServiceUnavailable
from bdq_qc.providers import GBIF_RANK_VOCABULARY

RANK_URL = "https://rs.gbif.org/vocabulary/gbif/rank.xml"
RANK_AUTHORITY_NAME = "GBIF Vocabulary: Taxonomic Rank"
_THESAURUS = "{http://rs.gbif.org/thesaurus/}"
_DC = "{http://purl.org/dc/terms/}"

# Not in rank.xml; abbreviations that the Java implementation also maps.
_EXTRA_LABELS = {
    "sp.": "species",
    "sp": "species",
    "var.": "variety",
    "var": "variety",
    "subvar": "subvariety",
    "sub var.": "subvariety",
    "f.": "form",
    "forma": "form",
    "cultivar group": "cultivarGroup",
    "species aggregate": "speciesAggregate",
    "subspecific aggregate": "subspecificAggregate",
    "subspecies aggregate": "subspecificAggregate",
}


@dataclass(frozen=True)
class RankVocabulary:
    """Rank identifiers and the titles that name them."""

    labels: Mapping[str, tuple[str, ...]]  # identifier to its titles
    _titles: frozenset[str] = field(init=False, repr=False, compare=False)
    _folded: Mapping[str, tuple[str, ...]] = field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        titles: set[str] = set()
        folded: dict[str, set[str]] = {}
        for term, aliases in self.labels.items():
            for alias in aliases:
                titles.add(alias)
                folded.setdefault(alias.strip().casefold(), set()).add(term)
        for alias, term in _EXTRA_LABELS.items():
            if term in self.labels:
                folded.setdefault(alias, set()).add(term)
        object.__setattr__(self, "_titles", frozenset(titles))
        object.__setattr__(self, "_folded", {k: tuple(sorted(v)) for k, v in folded.items()})

    @property
    def terms(self) -> tuple[str, ...]:
        return tuple(self.labels)

    def is_standard(self, value: str) -> bool:
        """True if ``value`` is exactly an identifier or a title of the vocabulary."""
        return value in self.labels or value in self._titles

    def standardize(self, value: str) -> str | None:
        """The identifier that ``value`` unambiguously names, or None.

        Case and surrounding spaces are ignored. An identifier wins over a
        title; a title shared by several identifiers is ambiguous.
        """
        folded = value.strip().casefold()
        for term in self.labels:
            if term.casefold() == folded:
                return term
        found = self._folded.get(folded, ())
        return found[0] if len(found) == 1 else None


def parse_rank_xml(text: str) -> RankVocabulary:
    """Read ``rank.xml``; raise ServiceUnavailable if it is not the expected document."""
    if "<!DOCTYPE" in text.upper() or "<!ENTITY" in text.upper():
        raise ServiceUnavailable("GBIF rank vocabulary: DTD declarations are not accepted")
    try:
        root = ET.fromstring(text)
    except ET.ParseError as error:
        raise ServiceUnavailable("GBIF rank vocabulary: unreadable XML") from error
    labels: dict[str, tuple[str, ...]] = {}
    for concept in root.iter(f"{_THESAURUS}concept"):
        identifier = concept.get(f"{_DC}identifier", "").strip()
        if not identifier:
            raise ServiceUnavailable("GBIF rank vocabulary: a concept has no identifier")
        titles = [t.get(f"{_DC}title", "") for t in concept.iter(f"{_THESAURUS}term")]
        labels[identifier] = tuple(dict.fromkeys(t for t in titles if t.strip()))
    if not labels:
        raise ServiceUnavailable("GBIF rank vocabulary: no concepts found")
    return RankVocabulary(labels)


class RankSource:
    """Load the rank vocabulary once per context; a failure is not kept."""

    def __init__(self, context: Context) -> None:
        self._context = context
        self._loaded: RankVocabulary | None = None
        self._lock = threading.Lock()

    def get(self) -> RankVocabulary:
        found = self._loaded
        if found is not None:
            return found
        with self._lock:
            if self._loaded is None:
                response = self._context.provider(GBIF_RANK_VOCABULARY).fetch(Request.of(RANK_URL))
                if response.status != 200:
                    raise ServiceUnavailable(f"GBIF rank vocabulary: status {response.status}")
                self._loaded = parse_rank_xml(response.body)
            return self._loaded
