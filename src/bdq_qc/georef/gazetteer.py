"""The Getty Thesaurus of Geographic Names (TGN) as the gazetteer of the Step 15 Tests.

Java reference: ``util/GettyLookup`` and ``GettyTGNObject``. The Tests ask for four things:
whether a name is a sovereign nation (place type 81011) or a first-level subdivision (81100),
the other names of a nation, the preferred name of a nation, and the parentage of a
subdivision. Each is a ``TGNGetTermMatch`` request to the ``getty-tgn`` provider; the answer
is XML (``Vocabulary``: ``Count`` and ``Subject`` elements). A subdivision without a usable
``Preferred_Parent`` gets its parent from ``TGNGetParents`` and ``TGNGetSubject``.

A service that does not answer, or answers with anything but a TGN document, raises
``ServiceUnavailable``, which the Tests report as ``EXTERNAL_PREREQUISITES_NOT_MET``. That
matches Java for every lookup except two, where Java swallows the failure (see the Step 15
discrepancies in ``IMPLEMENTATION_PLAN.md``). The XML comes from a service we name and is
parsed with the standard library (expat limits entity expansion).
"""

import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from typing import Protocol

from bdq_qc.ffdq import Context, Request, ServiceUnavailable
from bdq_qc.providers import GETTY_TGN

SERVICE_BASE = "http://vocabsservices.getty.edu/TGNService.asmx/"
NATION = "81011"
FIRST_LEVEL_SUBDIVISION = "81100"
_JAVA_BLANK = "".join(map(chr, range(0x21)))
_NATION_ATOM = re.compile(r"\s*(.*?)\s*\(nation\)\s*(?:\[[^]]*\])?\s*", re.IGNORECASE)


@dataclass(frozen=True)
class Subject:
    """A TGN subject: its preferred term (with place type), parentage, id and other terms."""

    subject_id: str
    preferred_term: str
    preferred_parent: str | None
    terms: tuple[str, ...] = field(default_factory=tuple)

    @property
    def name_without_nation(self) -> str:
        """The preferred term with a literal ``(nation)`` removed, as Java does."""
        return self.preferred_term.replace("(nation)", "").strip(_JAVA_BLANK)


@dataclass(frozen=True)
class Match:
    """The answer to ``TGNGetTermMatch``: the stated count and the subjects."""

    count: int
    subjects: tuple[Subject, ...]


class Gazetteer(Protocol):
    """What the country and state/province Tests need of a gazetteer."""

    def nation_found(self, country: str) -> bool:
        """Is ``country`` a sovereign nation? Raises ServiceUnavailable if there is no answer."""

    def nation_names(self, country: str) -> list[str]:
        """Other names of the single nation ``country`` names (none if it is not unique)."""

    def preferred_nation_name(self, country: str) -> str | None:
        """The preferred name of the nation ``country`` names, if there is one."""

    def subdivision_found(self, name: str) -> bool:
        """Is ``name`` the name of at least one first-level subdivision?"""

    def subdivision_unique(self, name: str) -> bool:
        """Is ``name`` the name of exactly one first-level subdivision?"""

    def subdivisions(self, name: str) -> list[Subject]:
        """The first-level subdivisions named ``name``, each with a parentage."""


def remove_place_type(value: str) -> str:
    """``removeGettyPlaceType``: drop the first ``(type)`` and the first ``[id]``."""
    without_type = re.sub(r"\s*\([^)]*\)", "", value, count=1)
    return re.sub(r"\s*\[[^]]*\]", "", without_type, count=1).strip(_JAVA_BLANK)


def parentage_contains_country(parentage: str | None, country: str | None) -> bool:
    """Does an atom of the parentage start with the whole words of ``country``?

    Text after the name (the place type) is allowed, a longer name is not: Niger is not found
    in ``Nigeria (nation)``. Java: ``GEOUtil.parentageContainsCountry``.
    """
    if not parentage or not parentage.strip() or not country or not country.strip():
        return False
    wanted = country.strip().lower()
    for atom in parentage.split(","):
        candidate = atom.strip().lower()
        if candidate == wanted or (
            candidate.startswith(wanted) and not candidate[len(wanted)].isalnum()
        ):
            return True
    return False


def nation_from_parentage(parentage: str | None) -> str | None:
    """The name of the first ``(nation)`` entry in a parentage string, if any."""
    if parentage is None or not parentage.strip(_JAVA_BLANK):
        return None
    atoms = re.split(r"\s*,\s*", parentage)
    while atoms and atoms[-1] == "":
        atoms.pop()
    for atom in atoms:
        match = _NATION_ATOM.fullmatch(atom)
        if match:
            return match.group(1).strip(_JAVA_BLANK) or None
    return None


