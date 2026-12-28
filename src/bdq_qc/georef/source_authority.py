"""The ``bdqval:sourceAuthority`` names of the georeferencing Tests (``GeoRefSourceAuthority``).

Java matches the whole string case-insensitively against fixed names and throws for any other.
The Tests turn a name that Java rejects, including the ``https://invalid/`` URLs of the
validation data (Java's ``INVALID`` authority), and an authority a Test does not support into
``EXTERNAL_PREREQUISITES_NOT_MET``.
"""

import enum


class Authority(enum.Enum):
    ADM1_UNION_EEZ = enum.auto()
    GADM_ADM1 = enum.auto()
    DATAHUB = enum.auto()
    NE_ADMIN_0 = enum.auto()
    NE_ADMIN_1 = enum.auto()
    NE_LAND_UNION_ISLANDS = enum.auto()
    GETTY_TGN = enum.auto()
    GBIF_CENTROIDS = enum.auto()


GETTY_TGN_NAME = "The Getty Thesaurus of Geographic Names (TGN)"

_NAMES = {
    "ADM1 BOUNDARIES UNION EEZ": Authority.ADM1_UNION_EEZ,
    "ADM1 BOUNDARIES SPATIAL UNION WITH EXCLUSIVE ECONOMIC ZONES": Authority.ADM1_UNION_EEZ,
    "10M-ADMIN-1 BOUNDARIES UNION WITH EXCLUSIVE ECONOMIC ZONES": Authority.ADM1_UNION_EEZ,
    "ADM1 BOUNDARIES": Authority.GADM_ADM1,
    "DATAHUB.IO": Authority.DATAHUB,
    "DATAHUB": Authority.DATAHUB,
    "NE_10M_ADMIN_0_COUNTRIES": Authority.NE_ADMIN_0,
    "10M-ADMIN-1 BOUNDARIES": Authority.NE_ADMIN_1,
    "UNION OF NATURALEARTH 10M-PHYSICAL-VECTORS FOR LAND AND NATURALEARTH MINOR ISLANDS": (
        Authority.NE_LAND_UNION_ISLANDS
    ),
    "NE_LAND_UNION_ISLANDS": Authority.NE_LAND_UNION_ISLANDS,
    "THE GETTY THESAURUS OF GEOGRAPHIC NAMES (TGN)": Authority.GETTY_TGN,
    "GETTY TGN": Authority.GETTY_TGN,
    "GBIF CATALOGUE OF COUNTRY CENTROIDES": Authority.GBIF_CENTROIDS,
    "GBIF CATALOGUE OF COUNTRY CENTROIDS": Authority.GBIF_CENTROIDS,
    "CATALOGUE-OF-CENTROIDS": Authority.GBIF_CENTROIDS,
}


def parse_authority(name: str | None) -> Authority | None:
    """The authority for ``name``, or None where Java throws or for an INVALID one."""
    return _NAMES.get((name or "").upper())
