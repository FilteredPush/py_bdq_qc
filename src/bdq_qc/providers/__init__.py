"""Providers: HTTP, recorded/replayed, and cached access to authorities."""

from .cache import LRUCache
from .http import HttpProvider, redacted, urllib_transport
from .recorded import CachedProvider, RecordingProvider, ReplayProvider
from .standard import (
    CATALOGUE_OF_LIFE,
    GBIF_RANK_VOCABULARY,
    GBIF_SPECIES,
    GBIF_VOCABULARIES,
    GETTY_TGN,
    IRMNG,
    WORMS,
    register_standard_provider,
    replay_context,
    standard_context,
    standard_provider_names,
)

__all__ = [
    "CATALOGUE_OF_LIFE",
    "GBIF_RANK_VOCABULARY",
    "GBIF_SPECIES",
    "GBIF_VOCABULARIES",
    "GETTY_TGN",
    "IRMNG",
    "WORMS",
    "CachedProvider",
    "HttpProvider",
    "LRUCache",
    "RecordingProvider",
    "ReplayProvider",
    "redacted",
    "register_standard_provider",
    "replay_context",
    "standard_context",
    "standard_provider_names",
    "urllib_transport",
]