def _parse(body: str, source: str) -> ET.Element:
    try:
        return ET.fromstring(body)
    except ET.ParseError as error:
        raise ServiceUnavailable(f"{source}: unreadable answer: {error}") from error


def _text(element: ET.Element | None) -> str | None:
    return None if element is None or element.text is None else element.text


def parse_match(body: str) -> Match:
    root = _parse(body, "Getty TGN")
    if root.tag != "Vocabulary":
        raise ServiceUnavailable("Getty TGN: unexpected answer")
    try:
        count = int((_text(root.find("Count")) or "").strip())
    except ValueError as error:
        raise ServiceUnavailable("Getty TGN: answer has no count") from error
    subjects = []
    for element in root.findall("Subject"):
        preferred = _text(element.find("Preferred_Term"))
        identifier = _text(element.find("Subject_ID"))
        if preferred is None or identifier is None:
            raise ServiceUnavailable("Getty TGN: subject without a preferred term or id")
        terms = tuple(t.text or "" for t in element.findall("Term"))
        subjects.append(
            Subject(identifier.strip(), preferred, _text(element.find("Preferred_Parent")), terms)
        )
    return Match(count, tuple(subjects))


def _first_text(body: str, tag: str) -> str | None:
    for element in _parse(body, "Getty TGN").iter(tag):
        return element.text or ""
    return None


class TgnGazetteer:
    """The Getty TGN through the ``getty-tgn`` provider of a Context."""

    def __init__(self, context: Context) -> None:
        self._provider = context.provider(GETTY_TGN)

    def _get(self, operation: str, params: dict[str, str]) -> str:
        response = self._provider.fetch(Request.of(SERVICE_BASE + operation, params))
        if response.status != 200:
            raise ServiceUnavailable(f"Getty TGN: HTTP {response.status} for {operation}")
        return response.body

    def _match(self, name: str, place_type: str, *, quoted: bool) -> Match:
        text = f'"{name}"' if quoted else name
        body = self._get(
            "TGNGetTermMatch", {"name": text, "placetypeid": place_type, "nationid": ""}
        )
        return parse_match(body)

    def nation_found(self, country: str) -> bool:
        if not country.strip(_JAVA_BLANK):
            return False
        match = self._match(country, NATION, quoted=False)
        if match.count == 1:
            return True
        if match.count > 1:
            return any(s.name_without_nation == country for s in match.subjects)
        return False

    def nation_names(self, country: str) -> list[str]:
        names: list[str] = []
        if not country.strip(_JAVA_BLANK):
            return names
        match = self._match(country, NATION, quoted=False)
        if match.count != 1:
            return names
        for subject in match.subjects:
            names.extend(subject.terms)
            preferred = remove_place_type(subject.preferred_term)
            if preferred.strip(_JAVA_BLANK) and preferred not in names:
                names.append(preferred)
            nation = nation_from_parentage(subject.preferred_parent)
            if nation and nation not in names:
                names.append(nation)
        return names

    def preferred_nation_name(self, country: str) -> str | None:
        if not country.strip(_JAVA_BLANK):
            return None
        match = self._match(country, NATION, quoted=False)
        found = None
        if match.count == 1:
            for subject in match.subjects:
                found = subject.name_without_nation
        elif match.count > 1:
            for subject in match.subjects:
                if subject.name_without_nation == country:
                    return subject.name_without_nation
        return found

    def subdivision_found(self, name: str) -> bool:
        if not name.strip(_JAVA_BLANK):
            return False
        return self._match(name, FIRST_LEVEL_SUBDIVISION, quoted=True).count >= 1

    def subdivision_unique(self, name: str) -> bool:
        if not name.strip(_JAVA_BLANK):
            return False
        return self._match(name, FIRST_LEVEL_SUBDIVISION, quoted=True).count == 1

    def subdivisions(self, name: str) -> list[Subject]:
        match = self._match(name, FIRST_LEVEL_SUBDIVISION, quoted=True)
        return [self._with_parentage(subject) for subject in match.subjects]

    def _with_parentage(self, subject: Subject) -> Subject:
        parentage = subject.preferred_parent
        if parentage is not None and re.search("[A-Za-z]", parentage) and parentage.strip():
            return subject
        parent = self._parent_name(subject.subject_id)
        return Subject(subject.subject_id, subject.preferred_term, parent, subject.terms)

    def _parent_name(self, subject_id: str) -> str:
        """``lookupParent``: the term text of the first parent, or empty if it has none."""
        parents = self._get("TGNGetParents", {"subjectID": subject_id})
        parent_id = _first_text(parents, "Parent_Subject_ID")
        if parent_id is None:
            return ""
        term = _first_text(self._get("TGNGetSubject", {"subjectID": parent_id}), "Term_Text")
        return term or ""
