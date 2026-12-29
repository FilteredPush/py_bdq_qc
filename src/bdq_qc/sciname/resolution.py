"""Resolving a taxon in a name authority: five Tests of Step 12.

Ports of ``DwCSciNameDQ`` (``validationScientificnameFound``,
``validationTaxonUnambiguous``, ``amendmentScientificnameidFromTaxon``,
``amendmentScientificnameFromScientificnameid``,
``validationClassificationConsistent``) and the ``SciNameUtils`` helpers they use. Catalogue
of Life, WoRMS and IRMNG are supported; a service failure is always
``EXTERNAL_PREREQUISITES_NOT_MET``, never a scientific negative. The Catalogue of Life
provider is the one that is declared required: naming WoRMS or IRMNG needs that provider in
the context too (a missing one is a ConfigurationError, not a Response).
"""

import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Annotated, Any

from bdq_qc.ffdq import (
    ActedUpon,
    AmendmentValue,
    ComplianceValue,
    Consulted,
    Context,
    DQResponse,
    Parameter,
    ResultState,
    ServiceUnavailable,
    amendment,
    is_empty,
    validation,
)

from . import global_names, name_match
from .authority import DEFAULT_AUTHORITY, Kind, Source, UnsupportedAuthority, parse_source
from .authorship import (
    MATCH_DIFFERANDEXACTYEAR,
    MATCH_EXACT,
    MATCH_EXACTADDSYEAR,
    MATCH_EXACTMISSINGYEAR,
    MATCH_EXORSANCTIONINGOMITTED,
    MATCH_L_EXACTYEAR,
    MATCH_SAMEBUTABBREVIATED,
    MATCH_SOWERBYEXACTYEAR,
    compare_for,
)
from .name_usage import (
    LSID_PREFIX,
    Usage,
    aphia_by_id,
    aphia_lookup,
    col_by_id,
    col_lookup,
    col_synonyms,
    id_from_scientific_name_id,
)
from .parser import UnparsableName, canonical_name
from .parser import parse as parse_name

_VERSION = "https://rs.tdwg.org/bdqtest/terms/version/{guid}-2026-12-16"
_TAIL = (
    ' bdqval:sourceAuthority default = "CatalogOfLife:Latest" {[https://www.catalogueoflife.org/]} '
    "{API endpoint [https://api.checklistbank.org/dataset/3LR/nameusage/search"
    "?type=EXACT&content=SCIENTIFIC_NAME&q=]}"
)
_SUPPORTED = (Kind.COL, Kind.WORMS, Kind.IRMNG)
_ACCEPTED_AUTHORSHIP = frozenset(
    {
        MATCH_EXACT,
        "Exact Match except for square brackets",
        MATCH_EXACTADDSYEAR,
        MATCH_EXACTMISSINGYEAR,
        MATCH_SOWERBYEXACTYEAR,
        MATCH_L_EXACTYEAR,
        MATCH_SAMEBUTABBREVIATED,
        MATCH_EXORSANCTIONINGOMITTED,
    }
)
# the unambiguous-taxon Test also accepts names that differ only in the form of "and"
_ACCEPTED_AUTHORSHIP_UNAMBIGUOUS = _ACCEPTED_AUTHORSHIP | {MATCH_DIFFERANDEXACTYEAR}
_IDENTICAL_SYNONYM = frozenset({MATCH_EXACT, MATCH_EXACTADDSYEAR, MATCH_L_EXACTYEAR})
_CLASSIFICATION_RANKS = (
    "Kingdom",
    "Phylum",
    "Class",
    "Order",
    "Superfamily",
    "Family",
    "Subfamily",
    "Tribe",
    "Subtribe",
    "Genus",
)
_FAMILY_INDEX = 5
# the lowest-ranking term, from the bottom up, in the Test and in its hierarchy check
_LOWEST_FIRST = (9, 6, 8, 7, 5, 4, 3, 2, 1, 0)
_HIERARCHY_LOWEST_FIRST = ("Genus", "Subfamily", "Family", "Order", "Class", "Phylum", "Kingdom")
_RANK_MARKERS = r"(?:subsp|ssp|var|subvar|f|forma|subf|nothosubsp|nothovar|nothof|cv)\.?"
_PARTICLES = frozenset({"de", "von", "van", "der", "den", "d'", "di", "du", "da", "le", "la", "ex"})


class UnsupportedForTest(Exception):
    """The authority cannot be queried by this Test."""


