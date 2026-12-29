"""The WoRMS habitat lookup of VALIDATION_COORDINATESTERRESTRIALMARINE_CONSISTENT.

Java reference: ``WoRMSService.validate`` (sci_name_qc) and ``habitatFor``, as the Test uses them.
Only the matches the Test accepts are reproduced: a name matched exactly, with an exact or
plausible authorship, or one of several records with the same name and authorship. The fuzzy
match of ``aphiaRecordsByMatchNames`` can never be accepted by the Test, so it is not asked.
"""

import urllib.parse
from dataclasses import dataclass
from typing import Any

from bdq_qc.ffdq import Context, Request, ServiceUnavailable
from bdq_qc.sciname import authorship
from bdq_qc.sciname.authority import Kind, Source, _json, parse_source
from bdq_qc.sciname.name_usage import APHIA_BY_ID, APHIA_BY_NAME


@dataclass(frozen=True)
class Habitat:
    """The Test's reading of the habitat flags: None where WoRMS does not say."""

    marine: bool | None = None
    non_marine: bool | None = None


def worms_source() -> Source:
    return parse_source("worms")


def _records(context: Context, source: Source, name: str) -> list[dict[str, Any]]:
    request = Request.of(
        APHIA_BY_NAME[Kind.WORMS] + urllib.parse.quote(name, safe=""),
        {"like": "false", "marine_only": "false", "offset": "1"},
    )
    data = _json(
        context.provider(source.provider), request, source.name, missing_ok=True, empty_ok=True
    )
    if data is None:
        return []
    if not isinstance(data, list):
        raise ServiceUnavailable(f"{source.name}: unexpected answer")
    return [record for record in data if isinstance(record, dict)]


def _flag(record: dict[str, Any], key: str) -> str:
    """Java's ``Boolean.toString`` of a flag, "" where the record has none."""
    value = record.get(key)
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int):
        return "true" if value else "false"
    return str(value)


def _text(value: object) -> str | None:
    return value if isinstance(value, str) else None


def _matched(records: list[dict[str, Any]], name: str, authority: str) -> dict[str, Any] | None:
    if len(records) > 1:
        for record in records:
            if (
                _text(record.get("scientificname")) == name
                and _text(record.get("authority")) == authority
            ):
                return record
        # Java then takes the closest plausible record, which the Test accepts only with an
        # empty authorship, where it throws a NullPointerException (no name match description).
        return None
    for record in records:
        if _text(record.get("scientificname")) != name:
            continue
        found = _text(record.get("authority"))
        if found is not None and found == authority:
            return record
        if found is not None:
            match = authorship.compare_for(authority, found, None).match_type
            if authorship.is_plausible_author_match(match):
                return record
    return None


def habitat_of(context: Context, name: str, authority: str) -> Habitat:
    """The habitat of the WoRMS record matching ``name`` and ``authority`` (empty if none)."""
    if name.strip() == "?" or name.strip().startswith("? "):
        return Habitat()
    source = worms_source()
    record = _matched(_records(context, source, name), name, authority)
    if record is None:
        return Habitat()
    identifier = record.get("AphiaID")
    if identifier is None:
        return Habitat()
    request = Request.of(APHIA_BY_ID[Kind.WORMS] + str(identifier))
    full = _json(
        context.provider(source.provider), request, source.name, missing_ok=True, empty_ok=True
    )
    if full is None:
        return Habitat()
    if not isinstance(full, dict):
        raise ServiceUnavailable(f"{source.name}: unexpected answer")
    brackish = _flag(full, "isBrackish")
    marine = _flag(full, "isMarine")
    freshwater = _flag(full, "isFreshwater")
    terrestrial = _flag(full, "isTerrestrial")
    if brackish == "true":
        return Habitat(True, True)
    marine_value: bool | None = None
    non_marine: bool | None = None
    if marine in ("true", "false"):
        marine_value = marine == "true"
    if freshwater == "true":
        non_marine = True
    elif freshwater == "false" and terrestrial in ("true", "false"):
        non_marine = terrestrial == "true"
    return Habitat(marine_value, non_marine)
