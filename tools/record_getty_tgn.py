"""Record the Getty TGN answers that the TG2 validation rows of Step 15 need.

Development use only: run it with network access to refresh ``tests/fixtures/getty_tgn.json``;
the diff shows what changed at the Getty vocabulary service. It runs the rows of the four
Getty-dependent Step 15 Tests through a recording wrapper of the live provider, which keeps
only the requests those rows cause. The product has no recording mode. Example::

    python tools/record_getty_tgn.py tests/fixtures \\
        TG2_test_validation_data.csv TG2_test_validation_data_nonprintingchars.csv
"""

import argparse
import csv
import datetime
import sys
from pathlib import Path

from bdq_qc.ffdq import Context
from bdq_qc.georef import registry
from bdq_qc.providers import GETTY_TGN, HttpProvider, RecordingProvider
from bdq_qc.runner import run_row

LABELS = frozenset(
    {
        "VALIDATION_COUNTRY_FOUND",
        "VALIDATION_STATEPROVINCE_FOUND",
        "VALIDATION_COUNTRYCOUNTRYCODE_CONSISTENT",
        "VALIDATION_COUNTRYSTATEPROVINCE_UNAMBIGUOUS",
    }
)
FIXTURE = "getty_tgn.json"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory")
    parser.add_argument("csv", nargs="+")
    args = parser.parse_args(argv)
    recorder = RecordingProvider(
        HttpProvider(GETTY_TGN, "getty-tgn", min_interval=0.1), datetime.date.today().isoformat()
    )
    bound = registry.bind(Context({GETTY_TGN: recorder}))
    count = 0
    for path in args.csv:
        with open(path, encoding="utf-8-sig", newline="") as handle:
            for row in csv.DictReader(handle):
                if row["Label"] in LABELS:
                    run_row(row, bound)
                    count += 1
    recorder.save(Path(args.directory) / FIXTURE)
    print(f"{count} rows run", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