@dataclass(frozen=True)
class Taxon:
    """The Taxon terms a Test reads, each possibly None."""

    scientific_name: str | None = None
    scientific_name_id: str | None = None
    authorship: str | None = None
    generic_name: str | None = None
    specific_epithet: str | None = None
    infraspecific_epithet: str | None = None
    cultivar_epithet: str | None = None
    taxon_id: str | None = None
    kingdom: str | None = None
    phylum: str | None = None
    class_: str | None = None
    order: str | None = None
    family: str | None = None

    def look_me_up(self) -> str:
        """The name to look up, without authorship: dwc:scientificName or its parts."""
        name = (self.scientific_name or "").strip() if not is_empty(self.scientific_name) else ""
        if not name:
            parts = (
                self.generic_name,
                self.specific_epithet,
                self.infraspecific_epithet,
                self.cultivar_epithet,
            )
            name = " ".join(p.strip() for p in parts if p is not None and not is_empty(p))
        authorship = self.authorship
        if not is_empty(authorship) and authorship is not None and name.endswith(authorship):
            name = name[: name.rindex(authorship)].strip()
        return name

    def same_higher_as(self, usage: Usage) -> bool:
        pairs = (
            (self.kingdom, usage.at_rank("kingdom")),
            (self.phylum, usage.at_rank("phylum")),
            (self.class_, usage.at_rank("class")),
            (self.order, usage.at_rank("order")),
            (self.family, usage.at_rank("family")),
        )
        return all(
            is_empty(mine) or not theirs or str(mine).strip().lower() == theirs.strip().lower()
            for mine, theirs in pairs
        )


def _external(comment: str) -> DQResponse[Any]:
    return DQResponse(ResultState.EXTERNAL_PREREQUISITES_NOT_MET, None, comment)


def _source(authority: str | None) -> Source:
    source = parse_source(authority)
    if source.kind not in _SUPPORTED:
        raise UnsupportedAuthority(
            f"source authority [{source.name}] is not supported by this Test"
        )
    return source


def _candidates(context: Context, source: Source, name: str) -> list[Usage]:
    if source.kind is Kind.COL:
        return col_lookup(context, source, name, None)
    return aphia_lookup(context, source, name)


def _lookup_by_id(context: Context, source: Source, identifier: str) -> Usage | None:
    """The usage with the identifier as written in dwc:scientificNameID, or None.

    Raises ValueError for an identifier that is not of the authority's form.
    """
    if source.kind is Kind.COL:
        bare = id_from_scientific_name_id(identifier)
        if bare is None:
            raise ValueError("not a Catalogue of Life identifier, expected col:{id}")
        return col_by_id(context, source, bare)
    bare = identifier.replace(LSID_PREFIX[source.kind], "")
    if not re.fullmatch(r"[0-9]+", bare):
        raise ValueError("the identifier is not an integer")
    return aphia_by_id(context, source, bare)


def _authorship_ok(taxon: Taxon, usage: Usage, accepted: frozenset[str]) -> bool:
    if is_empty(taxon.authorship):
        return True  # no basis to compare
    return compare_for(taxon.authorship, usage.authorship, taxon.kingdom).match_type in accepted


def split_name_authorship(text: str) -> tuple[str, str]:
    """Split a scientific name string into the name and its authorship.

    The GBIF name parser (the one the Java Test uses once GNI has no answer) separates them,
    so authors with particles (de Haan), ex, sanctioning and parenthetical authors, teams, years
    and the like are not mistaken for epithets. Where the parser cannot give a name and an
    authorship that account for the text (hybrids, cultivars, partial parses), a heuristic is
    used: a capitalised genus, an optional subgenus in parentheses, and the following lowercase
    epithets with their rank markers are the name; the remainder is the authorship.
    """
    parsed = _parser_split(text)
    return parsed if parsed is not None else _heuristic_split(text)


def split_with_global_names(context: Context, text: str) -> tuple[str, str]:
    """Split a name string as the Java Test does: the Global Names parser, then the GBIF parser.

    A Global Names parser that is unavailable or has no parse leaves the split to
    :func:`split_name_authorship`.
    """
    parsed = global_names.parse_name_authorship(context, text)
    return parsed if parsed is not None else split_name_authorship(text)


def _parser_split(text: str) -> tuple[str, str] | None:
    if "×" in text:
        return None
    try:
        parsed = parse_name(text)
    except UnparsableName:
        return None
    name = canonical_name(parsed)
    if name is None or parsed.unparsed:
        return None
    words = {w.rstrip(",;") for w in text.split()}
    if not all(w in words or re.fullmatch(_RANK_MARKERS, w) for w in name.split()):
        return None
    return name, parsed.authorship or ""


def _heuristic_split(text: str) -> tuple[str, str]:
    tokens = text.split()
    if not tokens or not re.fullmatch(r"[×x]?[A-Z][a-zë-]+", tokens[0]):
        return text.strip(), ""
    end = 1
    if len(tokens) > end and re.fullmatch(r"\([A-Z][a-z-]+\)", tokens[end]):
        end += 1
    while end < len(tokens):
        token = tokens[end]
        hybrid_epithet = tokens[end + 1] if end + 1 < len(tokens) else ""
        if token == "×" and re.fullmatch(r"[a-z][a-z-]+", hybrid_epithet):
            end += 2
            continue
        if re.fullmatch(_RANK_MARKERS, token) and end + 1 < len(tokens):
            end += 1
            continue
        if re.fullmatch(r"×?[a-z][a-z-]+", token) and token not in _PARTICLES:
            end += 1
            continue
        break
    return " ".join(tokens[:end]), " ".join(tokens[end:])


