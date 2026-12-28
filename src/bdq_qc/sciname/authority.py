"""Name authorities for the ``*_FOUND`` Tests: which one, and how to ask it.

``bdqval:sourceAuthority`` is a string. :func:`parse_source` turns it into a
:class:`Source` (Catalogue of Life, a GBIF checklist, WoRMS or IRMNG), or
raises :class:`UnsupportedAuthority`. The clients then ask the authority
through a provider of the Context: Catalogue of Life through ChecklistBank,
GBIF checklists through the GBIF species API, WoRMS and IRMNG through their
Aphia REST services. A service that cannot answer, or answers with something
unreadable, raises ServiceUnavailable; it is never a scientific "not found".
"""

import re
import urllib.parse
from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum

from bdq_qc.ffdq import Context, Provider, Request, ServiceUnavailable, is_empty
from bdq_qc.providers import CATALOGUE_OF_LIFE, GBIF_SPECIES, IRMNG, WORMS

COL_SEARCH = "https://api.checklistbank.org/dataset/{key}/nameusage/search"
GBIF_SPECIES_URL = "https://api.gbif.org/v1/species/"
WORMS_URL = "https://www.marinespecies.org/rest/AphiaRecordsByName/"
IRMNG_URL = "https://www.irmng.org/rest/AphiaRecordsByName/"
DEFAULT_AUTHORITY = "CatalogOfLife:Latest"
PAGE_LIMIT = "100"


class UnsupportedAuthority(Exception):
    """The source authority is unknown, unavailable or not one that can be queried."""


class Kind(str, Enum):
    COL = "col"
    GBIF = "gbif"
    WORMS = "worms"
    IRMNG = "irmng"


@dataclass(frozen=True)
class Source:
    kind: Kind
    key: str  # ChecklistBank dataset key, GBIF dataset key, or ""
    name: str  # for comments

    @property
    def provider(self) -> str:
        return {
            Kind.COL: CATALOGUE_OF_LIFE,
            Kind.GBIF: GBIF_SPECIES,
            Kind.WORMS: WORMS,
            Kind.IRMNG: IRMNG,
        }[self.kind]


_GBIF_CHECKLISTS = {
    "GBIF_BACKBONE_TAXONOMY": ("d7dddbf4-2cf0-4f39-9b2a-bb099caae36c", "GBIF Backbone Taxonomy"),
    "GBIF_COL": ("7ddf754f-d193-4cc9-b351-99906754a03b", "Catalogue of Life in GBIF"),
    "GBIF_FAUNA_EUROPAEA": ("90d9e8a6-0ce1-472d-b682-3451095dbc5a", "Fauna Europaea in GBIF"),
    "GBIF_INDEX_FUNGORUM": ("bf3db7c9-5e5d-4fd0-bd5b-94539eaf9598", "Index Fungorum in GBIF"),
    "GBIF_IPNI": ("046bbc50-cae2-47ff-aa43-729fbf53f7c5", "IPNI in GBIF"),
    "GBIF_ITIS": ("9ca92552-f23a-41a8-a140-01abaa31c931", "ITIS in GBIF"),
    "GBIF_PALEOBIOLOGY_DATABASE": (
        "c33ce2f2-c3cc-43a5-a380-fe4526d63650",
        "Paleobiology Database in GBIF",
    ),
    "GBIF_UKSI": ("dbaa27eb-29e7-4cbb-8eab-3f689cfce116", "UK Species Inventory in GBIF"),
}
_GBIF_NAMES = {"gbif backbone taxonomy": "GBIF_BACKBONE_TAXONOMY"} | {
    k.lower(): k for k in _GBIF_CHECKLISTS
}
_COL_NAMES = {
    "catalogue_of_life",
    "col",
    "catalogue of life",
    "catalogue of life (col)",
}
_WORMS_NAMES = {"worms", "marinespecies.org", "world register of marine species (worms)"}
_IRMNG_NAMES = {"irmng", "irmng.org"}
_COL_PIN = re.compile(r"catalogoflife:([A-Za-z0-9.]+)", re.IGNORECASE)
_COL_URL = re.compile(r"https?://(?:www\.)?catalogueoflife\.org/?", re.IGNORECASE)
_COL_API = re.compile(r"https?://api\.checklistbank\.org/dataset/(\d+|3LR)/?", re.IGNORECASE)
_GBIF_DOI = "https://doi.org/10.15468/39omei"


