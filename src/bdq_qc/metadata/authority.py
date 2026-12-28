"""``bdqval:sourceAuthority`` values of the metadata Tests.

A Test is given the name or the address of an authority as a string. Names
are compared ignoring case (as the Java implementation does); addresses
exactly. An authority that is not recognised, or is not one the Test can
use, means the Test cannot be run: EXTERNAL_PREREQUISITES_NOT_MET.
"""

from enum import Enum

from bdq_qc.ffdq import is_empty


class Authority(str, Enum):
    DWC_BASISOFRECORD = "DWC_BASISOFRECORD"
    DWC_OCCURRENCE_STATUS = "DWC_OCCURRENCE_STATUS"
    CREATIVE_COMMONS = "CREATIVE_COMMONS"
    GBIF_LIFESTAGE = "GBIF_LIFESTAGE"
    GBIF_PATHWAY = "GBIF_PATHWAY"
    GBIF_TYPESTATUS = "GBIF_TYPESTATUS"
    GBIF_SEX = "GBIF_SEX"
    GBIF_DEGREEOFESTABLISHMENT = "GBIF_DEGREEOFESTABLISHMENT"
    GBIF_ESTABLISHMENTMEANS = "GBIF_ESTABLISHMENTMEANS"
    GBIF_OCCURRENCESTATUS = "GBIF_OCCURRENCESTATUS"
    INVALID = "INVALID"


class UnsupportedAuthority(Exception):
    """The source authority is unknown or cannot be used by the Test."""


# Case-insensitive names, and exact addresses, with the Java spellings kept
# where the standard's Specifications use them.
_NAMES = {
    "darwin core basisofrecord": Authority.DWC_BASISOFRECORD,
    "dwc:basisofrecord": Authority.DWC_BASISOFRECORD,
    "regex present/absent": Authority.DWC_OCCURRENCE_STATUS,
    "darwin core recommended occurrencestatus values": Authority.DWC_OCCURRENCE_STATUS,
    "dwc:occurrencestatus": Authority.DWC_OCCURRENCE_STATUS,
    "creative commons": Authority.CREATIVE_COMMONS,
    "creative commons 4.0 licenses or cc0": Authority.CREATIVE_COMMONS,
    "gbif lifestage vocabulary": Authority.GBIF_LIFESTAGE,
    "gbif occurrencestatus vocabulary": Authority.GBIF_OCCURRENCESTATUS,
    "gbif pathway vocabulary": Authority.GBIF_PATHWAY,
    "pathway controlled vocabulary list of terms": Authority.GBIF_PATHWAY,
    "darwin core pathway": Authority.GBIF_PATHWAY,
    "darwin core sex": Authority.GBIF_SEX,
    "darwin core typestatus": Authority.GBIF_TYPESTATUS,
    "gbif typestatus vocabulary": Authority.GBIF_TYPESTATUS,
    "gbif sex vocabulary": Authority.GBIF_SEX,
    "gbif establishmentmeans vocabulary": Authority.GBIF_ESTABLISHMENTMEANS,
    "establishment means controlled vocabulary list of terms": Authority.GBIF_ESTABLISHMENTMEANS,
    "darwin core establishmentmeans": Authority.GBIF_ESTABLISHMENTMEANS,
    "gbif degreeofestablishment vocabulary": Authority.GBIF_DEGREEOFESTABLISHMENT,
    "degree of establishment controlled vocabulary list of terms": (
        Authority.GBIF_DEGREEOFESTABLISHMENT
    ),
}
_ADDRESSES = {
    "https://dwc.tdwg.org/terms/#dwc:basisOfRecord": Authority.DWC_BASISOFRECORD,
    "https://api.gbif.org/v1/vocabularies/LifeStage": Authority.GBIF_LIFESTAGE,
    "https://api.gbif.org/v1/vocabularies/OccurrenceStatus": Authority.GBIF_OCCURRENCESTATUS,
    "https://api.gbif.org/v1/vocabularies/Pathway": Authority.GBIF_PATHWAY,
    "https://api.gbif.org/v1/vocabularies/TypeStatus": Authority.GBIF_TYPESTATUS,
    "https://api.gbif.org/v1/vocabularies/Sex": Authority.GBIF_SEX,
    "https://api.gbif.org/v1/vocabularies/EstablishmentMeans": Authority.GBIF_ESTABLISHMENTMEANS,
    # the Java implementation recognises this misspelling; keep accepting it
    "https://api.gbif.org/v1/vocabularies/EstabllishmentMeans": Authority.GBIF_ESTABLISHMENTMEANS,
    "https://api.gbif.org/v1/vocabularies/DegreeOfEstablishment": (
        Authority.GBIF_DEGREEOFESTABLISHMENT
    ),
}


def parse_authority(text: str | None, default: Authority) -> Authority:
    """The authority named by ``text``; ``default`` if it is Empty.

    Raises :class:`UnsupportedAuthority` if the text names no known
    authority or is the reserved ``https://invalid/`` address that the
    validation data uses for a service that is not available.
    """
    if is_empty(text):
        return default
    assert text is not None
    value = text.strip()
    if value.lower().startswith("https://invalid/"):
        raise UnsupportedAuthority(f"source authority [{value}] is not available")
    found = _ADDRESSES.get(value) or _NAMES.get(value.lower())
    if found is None:
        raise UnsupportedAuthority(f"unsupported source authority [{value}]")
    return found


def require(text: str | None, default: Authority, *accepted: Authority) -> Authority:
    """Like :func:`parse_authority`, but only for authorities the Test can use."""
    found = parse_authority(text, default)
    if found not in accepted:
        raise UnsupportedAuthority(f"source authority [{text}] does not apply to this Test")
    return found