def _found_in_authority(context: Context, source: Source, text: str) -> DQResponse[ComplianceValue]:
    name, authorship = split_with_global_names(context, text)
    match = name_match.validate(context, source, name, authorship, None)
    if match is None:
        return DQResponse(
            ResultState.RUN_HAS_RESULT,
            ComplianceValue.NOT_COMPLIANT,
            f"No Match found for dwc:scientificName [{text}] parsed as name=[{name}], "
            f"authorship=[{authorship}] in {source.name}",
        )
    if match.description == name_match.MATCH_EXACT:
        return DQResponse(
            ResultState.RUN_HAS_RESULT,
            ComplianceValue.COMPLIANT,
            f"Exact Match found for [{text}] to [{match.usage.guid}]",
        )
    if (
        match.description.startswith(name_match.MATCH_MULTIPLE)
        and not authorship.strip()
        and match.name_description == name_match.MATCH_EXACT
    ):
        return DQResponse(
            ResultState.RUN_HAS_RESULT,
            ComplianceValue.COMPLIANT,
            f"Exact Match found for [{text}] where authorship is empty to "
            f"[{match.usage.canonical} {match.usage.authorship}]",
        )
    comment = (
        f"No Exact Match found for [{text}] in {source.name}. "
        f"Non-Exact match [{match.usage.canonical} {match.usage.authorship}]. "
        f"{match.description}. Match on canonical name is: {match.name_description}. "
        f"Match on canonical name+authorship is {match.description}. "
        f"Canonical name string edit distance is {match.name_distance}. "
        f"Authorship string edit distance is {match.authorship_distance}"
    )
    return DQResponse(ResultState.RUN_HAS_RESULT, ComplianceValue.NOT_COMPLIANT, comment)


def scientificname_found(context: Context) -> Callable[..., Any]:
    @validation(
        label="VALIDATION_SCIENTIFICNAME_FOUND",
        guid="3f335517-f442-4b98-b149-1e87ff16de45",
        version=_VERSION.format(guid="3f335517-f442-4b98-b149-1e87ff16de45"),
        specification="EXTERNAL_PREREQUISITES_NOT_MET if the bdqval:sourceAuthority is not "
        "available; INTERNAL_PREREQUISITES_NOT_MET if dwc:scientificName is "
        "bdqval:Empty; COMPLIANT if there is a match of the contents of "
        "dwc:scientificName in the bdqval:sourceAuthority; otherwise "
        "NOT_COMPLIANT",
    )
    def validation_scientificname_found(
        scientific_name: Annotated[str | None, ActedUpon("dwc:scientificName")],
        source_authority: Annotated[
            str | None, Parameter("bdqval:sourceAuthority")
        ] = DEFAULT_AUTHORITY,
    ) -> DQResponse[ComplianceValue]:
        if is_empty(scientific_name):
            return DQResponse(
                ResultState.INTERNAL_PREREQUISITES_NOT_MET, None, "dwc:scientificName is empty."
            )
        assert scientific_name is not None
        try:
            source = _source(source_authority)
            return _found_in_authority(context, source, scientific_name.strip())
        except (UnsupportedAuthority, ServiceUnavailable) as error:
            return _external(str(error))

    return validation_scientificname_found


def _unambiguous_matches(taxon: Taxon, candidates: list[Usage]) -> tuple[int, str]:
    """The number of candidates that resolve the taxon and the id of the last one."""
    count = 0
    matched_key: str | None = None
    guid = ""
    for match in candidates:
        unique = (
            not is_empty(taxon.scientific_name)
            and is_empty(taxon.scientific_name_id)
            and len(candidates) == 1
        )
        if not (unique or taxon.same_higher_as(match)):
            continue
        if not match.guid or not _authorship_ok(taxon, match, _ACCEPTED_AUTHORSHIP_UNAMBIGUOUS):
            continue
        if not unique and count > 0:
            comparison = compare_for(
                taxon.authorship, match.authorship, taxon.kingdom
            ).match_type
            if (
                match.accepted_key == matched_key
                and match.status == "SYNONYM"
                and comparison in _IDENTICAL_SYNONYM
            ):
                continue  # a synonym of the taxon already matched, with the same authorship
        count += 1
        matched_key = match.key
        guid = match.guid
    return count, guid