def parse_source(text: str | None, default: str = DEFAULT_AUTHORITY) -> Source:
    """The authority named by ``text`` (the default if it is Empty).

    Names are compared ignoring case and surrounding spaces. Raises
    :class:`UnsupportedAuthority` for the reserved ``https://invalid/`` address
    (a service that is not available), for APNI and for an arbitrary GBIF
    checklist, which are not supported, and for anything unrecognised.
    """
    value = (default if is_empty(text) else str(text)).strip()
    lowered = value.lower()
    if lowered.startswith("https://invalid/"):
        raise UnsupportedAuthority(f"source authority [{value}] is not available")
    pin = _COL_PIN.fullmatch(value)
    if pin:
        key = "3LR" if pin.group(1).lower() == "latest" else pin.group(1)
        return Source(Kind.COL, key, f"Catalogue of Life ({pin.group(1)})")
    api = _COL_API.fullmatch(value)
    if api:
        return Source(Kind.COL, api.group(1).upper(), f"Catalogue of Life ({api.group(1).upper()})")
    if lowered in _COL_NAMES or _COL_URL.fullmatch(value):
        return Source(Kind.COL, "3LR", "Catalogue of Life (latest release)")
    checklist = _GBIF_NAMES.get(lowered) or ("GBIF_BACKBONE_TAXONOMY" if value == _GBIF_DOI else "")
    if checklist:
        key, name = _GBIF_CHECKLISTS[checklist]
        return Source(Kind.GBIF, key, name)
    if lowered in _WORMS_NAMES:
        return Source(Kind.WORMS, "", "World Register of Marine Species")
    if lowered in _IRMNG_NAMES:
        return Source(Kind.IRMNG, "", "IRMNG")
    raise UnsupportedAuthority(f"unsupported source authority [{value}]")


# Aphia taxonRankID of each rank (WoRMS and IRMNG share the table).
APHIA_RANKS = {
    "kingdom": 10,
    "subkingdom": 20,
    "phylum": 30,
    "subphylum": 40,
    "superclass": 50,
    "class": 60,
    "subclass": 70,
    "infraclass": 80,
    "superorder": 90,
    "order": 100,
    "suborder": 110,
    "infraorder": 120,
    "superfamily": 130,
    "family": 140,
    "subfamily": 150,
    "tribe": 160,
    "subtribe": 170,
    "genus": 180,
    "subgenus": 190,
    "section": 200,
    "subsection": 210,
    "species": 220,
    "subspecies": 230,
    "variety": 240,
    "subvariety": 250,
    "form": 260,
    "subform": 270,
    "mutatio": 280,
}
_MARKERS = re.compile(
    r"\b(?:subsp|ssp|var|subvar|f|forma|subf|nothosubsp|nothovar|nothof|cv)\.?(?=\s|$)",
    re.IGNORECASE,
)


def _plain_name(name: str) -> str:
    return " ".join(_MARKERS.sub(" ", name).split()).casefold()


def _json(
    provider: Provider,
    request: Request,
    authority: str,
    *,
    missing_ok: bool = False,
    empty_ok: bool = False,
) -> object:
    """The decoded JSON answer; ``None`` for an accepted empty answer."""
    response = provider.fetch(request)
    if missing_ok and response.status in (404, 204):  # not found
        return None
    if response.status != 200:
        raise ServiceUnavailable(f"{authority}: status {response.status}")
    if not response.body.strip():
        if empty_ok:
            return None
        raise ServiceUnavailable(f"{authority}: empty answer")
    try:
        return response.json()
    except ValueError as error:
        raise ServiceUnavailable(f"{authority}: unreadable answer") from error


