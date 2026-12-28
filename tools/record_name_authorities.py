"""Record the name-authority answers that the TG2 validation rows of Step 11 need.

Development use only: run it with network access to refresh the fixtures in
``tests/fixtures``; the diff shows what changed at the authorities. It runs
the rows of the eight Step 11 Tests (the taxon rank vocabulary and the
``*_FOUND`` Tests) through recording wrappers of live providers and saves one
replay fixture per provider. The product has no recording mode. Example::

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
    HttpProvider,
    RecordingProvider,
)
from bdq_qc.sciname import registry

FOUND_TERMS = {
    "VALIDATION_KINGDOM_FOUND": "dwc:kingdom",
    "VALIDATION_PHYLUM_FOUND": "dwc:phylum",
    "VALIDATION_CLASS_FOUND": "dwc:class",
    "VALIDATION_ORDER_FOUND": "dwc:order",
    "VALIDATION_FAMILY_FOUND": "dwc:family",
    "VALIDATION_GENUS_FOUND": "dwc:genus",
}
RANK_TESTS = ("VALIDATION_TAXONRANK_STANDARD", "AMENDMENT_TAXONRANK_STANDARDIZED")
FIXTURES = {
    GBIF_RANK_VOCABULARY: ("gbif_rank_vocabulary.json", "rs.gbif.org"),
    CATALOGUE_OF_LIFE: ("name_catalogue_of_life.json", "checklistbank-3LR"),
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
    }
    bound = registry.bind(Context(recorders))
    count = 0
    for path in args.csv:
        with open(path, encoding="utf-8-sig", newline="") as handle:
            for row in csv.DictReader(handle):
                label = row["Label"]
                authority = row.get("bdqval:sourceAuthority", "") or None
                if label in FOUND_TERMS:
                    bound.lookup(label)(row[FOUND_TERMS[label]], authority)
                elif label in RANK_TESTS:
                    bound.lookup(label)(row["dwc:taxonRank"], authority)
                else:
                    continue
                count += 1
    for name, recorder in recorders.items():
        recorder.save(Path(args.directory) / FIXTURES[name][0])
    print(f"{count} rows run", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