def taxon_unambiguous(context: Context) -> Callable[..., Any]:
    @validation(
        label="VALIDATION_TAXON_UNAMBIGUOUS",
        guid="4c09f127-737b-4686-82a0-7c8e30841590",
        version=_VERSION.format(guid="4c09f127-737b-4686-82a0-7c8e30841590"),
        specification="EXTERNAL_PREREQUISITES_NOT_MET if the bdqval:sourceAuthority is not "
        "available; INTERNAL_PREREQUISITES_NOT_MET if all of "
        "dwc:scientificNameID, dwc:scientificName, dwc:genericName, "
        "dwc:specificEpithet, dwc:infraspecificEpithet, "
        "dwc:scientificNameAuthorship, dwc:cultivarEpithet are bdqval:Empty; "
        "COMPLIANT if (1) dwc:scientificNameID references a single taxon record "
        "in the bdqval:sourceAuthority, or (2) dwc:scientificNameID is "
        "bdqval:Empty and dwc:scientificName references a single taxon record in "
        "the bdqval:sourceAuthority, or (3) if dwc:scientificName and "
        "dwc:scientificNameID are bdqval:Empty and if a combination of the values "
        "of the terms dwc:genericName, dwc:specificEpithet, "
        "dwc:infraspecificEpithet, dwc:cultivarEpithet, dwc:taxonRank, and "
        "dwc:scientificNameAuthorship can be unambiguously resolved to a unique "
        "taxon in the bdqval:sourceAuthority, or (4) if ambiguity produced by "
        "multiple matches in (2) or (3) can be disambiguated to a unique Taxon "
        "using the values of dwc:tribe, dwc:subtribe, dwc:subgenus, dwc:genus, "
        "dwc:subfamily, dwc:family, dwc:superfamily, dwc:order, dwc:class, "
        "dwc:phylum, dwc:kingdom, dwc:higherClassification, dwc:taxonID, "
        "dwc:acceptedNameUsageID, dwc:originalNameUsageID, dwc:taxonConceptID and "
        "dwc:vernacularName; otherwise NOT_COMPLIANT",
    )
    def validation_taxon_unambiguous(
        class_: Annotated[str | None, Consulted("dwc:class")],
        genus: Annotated[str | None, Consulted("dwc:genus")],
        infraspecific_epithet: Annotated[str | None, Consulted("dwc:infraspecificEpithet")],
        cultivar_epithet: Annotated[str | None, Consulted("dwc:cultivarEpithet")],
        taxon_concept_id: Annotated[str | None, Consulted("dwc:taxonConceptID")],
        phylum: Annotated[str | None, Consulted("dwc:phylum")],
        subfamily: Annotated[str | None, Consulted("dwc:subfamily")],
        scientific_name_id: Annotated[str | None, ActedUpon("dwc:scientificNameID")],
        infrageneric_epithet: Annotated[str | None, Consulted("dwc:infragenericEpithet")],
        taxon_id: Annotated[str | None, Consulted("dwc:taxonID")],
        subgenus: Annotated[str | None, Consulted("dwc:subgenus")],
        higher_classification: Annotated[str | None, Consulted("dwc:higherClassification")],
        vernacular_name: Annotated[str | None, Consulted("dwc:vernacularName")],
        original_name_usage_id: Annotated[str | None, Consulted("dwc:originalNameUsageID")],
        scientific_name_authorship: Annotated[
            str | None, Consulted("dwc:scientificNameAuthorship")
        ],
        accepted_name_usage_id: Annotated[str | None, Consulted("dwc:acceptedNameUsageID")],
        generic_name: Annotated[str | None, Consulted("dwc:genericName")],
        taxon_rank: Annotated[str | None, Consulted("dwc:taxonRank")],
        kingdom: Annotated[str | None, Consulted("dwc:kingdom")],
        family: Annotated[str | None, Consulted("dwc:family")],
        scientific_name: Annotated[str | None, ActedUpon("dwc:scientificName")],
        specific_epithet: Annotated[str | None, Consulted("dwc:specificEpithet")],
        order: Annotated[str | None, Consulted("dwc:order")],
        superfamily: Annotated[str | None, Consulted("dwc:superfamily")],
        tribe: Annotated[str | None, Consulted("dwc:tribe")],
        subtribe: Annotated[str | None, Consulted("dwc:subtribe")],
        source_authority: Annotated[
            str | None, Parameter("bdqval:sourceAuthority")
        ] = DEFAULT_AUTHORITY,
    ) -> DQResponse[ComplianceValue]:
        taxon = Taxon(
            scientific_name,
            scientific_name_id,
            scientific_name_authorship,
            generic_name,
            specific_epithet,
            infraspecific_epithet,
            cultivar_epithet,
            taxon_id,
            kingdom,
            phylum,
            class_,
            order,
            family,
        )
        if all(
            is_empty(v)
            for v in (
                scientific_name_id,
                scientific_name,
                generic_name,
                specific_epithet,
                infraspecific_epithet,
                scientific_name_authorship,
                cultivar_epithet,
            )
        ):
            return DQResponse(
                ResultState.INTERNAL_PREREQUISITES_NOT_MET,
                None,
                "No taxon terms were provided to resolve a taxon.",
            )
        try:
            source = _source(source_authority)
            if not is_empty(scientific_name_id):
                assert scientific_name_id is not None
                try:
                    found = _lookup_by_id(context, source, scientific_name_id.strip()) is not None
                except ValueError as error:
                    return DQResponse(
                        ResultState.RUN_HAS_RESULT, ComplianceValue.NOT_COMPLIANT, str(error)
                    )
                return DQResponse(
                    ResultState.RUN_HAS_RESULT,
                    ComplianceValue.COMPLIANT if found else ComplianceValue.NOT_COMPLIANT,
                    f"dwc:scientificNameID [{scientific_name_id}] "
                    f"{'found' if found else 'not found'} in {source.name}.",
                )
            candidates = _candidates(context, source, taxon.look_me_up())
            count, guid = _unambiguous_matches(taxon, candidates)
        except (UnsupportedAuthority, ServiceUnavailable) as error:
            return _external(str(error))
        if count == 1:
            return DQResponse(
                ResultState.RUN_HAS_RESULT,
                ComplianceValue.COMPLIANT,
                f"The taxon resolves to a single record [{guid}] in {source.name}.",
            )
        return DQResponse(
            ResultState.RUN_HAS_RESULT,
            ComplianceValue.NOT_COMPLIANT,
            f"The taxon matches {count} records in {source.name}, not exactly one.",
        )

    return validation_taxon_unambiguous


