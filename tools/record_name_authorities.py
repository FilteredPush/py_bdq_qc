"""Record the name-authority answers that the TG2 validation rows of Steps 11 and 12 need.

Development use only: run it with network access to refresh the fixtures in
``tests/fixtures``; the diff shows what changed at the authorities. It runs
the rows of the Step 11 Tests (the taxon rank vocabulary and the
``*_FOUND`` Tests) and the five Step 12 name-resolution Tests through recording
wrappers of live providers and saves one replay fixture per provider. The product
has no recording mode. Example::

    python tools/record_name_authorities.py tests/fixtures \\
        TG2_test_validation_data.csv TG2_test_validation_data_nonprintingchars.csv
"""

import argparse
import csv
import datetime
import sys
from pathlib import Path

from bdq_qc.ffdq import Context
from bdq_qc.providers import (
    CATALOGUE_OF_LIFE,
    GBIF_RANK_VOCABULARY,
    IRMNG,
    WORMS,
    HttpProvider,
    RecordingProvider,
)
from bdq_qc.runner import run_row
from bdq_qc.sciname import registry

LABELS = frozenset(
    {
        "VALIDATION_KINGDOM_FOUND",
        "VALIDATION_PHYLUM_FOUND",
        "VALIDATION_CLASS_FOUND",
        "VALIDATION_ORDER_FOUND",
        "VALIDATION_FAMILY_FOUND",
        "VALIDATION_GENUS_FOUND",
        "VALIDATION_TAXONRANK_STANDARD",
        "AMENDMENT_TAXONRANK_STANDARDIZED",
        "VALIDATION_SCIENTIFICNAME_FOUND",
        "VALIDATION_TAXON_UNAMBIGUOUS",
        "VALIDATION_CLASSIFICATION_CONSISTENT",
        "AMENDMENT_SCIENTIFICNAMEID_FROM_TAXON",
        "AMENDMENT_SCIENTIFICNAME_FROM_SCIENTIFICNAMEID",
    }
)
FIXTURES = {
    GBIF_RANK_VOCABULARY: ("gbif_rank_vocabulary.json", "rs.gbif.org"),
    CATALOGUE_OF_LIFE: ("name_catalogue_of_life.json", "checklistbank-3LR"),
    WORMS: ("name_worms.json", "worms"),
    IRMNG: ("name_irmng.json", "irmng"),
}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory")
    parser.add_argument("csv", nargs="+")
    args = parser.parse_args(argv)
    today = datetime.date.today().isoformat()
    recorders = {
        GBIF_RANK_VOCABULARY: RecordingProvider(
            HttpProvider(GBIF_RANK_VOCABULARY, FIXTURES[GBIF_RANK_VOCABULARY][1]), today
        ),
        CATALOGUE_OF_LIFE: RecordingProvider(
            HttpProvider(CATALOGUE_OF_LIFE, FIXTURES[CATALOGUE_OF_LIFE][1], min_interval=1.0),
            today,
        ),
        WORMS: RecordingProvider(HttpProvider(WORMS, FIXTURES[WORMS][1]), today),
        IRMNG: RecordingProvider(HttpProvider(IRMNG, FIXTURES[IRMNG][1]), today),
    }
    bound = registry.bind(Context(recorders))
    count = 0
    for path in args.csv:
        with open(path, encoding="utf-8-sig", newline="") as handle:
            for row in csv.DictReader(handle):
                if row["Label"] not in LABELS:
                    continue
                run_row(row, bound)
                count += 1
    for name, recorder in recorders.items():
        recorder.save(Path(args.directory) / FIXTURES[name][0])
    print(f"{count} rows run", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
