"""Name usages from Catalogue of Life, WoRMS and IRMNG, for the Taxon Tests of Step 12.

A port of the Java ``COLService`` lookups (``lookupName``, ``lookupTaxonAtRank``,
``lookupTaxonByID``, ``lookupSynonyms``) and the ``lookupTaxon`` and
``lookupTaxonByID`` of ``WoRMSService`` and ``IRMNGService``. Every function
raises ``ServiceUnavailable`` when the service fails or answers with something
unreadable; "no such name" is an empty list or ``None``, never an exception.
"""

import re
import urllib.parse
from dataclasses import dataclass, field

from bdq_qc.ffdq import Context, Request, ServiceUnavailable

from .authority import (
    APHIA_RANKS,
    COL_SEARCH,
    IRMNG_URL,
    PAGE_LIMIT,
    WORMS_URL,
    Kind,
    Source,
    _json,
    _text,
)

COL_DATASET = "https://api.checklistbank.org/dataset/{key}/"
COL_ID = re.compile(
    r"^(?:https?://(?:www\.)?catalogueoflife\.org/data/taxon/|https?://identifiers\.org/col:"
    r"|https?://bioregistry\.io/col:|col:|COL:)([A-Za-z0-9]+)/?$"
)
LSID_PREFIX = {
    Kind.WORMS: "urn:lsid:marinespecies.org:taxname:",
    Kind.IRMNG: "urn:lsid:irmng.org:taxname:",
}
APHIA_ID_FIELD = {Kind.WORMS: "AphiaID", Kind.IRMNG: "IRMNG_ID"}
APHIA_BY_ID = {
    Kind.WORMS: "https://www.marinespecies.org/rest/AphiaRecordByAphiaID/",
    Kind.IRMNG: "https://www.irmng.org/rest/AphiaRecordByIRMNG_ID/",
}
APHIA_BY_NAME = {Kind.WORMS: WORMS_URL, Kind.IRMNG: IRMNG_URL}
COL_RANKS = (
    "kingdom",
    "phylum",
    "class",
    "order",
    "superfamily",
    "family",
    "subfamily",
    "tribe",
    "subtribe",
    "genus",
)
# ChecklistBank ranks at or below the family, which end the part of a classification above it.
RANKS_AT_OR_BELOW_FAMILY = frozenset(
    {
        "family",
        "subfamily",
        "infrafamily",
        "supertribe",
        "tribe",
        "subtribe",
        "infratribe",
        "genus",
        "subgenus",
        "infrageneric name",
        "section",
        "subsection",
        "series",
        "species aggregate",
        "species",
        "subspecies",
        "infraspecific name",
        "variety",
        "form",
    }
)
_RANK_MARKER = re.compile(
    r"\s(?:subsp|ssp|var|subvar|f|forma|subf|nothosubsp|nothovar|nothof|cv)\.?(?=\s)",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class Usage:
    """A name usage: the Java ``NameUsage`` fields these Tests read."""

    canonical: str
    authorship: str
    rank: str
    status: str
    guid: str
    key: str
    accepted_key: str
    higher: dict[str, str] = field(default_factory=dict)
    above_family: tuple[str, ...] | None = None

    def at_rank(self, rank: str) -> str:
        return self.higher.get(rank, "")

    def has_name_above_family(self, name: str) -> bool:
        if not name.strip():
            return False
        names = self.above_family
        if names is None:
            names = tuple(self.at_rank(r) for r in COL_RANKS[:5])
        return any(n.strip().casefold() == name.strip().casefold() for n in names if n)

    @property
    def scientific_name(self) -> str:
        return f"{self.canonical} {self.authorship}" if self.authorship else self.canonical


def id_from_scientific_name_id(value: str | None) -> str | None:
    match = COL_ID.match(value.strip()) if value else None
    return match.group(1) if match else None


def same_name_ignoring_rank_markers(col_name: str, name: str) -> bool:
    if col_name.strip().casefold() == name.strip().casefold():
        return True
    return _strip_markers(col_name).casefold() == _strip_markers(name).casefold()


def _strip_markers(name: str) -> str:
    return _RANK_MARKER.sub("", " " + " ".join(name.split()) + " ").strip()


def _dataset(source: Source) -> str:
    return COL_DATASET.format(key=urllib.parse.quote(source.key, safe=""))


def _col_usage(usage: object, classification: object) -> Usage | None:
    if not isinstance(usage, dict) or not isinstance(usage.get("name"), dict):
        return None
    name = usage["name"]
    uid = str(usage.get("id") or "").strip()
    canonical = str(name.get("scientificName") or "").strip()
    rank = str(name.get("rank") or "").strip()
    accepted = usage.get("accepted")
    accepted_key = uid
    if isinstance(accepted, dict) and accepted.get("id") is not None:
        accepted_key = str(accepted["id"]).strip() or uid
    higher: dict[str, str] = {}
    above: tuple[str, ...] | None = None
    if isinstance(classification, list):
        taken: dict[str, str] = {}
        names: list[str] = []
        above_done = False
        for item in classification:
            if not isinstance(item, dict):
                continue
            item_id = str(item.get("id") or "").strip()
            item_rank = str(item.get("rank") or "").strip().lower()
            if item_id != uid and item_rank not in taken:
                taken[item_rank] = str(item.get("name") or "").strip()
            if not above_done:
                if item_id == uid or item_rank in RANKS_AT_OR_BELOW_FAMILY:
                    above_done = True
                else:
                    names.append(str(item.get("name") or "").strip())
        higher = {r: taken[r] for r in COL_RANKS if r in taken}
        above = tuple(names)
    # a name at one of these ranks is its own value at that rank
    if rank.lower() == "kingdom" and "kingdom" not in higher:
        higher["kingdom"] = canonical
    if rank.lower() == "genus" and "genus" not in higher:
        higher["genus"] = canonical
    return Usage(
        canonical=canonical,
        authorship=str(name.get("authorship") or "").strip(),
        rank=rank,
        status=str(usage.get("status") or "").strip().upper().replace(" ", "_"),
        guid=f"col:{uid}" if uid else "",
        key=uid,
        accepted_key=accepted_key,
        higher=higher,
        above_family=above,
    )


def col_lookup(context: Context, source: Source, name: str, rank: str | None) -> list[Usage]:
    """Usages named exactly ``name`` (ignoring rank markers), at ``rank`` if given."""
    if not name.strip():
        return []
    params = {
        "q": name.strip(),
        "type": "EXACT",
        "content": "SCIENTIFIC_NAME",
        "limit": PAGE_LIMIT,
    }
    if rank:
        params["rank"] = rank.strip().lower()
    request = Request.of(COL_SEARCH.format(key=urllib.parse.quote(source.key, safe="")), params)
    data = _json(context.provider(source.provider), request, source.name, missing_ok=True)
    if data is None:
        return []
    if not isinstance(data, dict):
        raise ServiceUnavailable(f"{source.name}: unexpected answer")
    if "result" not in data and data.get("total") == 0:
        return []  # ChecklistBank leaves the list out of an empty answer
    results = data.get("result")
    if not isinstance(results, list):
        raise ServiceUnavailable(f"{source.name}: unexpected answer")
    found = []
    for item in results:
        if not isinstance(item, dict):
            raise ServiceUnavailable(f"{source.name}: unexpected answer")
        usage = _col_usage(item.get("usage"), item.get("classification"))
        if (
            usage is not None
            and same_name_ignoring_rank_markers(usage.canonical, name)
            and (not rank or usage.rank.casefold() == rank.strip().casefold())
        ):
            found.append(usage)
    return found


def col_by_id(context: Context, source: Source, identifier: str) -> Usage | None:
    """The usage with ``identifier`` (and its classification), or None if there is none."""
    provider = context.provider(source.provider)
    quoted = urllib.parse.quote(identifier, safe="")
    body = _json(
        provider, Request.of(f"{_dataset(source)}nameusage/{quoted}"), source.name, missing_ok=True
    )
    if not isinstance(body, dict):
        if body is None:
            return None
        raise ServiceUnavailable(f"{source.name}: unexpected answer")
    # the classification of a synonym is that of its accepted name
    accepted = body.get("accepted")
    class_id = identifier
    if isinstance(accepted, dict) and accepted.get("id") is not None:
        class_id = str(accepted["id"])
    classification = _json(
        provider,
        Request.of(
            f"{_dataset(source)}taxon/{urllib.parse.quote(class_id, safe='')}/classification"
        ),
        source.name,
        missing_ok=True,
    )
    return _col_usage(body, classification)


def col_synonyms(context: Context, source: Source, identifier: str) -> list[Usage]:
    quoted = urllib.parse.quote(identifier, safe="")
    body = _json(
        context.provider(source.provider),
        Request.of(f"{_dataset(source)}taxon/{quoted}/synonyms"),
        source.name,
        missing_ok=True,
    )
    if body is None:
        return []
    if not isinstance(body, dict):
        raise ServiceUnavailable(f"{source.name}: unexpected answer")
    found = []
    for group in ("homotypic", "heterotypic", "misapplied"):
        for item in body.get(group) or []:
            usage = _col_usage(item, None)
            if usage is not None:
                found.append(usage)
    return found


def _aphia_usage(record: dict[str, object], kind: Kind) -> Usage:
    identifier = str(record.get(APHIA_ID_FIELD[kind]) or "")
    guid = _text(record.get("lsid")) or (LSID_PREFIX[kind] + identifier if identifier else "")
    valid = record.get("valid_" + APHIA_ID_FIELD[kind])
    higher = {
        rank: _text(record.get(rank))
        for rank in ("kingdom", "phylum", "class", "order", "family", "genus")
    }
    return Usage(
        canonical=_text(record.get("scientificname")),
        authorship=_text(record.get("authority")),
        rank=_text(record.get("rank")),
        status="",
        guid=guid,
        key=identifier,
        accepted_key=str(valid) if valid is not None else identifier,
        higher=higher,
    )


def aphia_lookup(
    context: Context, source: Source, name: str, rank: str | None = None
) -> list[Usage]:
    """Records of WoRMS or IRMNG whose name equals ``name``, ignoring case, and with the
    rank ``rank`` where one is given (the Java ``lookupTaxonAtRank``)."""
    rank_id = APHIA_RANKS.get(rank.lower()) if rank is not None else None
    if rank is not None and rank_id is None:
        raise ServiceUnavailable(f"{source.name}: no rank number for {rank}")
    if not name.strip():
        return []
    request = Request.of(
        APHIA_BY_NAME[source.kind] + urllib.parse.quote(name, safe=""),
        {"like": "false", "marine_only": "false", "offset": "1"},
    )
    data = _json(
        context.provider(source.provider), request, source.name, missing_ok=True, empty_ok=True
    )
    if data is None:
        return []
    if not isinstance(data, list):
        raise ServiceUnavailable(f"{source.name}: unexpected answer")
    return [
        _aphia_usage(record, source.kind)
        for record in data
        if isinstance(record, dict)
        and _text(record.get("scientificname")).casefold() == name.casefold()
        and (rank_id is None or record.get("taxonRankID") == rank_id)
    ]


def aphia_by_id(context: Context, source: Source, identifier: str) -> Usage | None:
    """The record with the integer ``identifier``, or None if there is none."""
    request = Request.of(APHIA_BY_ID[source.kind] + identifier)
    data = _json(
        context.provider(source.provider), request, source.name, missing_ok=True, empty_ok=True
    )
    if data is None:
        return None
    if not isinstance(data, dict):
        raise ServiceUnavailable(f"{source.name}: unexpected answer")
    if not _text(data.get("scientificname")):
        return None
    return _aphia_usage(data, source.kind)