def scientificnameid_from_taxon(context: Context) -> Callable[..., Any]:
    @amendment(
        label="AMENDMENT_SCIENTIFICNAMEID_FROM_TAXON",
        guid="431467d6-9b4b-48fa-a197-cd5379f5e889",
        version=_VERSION.format(guid="431467d6-9b4b-48fa-a197-cd5379f5e889"),
        specification="EXTERNAL_PREREQUISITES_NOT_MET if the bdqval:sourceAuthority is not "
        "available; INTERNAL_PREREQUISITES_NOT_MET if dwc:scientificNameID is "
        "bdqval:NotEmpty, or if all of dwc:scientificName, dwc:genericName, "
        "dwc:specificEpithet, dwc:infraspecificEpithet, "
        "dwc:scientificNameAuthorship, and dwc:cultivarEpithet are bdqval:Empty, "
        "FILLED_IN the value of dwc:scientificNameID for an unambiguously "
        "resolved single taxon record in the bdqval:sourceAuthority through (1) "
        "the value of dwc:scientificName or (2) if dwc:scientificName is "
        "bdqval:Empty through values of the terms dwc:genericName, "
        "dwc:specificEpithet, dwc:infraspecificEpithet, "
        "dwc:scientificNameAuthorship and dwc:cultivarEpithet, or (3) if "
        "ambiguity produced by multiple matches in (1) or (2) can be "
        "disambiguated to a single Taxon using the values of dwc:subtribe, "
        "dwc:tribe, dwc:subgenus, dwc:genus, dwc:subfamily, dwc:family, "
        "dwc:superfamily, dwc:order, dwc:class, dwc:phylum, dwc:kingdom, "
        "dwc:higherClassification, dwc:taxonID, dwc:acceptedNameUsageID, "
        "dwc:originalNameUsageID, dwc:taxonConceptID, dwc:taxonRank, and "
        "dwc:vernacularName; otherwise NOT_AMENDED",
    )
    def amendment_scientificnameid_from_taxon(
        scientific_name_id: Annotated[str | None, ActedUpon("dwc:scientificNameID")],
        kingdom: Annotated[str | None, Consulted("dwc:kingdom")],
        phylum: Annotated[str | None, Consulted("dwc:phylum")],
        class_: Annotated[str | None, Consulted("dwc:class")],
        order: Annotated[str | None, Consulted("dwc:order")],
        family: Annotated[str | None, Consulted("dwc:family")],
        subfamily: Annotated[str | None, Consulted("dwc:subfamily")],
        genus: Annotated[str | None, Consulted("dwc:genus")],
        subgenus: Annotated[str | None, Consulted("dwc:subgenus")],
        scientific_name: Annotated[str | None, Consulted("dwc:scientificName")],
        scientific_name_authorship: Annotated[
            str | None, Consulted("dwc:scientificNameAuthorship")
        ],
        generic_name: Annotated[str | None, Consulted("dwc:genericName")],
        specific_epithet: Annotated[str | None, Consulted("dwc:specificEpithet")],
        infraspecific_epithet: Annotated[str | None, Consulted("dwc:infraspecificEpithet")],
        taxon_rank: Annotated[str | None, Consulted("dwc:taxonRank")],
        cultivar_epithet: Annotated[str | None, Consulted("dwc:cultivarEpithet")],
        higher_classification: Annotated[str | None, Consulted("dwc:higherClassification")],
        vernacular_name: Annotated[str | None, Consulted("dwc:vernacularName")],
        taxon_concept_id: Annotated[str | None, Consulted("dwc:taxonConceptID")],
        taxon_id: Annotated[str | None, Consulted("dwc:taxonID")],
        original_name_usage_id: Annotated[str | None, Consulted("dwc:originalNameUsageID")],
        accepted_name_usage_id: Annotated[str | None, Consulted("dwc:acceptedNameUsageID")],
        superfamily: Annotated[str | None, Consulted("dwc:superfamily")],
        tribe: Annotated[str | None, Consulted("dwc:tribe")],
        subtribe: Annotated[str | None, Consulted("dwc:subtribe")],
        source_authority: Annotated[
            str | None, Parameter("bdqval:sourceAuthority")
        ] = DEFAULT_AUTHORITY,
    ) -> DQResponse[AmendmentValue]:
        if not is_empty(scientific_name_id):
            return DQResponse(
                ResultState.INTERNAL_PREREQUISITES_NOT_MET,
                None,
                "dwc:scientificNameID already contains a value, not changing.",
            )
        if all(
            is_empty(v)
            for v in (
                scientific_name,
                generic_name,
                specific_epithet,
                infraspecific_epithet,
                scientific_name_authorship,
                cultivar_epithet,
            )
        ):
            return DQResponse(
                ResultState.INTERNAL_PREREQUISITES_NOT_MET,
                None,
                "No taxon terms were provided to resolve a taxon.",
            )
        try:
            source = parse_source(source_authority)
        except UnsupportedAuthority as error:
            return _external(str(error))
        taxon = Taxon(
            scientific_name,
            None,
            scientific_name_authorship,
            generic_name,
            specific_epithet,
            infraspecific_epithet,
            cultivar_epithet,
            taxon_id,
            kingdom,
            phylum,
            class_,
            order,
            family,
        )
        name = taxon.look_me_up()
        try:
            if source.kind not in _SUPPORTED:
                raise UnsupportedAuthority(
                    f"source authority [{source.name}] is not supported by this Test"
                )
            candidates = _candidates(context, source, name)
        except (UnsupportedAuthority, ServiceUnavailable) as error:
            return _external(str(error))
        matches = [
            m
            for m in candidates
            if taxon.same_higher_as(m)
            and m.canonical == name
            and bool(m.guid)
            and _authorship_ok(taxon, m, _ACCEPTED_AUTHORSHIP)
        ]
        if len(matches) == 1:
            return DQResponse(
                ResultState.FILLED_IN,
                {"dwc:scientificNameID": matches[0].guid},
                f"dwc:scientificNameID filled in from the single match for [{name}] "
                f"in {source.name}.",
            )
        return DQResponse(
            ResultState.NOT_AMENDED,
            None,
            f"{len(matches)} matches for [{name}] in {source.name}, not exactly one.",
        )

    return amendment_scientificnameid_from_taxon


