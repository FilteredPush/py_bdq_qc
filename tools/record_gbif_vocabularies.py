"""Record GBIF vocabulary answers as a replay fixture for the offline tests.

Run with network access whenever the vocabularies should be refreshed; the
diff of the fixture shows what changed at GBIF. Example::

    python tools/record_gbif_vocabularies.py tests/fixtures/gbif_vocabularies.json \\
        EstablishmentMeans DegreeOfEstablishment OccurrenceStatus
"""

import argparse
import datetime
import sys

from bdq_qc.metadata.vocabulary import GBIF_VOCABULARIES, load_gbif_vocabulary
from bdq_qc.providers import HttpProvider, RecordingProvider


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("fixture")
    parser.add_argument("vocabulary", nargs="+")
    args = parser.parse_args(argv)
    recorder = RecordingProvider(
        HttpProvider(GBIF_VOCABULARIES, "gbif-vocabularies-api"),
        recorded_on=datetime.date.today().isoformat(),
    )
    for name in args.vocabulary:
        vocabulary = load_gbif_vocabulary(recorder, name)
        print(f"{name}: {len(vocabulary.terms)} terms", file=sys.stderr)
    recorder.save(args.fixture)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