def _records(data: object, authority: str, key: str | None) -> list[dict[str, object]]:
    items = data.get(key) if key and isinstance(data, dict) else data
    if items is None and key:
        raise ServiceUnavailable(f"{authority}: unexpected answer")
    if not isinstance(items, list) or not all(isinstance(i, dict) for i in items):
        raise ServiceUnavailable(f"{authority}: unexpected answer")
    return items


def _text(value: object) -> str:
    return value if isinstance(value, str) else ""


def _col(provider: Provider, source: Source, name: str, rank: str) -> bool:
    request = Request.of(
        COL_SEARCH.format(key=urllib.parse.quote(source.key, safe="")),
        {
            "q": name,
            "type": "EXACT",
            "content": "SCIENTIFIC_NAME",
            "limit": PAGE_LIMIT,
            "rank": rank.lower(),
        },
    )
    data = _json(provider, request, source.name, missing_ok=True)
    if data is None:
        return False
    if not isinstance(data, dict):
        raise ServiceUnavailable(f"{source.name}: unexpected answer")
    if "result" not in data and data.get("total") == 0:
        return False  # ChecklistBank leaves the list out of an empty answer
    results = _records(data, source.name, "result")
    wanted = _plain_name(name)
    for result in results:
        usage = result.get("usage")
        scientific = usage.get("name") if isinstance(usage, dict) else None
        if not isinstance(scientific, dict):
            raise ServiceUnavailable(f"{source.name}: unexpected answer")
        if (
            _plain_name(_text(scientific.get("scientificName"))) == wanted
            and _text(scientific.get("rank")).lower() == rank.lower()
        ):
            return True
    return False


def _gbif(provider: Provider, source: Source, name: str, rank: str) -> bool:
    request = Request.of(
        GBIF_SPECIES_URL, {"name": name, "limit": PAGE_LIMIT, "datasetKey": source.key}
    )
    data = _json(provider, request, source.name)
    for result in _records(data, source.name, "results"):
        if (
            _text(result.get("rank")).lower() == rank.lower()
            and _text(result.get("canonicalName")).casefold() == name.casefold()
        ):
            return True
    return False


def _aphia(url: str) -> Callable[[Provider, Source, str, str], bool]:
    def lookup(provider: Provider, source: Source, name: str, rank: str) -> bool:
        number = APHIA_RANKS.get(rank.lower())
        if number is None:
            raise ServiceUnavailable(f"{source.name}: no rank number for {rank}")
        request = Request.of(
            url + urllib.parse.quote(name, safe=""),
            {"like": "false", "marine_only": "false", "offset": "1"},
        )
        data = _json(provider, request, source.name, missing_ok=True, empty_ok=True)
        if data is None:
            return False
        for record in _records(data, source.name, None):
            if (
                _text(record.get("scientificname")).casefold() == name.casefold()
                and record.get("taxonRankID") == number
            ):
                return True
        return False

    return lookup


_CLIENTS: dict[Kind, Callable[[Provider, Source, str, str], bool]] = {
    Kind.COL: _col,
    Kind.GBIF: _gbif,
    Kind.WORMS: _aphia(WORMS_URL),
    Kind.IRMNG: _aphia(IRMNG_URL),
}


def found_at_rank(context: Context, source: Source, name: str, rank: str) -> bool:
    """True if ``source`` has ``name`` (exact, ignoring case) at ``rank``.

    Raises ServiceUnavailable if the service fails, answers with an error
    status other than not-found, or answers with something unreadable.
    """
    return _CLIENTS[source.kind](context.provider(source.provider), source, name.strip(), rank)