def scientificname_from_scientificnameid(context: Context) -> Callable[..., Any]:
    @amendment(
        label="AMENDMENT_SCIENTIFICNAME_FROM_SCIENTIFICNAMEID",
        guid="f01fb3f9-2f7e-418b-9f51-adf50f202aea",
        version=_VERSION.format(guid="f01fb3f9-2f7e-418b-9f51-adf50f202aea"),
        specification="EXTERNAL_PREREQUISITES_NOT_MET if the bdqval:sourceAuthority is not "
        "available; INTERNAL_PREREQUISITES_NOT_MET if dwc:scientificNameID is "
        "bdqval:Empty, or dwc:scientificName is bdqval:NotEmpty; FILLED_IN the "
        "value of dwc:scientificName if the value of dwc:scientificNameID could "
        "be unambiguously interpreted as a value in the bdqval:sourceAuthority; "
        "otherwise NOT_AMENDED",
    )
    def amendment_scientificname_from_scientificnameid(
        scientific_name_id: Annotated[str | None, Consulted("dwc:scientificNameID")],
        scientific_name: Annotated[str | None, ActedUpon("dwc:scientificName")],
        source_authority: Annotated[
            str | None, Parameter("bdqval:sourceAuthority")
        ] = DEFAULT_AUTHORITY,
    ) -> DQResponse[AmendmentValue]:
        if is_empty(scientific_name_id):
            return DQResponse(
                ResultState.INTERNAL_PREREQUISITES_NOT_MET,
                None,
                "dwc:scientificNameID does not contain a value.",
            )
        assert scientific_name_id is not None
        if not is_empty(scientific_name):
            return DQResponse(
                ResultState.INTERNAL_PREREQUISITES_NOT_MET,
                None,
                f"dwc:scientificName already contains a value [{scientific_name}].",
            )
        identifier = scientific_name_id.strip()
        if re.fullmatch(r"[0-9]+", scientific_name_id):
            return DQResponse(
                ResultState.INTERNAL_PREREQUISITES_NOT_MET,
                None,
                "dwc:scientificNameID is a bare integer and thus inherently ambiguous.",
            )
        try:
            source = _source(source_authority)
            if source.kind is not Kind.COL and not identifier.startswith(LSID_PREFIX[source.kind]):
                return DQResponse(
                    ResultState.NOT_AMENDED,
                    None,
                    f"dwc:scientificNameID not interpretable as an identifier in {source.name}.",
                )
            try:
                usage = _lookup_by_id(context, source, identifier)
            except ValueError as error:
                if source.kind is Kind.COL:
                    return DQResponse(
                        ResultState.NOT_AMENDED,
                        None,
                        f"dwc:scientificNameID not interpretable as an identifier in "
                        f"{source.name}: {error}.",
                    )
                return DQResponse(ResultState.INTERNAL_PREREQUISITES_NOT_MET, None, str(error))
        except (UnsupportedAuthority, ServiceUnavailable) as error:
            return _external(str(error))
        if usage is None or not usage.canonical:
            return DQResponse(
                ResultState.NOT_AMENDED,
                None,
                f"Unable to find a scientific name for [{identifier}] in {source.name}.",
            )
        if source.kind is not Kind.COL and usage.guid != identifier:
            return DQResponse(
                ResultState.NOT_AMENDED,
                None,
                f"The query on [{identifier}] in {source.name} returned a different identifier "
                f"[{usage.guid}].",
            )
        name = usage.scientific_name
        return DQResponse(
            ResultState.FILLED_IN,
            {"dwc:scientificName": name},
            f"dwc:scientificName filled in with [{name}] from [{identifier}] in {source.name}.",
        )

    return amendment_scientificname_from_scientificnameid


