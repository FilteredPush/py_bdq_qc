"""Providers: HTTP, recorded/replayed, and cached access to authorities."""

from .cache import LRUCache
from .http import HttpProvider, accepting, redacted, urllib_transport
from .recorded import CachedProvider, RecordingProvider, ReplayProvider
from .standard import (
    ANNOSYS,
    CATALOGUE_OF_LIFE,
    GBIF_OCCURRENCES,
    GBIF_RANK_VOCABULARY,
    GBIF_SPECIES,
    GBIF_VOCABULARIES,
    GETTY_TGN,
    GLOBAL_NAMES_PARSER,
    IPNI,
    IRMNG,
    WEB_ANNOTATION,
    WORMS,
    default_provider,
    default_providers_override,
    register_standard_provider,
    replay_context,
    standard_context,
    standard_provider_names,
)

__all__ = [
    "ANNOSYS",
    "CATALOGUE_OF_LIFE",
    "GBIF_OCCURRENCES",
    "GBIF_RANK_VOCABULARY",
    "GBIF_SPECIES",
    "GBIF_VOCABULARIES",
    "GETTY_TGN",
    "GLOBAL_NAMES_PARSER",
    "IPNI",
    "IRMNG",
    "WEB_ANNOTATION",
    "WORMS",
    "CachedProvider",
    "HttpProvider",
    "LRUCache",
    "RecordingProvider",
    "ReplayProvider",
    "accepting",
    "default_provider",
    "default_providers_override",
    "redacted",
    "register_standard_provider",
    "replay_context",
    "standard_context",
    "standard_provider_names",
    "urllib_transport",
]
