"""The Tests of the BDQ standard, from a packaged list (no rdflib needed)."""

import csv
import io
from dataclasses import dataclass
from functools import lru_cache
from importlib import resources


@dataclass(frozen=True)
class StandardTest:
    """Identity of one Test of the standard, as generated from the RDF baseline."""

    label: str
    guid: str
    version: str
    kind: str
    resource_type: str
    domain: str


@lru_cache(maxsize=1)
def standard_tests() -> tuple[StandardTest, ...]:
    """All 254 Tests of the pinned standard (110 SingleRecord, 144 MultiRecord)."""
    text = resources.files("bdq_qc").joinpath("data/standard_tests.csv").read_text("utf-8")
    return tuple(
        StandardTest(
            row["label"],
            row["guid"],
            row["version_iri"],
            row["type"],
            row["resource_type"],
            row["domain"],
        )
        for row in csv.DictReader(io.StringIO(text, newline=""))
    )