def _same_or_synonym(
    context: Context, source: Source, name: str | None, compare_to: str | None, rank: str
) -> bool:
    """Is ``name`` the same as ``compare_to`` at ``rank``, or a synonym of it, or the reverse?"""
    if is_empty(name) or is_empty(compare_to):
        return True
    assert name is not None and compare_to is not None
    if name.casefold() == compare_to.casefold():
        return True
    return _synonym_of(context, source, compare_to, name, rank) or _synonym_of(
        context, source, name, compare_to, rank
    )


def _at_rank(context: Context, source: Source, name: str, rank: str) -> list[Usage]:
    """The usages named ``name`` at ``rank`` in Catalogue of Life, WoRMS or IRMNG."""
    if source.kind is Kind.COL:
        return col_lookup(context, source, name, rank)
    return aphia_lookup(context, source, name, rank)


def _synonym_of(context: Context, source: Source, known: str, other: str, rank: str) -> bool:
    """Does ``other`` at ``rank`` have the canonical name ``known``, or a synonym named so?

    Only Catalogue of Life synonyms are looked up, as in the Java ``sameOrSynonym``.
    """
    for usage in _at_rank(context, source, other, rank):
        if usage.canonical == known:
            return True
        if source.kind is not Kind.COL:
            continue
        identifier = id_from_scientific_name_id(usage.guid)
        if identifier and any(
            s.canonical == known for s in col_synonyms(context, source, identifier)
        ):
            return True
    return False


def _hierarchy(
    context: Context,
    source: Source,
    values: dict[str, str],
) -> bool:
    """The Java ``isSameClassificationInAuthority``, checking the ranks from the lowest up."""
    lowest = next((r for r in _HIERARCHY_LOWEST_FIRST if not is_empty(values.get(r.lower()))), None)
    if lowest is None:
        return True
    name = values[lowest.lower()]
    seen: dict[str, tuple[bool, bool, str]] = {}
    for usage in _at_rank(context, source, name, lowest):
        if not (name.strip() == usage.canonical or not usage.canonical):
            continue
        if lowest == "Kingdom":
            return True
        for rank, skipped in (
            ("Kingdom", ()),
            ("Phylum", ("Kingdom", "Phylum")),
            ("Class", ("Kingdom", "Phylum", "Class")),
            ("Order", ("Kingdom", "Phylum", "Class", "Order")),
            ("Family", ("Kingdom", "Phylum", "Class", "Order", "Family")),
        ):
            if lowest in skipped:
                continue
            mine = values.get(rank.lower(), "")
            theirs = usage.at_rank(rank.lower())
            matched, mismatched, _ = seen.get(rank, (False, False, ""))
            if theirs and not is_empty(mine):
                if mine != theirs:
                    mismatched = True
                else:
                    matched = True
            seen[rank] = (matched, mismatched, theirs)
    if lowest == "Kingdom":
        return True
    work_up: bool | None = None
    result = False
    for rank in ("Kingdom", "Phylum", "Class", "Order", "Family"):
        if rank not in seen:
            continue
        matched, mismatched, theirs = seen[rank]
        if matched:
            if work_up is None:
                work_up = True
        elif mismatched:
            if _same_or_synonym(context, source, values.get(rank.lower()), theirs, rank):
                if work_up is None:
                    work_up = True
            else:
                result = False
                work_up = False
    if work_up:
        rest = dict(values)
        rest[lowest.lower()] = ""
        return _hierarchy(context, source, rest)
    return work_up is None or result


def classification_consistent(context: Context) -> Callable[..., Any]:
    @validation(
        label="VALIDATION_CLASSIFICATION_CONSISTENT",
        guid="2750c040-1d4a-4149-99fe-0512785f2d5f",
        version=_VERSION.format(guid="2750c040-1d4a-4149-99fe-0512785f2d5f"),
        specification="EXTERNAL_PREREQUISITES_NOT_MET if the bdqval:sourceAuthority is not "
        "available; INTERNAL_PREREQUISITES_NOT_MET if all of the fields "
        "dwc:kingdom dwc:phylum, dwc:class, dwc:order, dwc:superfamily, "
        "dwc:family, dwc:subfamily, dwc:tribe, dwc:subtribe, dwc:genus are "
        "bdqval:Empty; COMPLIANT if the combination of values of higher "
        "classification taxonomic terms (dwc:kingdom, dwc:phylum, dwc:class, "
        "dwc:order, dwc:superfamily, dwc:family, dwc:subfamily, dwc:tribe, "
        "dwc:subtribe, dwc:genus) are consistent with the lowest ranking matched "
        "element in the bdqval:sourceAuthority; otherwise NOT_COMPLIANT",
    )
    def validation_classification_consistent(
        kingdom: Annotated[str | None, ActedUpon("dwc:kingdom")],
        phylum: Annotated[str | None, ActedUpon("dwc:phylum")],
        class_: Annotated[str | None, ActedUpon("dwc:class")],
        order: Annotated[str | None, ActedUpon("dwc:order")],
        superfamily: Annotated[str | None, ActedUpon("dwc:superfamily")],
        family: Annotated[str | None, ActedUpon("dwc:family")],
        subfamily: Annotated[str | None, ActedUpon("dwc:subfamily")],
        tribe: Annotated[str | None, ActedUpon("dwc:tribe")],
        subtribe: Annotated[str | None, ActedUpon("dwc:subtribe")],
        genus: Annotated[str | None, ActedUpon("dwc:genus")],
        source_authority: Annotated[
            str | None, Parameter("bdqval:sourceAuthority")
        ] = DEFAULT_AUTHORITY,
    ) -> DQResponse[ComplianceValue]:
        try:
            source = parse_source(source_authority)
        except UnsupportedAuthority as error:
            return _external(str(error))
        values = [
            "" if is_empty(v) else str(v).strip()
            for v in (
                kingdom,
                phylum,
                class_,
                order,
                superfamily,
                family,
                subfamily,
                tribe,
                subtribe,
                genus,
            )
        ]
        lowest = next((i for i in _LOWEST_FIRST if values[i]), None)
        if lowest is None:
            return DQResponse(
                ResultState.INTERNAL_PREREQUISITES_NOT_MET,
                None,
                "No value provided for any of the higher classification terms.",
            )
        rank = _CLASSIFICATION_RANKS[lowest]
        try:
            if source.kind not in (Kind.COL, Kind.WORMS, Kind.IRMNG):
                raise UnsupportedAuthority(
                    f"source authority [{source.name}] is not supported by this Test"
                )
            usages = _at_rank(context, source, values[lowest], rank)
            if not usages:
                return DQResponse(
                    ResultState.RUN_HAS_RESULT,
                    ComplianceValue.NOT_COMPLIANT,
                    f"{rank} [{values[lowest]}] not found in {source.name}.",
                )
            shifted: list[bool] | None = None
            for usage in usages:
                shifted = _classification_agrees(context, source, usage, lowest, values)
                if shifted is not None:
                    break
            if shifted is None:
                return DQResponse(
                    ResultState.RUN_HAS_RESULT,
                    ComplianceValue.NOT_COMPLIANT,
                    f"No matching classification found in {source.name}.",
                )
            consistent = _hierarchy(
                context,
                source,
                {
                    "kingdom": "" if shifted[0] else values[0],
                    "phylum": "" if shifted[1] else values[1],
                    "class": "" if shifted[2] else values[2],
                    "order": "" if shifted[3] else values[3],
                    "family": values[5],
                    "subfamily": values[6],
                    "genus": values[9],
                },
            )
        except (UnsupportedAuthority, ServiceUnavailable) as error:
            return _external(str(error))
        return DQResponse(
            ResultState.RUN_HAS_RESULT,
            ComplianceValue.COMPLIANT if consistent else ComplianceValue.NOT_COMPLIANT,
            f"The higher classification is {'' if consistent else 'not '}consistent with "
            f"the lowest ranking taxon [{values[lowest]}] in {source.name}.",
        )

    return validation_classification_consistent


def _classification_agrees(
    context: Context, source: Source, usage: Usage, lowest: int, values: list[str]
) -> list[bool] | None:
    """For each rank above ``lowest``, whether its value was matched at another rank, or None."""
    shifted = [False] * len(_CLASSIFICATION_RANKS)
    for index in range(lowest):
        rank = _CLASSIFICATION_RANKS[index]
        if _same_or_synonym(context, source, values[index], usage.at_rank(rank.lower()), rank):
            continue
        # above the family a name may sit at another rank in the authority (tdwg/bdq#123)
        if index < _FAMILY_INDEX and usage.has_name_above_family(values[index]):
            shifted[index] = True
            continue
        return None
    return shifted
