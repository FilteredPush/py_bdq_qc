"""Record the AnnoSys, GBIF and Web Annotation answers that the TG2 rows of Step 17 need.

Development use only: run it with network access to refresh ``tests/fixtures/annosys.json``,
``gbif_occurrences.json`` and ``web_annotation.json``; the diff shows what changed at the
services. It runs the ``ISSUE_ANNOTATION_NOTEMPTY`` rows through recording wrappers of the live
providers, which keep only the requests those rows cause. The product has no recording mode.
Example::

    python tools/record_annotation_systems.py tests/fixtures \\
        TG2_test_validation_data.csv TG2_test_validation_data_nonprintingchars.csv

The Test asks AnnoSys whether it is available before it reads ``oa:hasTarget``, and gives up if
it is not, so nothing is recorded from GBIF while AnnoSys is down. A recording that holds an
outage (status 0) is never written. ``--annosys-fixture FILE`` answers AnnoSys from an existing
fixture while GBIF is recorded live and refreshes only the GBIF fixture; use it only to
refresh GBIF when AnnoSys is down.
"""

import argparse
import csv
import datetime
import sys
from pathlib import Path

from bdq_qc.ffdq import Context
from bdq_qc.metadata import registry
from bdq_qc.providers import (
    ANNOSYS,
    GBIF_OCCURRENCES,
    WEB_ANNOTATION,
    HttpProvider,
    RecordingProvider,
    ReplayProvider,
    accepting,
)
from bdq_qc.runner import run_row

LABEL = "ISSUE_ANNOTATION_NOTEMPTY"
FIXTURES = {
    ANNOSYS: "annosys.json",
    GBIF_OCCURRENCES: "gbif_occurrences.json",
    WEB_ANNOTATION: "web_annotation.json",
}
ACCEPT = "application/json"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory")
    parser.add_argument("csv", nargs="+")
    parser.add_argument("--annosys-fixture", help="answer AnnoSys from this fixture, not live")
    args = parser.parse_args(argv)
    today = datetime.date.today().isoformat()
    recorders = {
        name: RecordingProvider(
            HttpProvider(name, "live", timeout=30.0, transport=accepting(ACCEPT)), today
        )
        for name in FIXTURES
        if not (name == ANNOSYS and args.annosys_fixture)
    }
    providers: dict[str, object] = dict(recorders)
    if args.annosys_fixture:
        providers[ANNOSYS] = ReplayProvider.from_file(args.annosys_fixture)
    bound = registry.bind(Context(providers))  # type: ignore[arg-type]
    count, outcomes = 0, set()
    for path in args.csv:
        with open(path, encoding="utf-8-sig", newline="") as handle:
            for row in csv.DictReader(handle):
                if row["Label"] == LABEL:
                    outcomes.add(run_row(row, bound)["outcome"])
                    count += 1
    print(f"{count} rows run; outcomes {sorted(outcomes)}", file=sys.stderr)
    for name, recorder in recorders.items():
        if any(response.status == 0 for _, response in recorder._pairs.values()):
            print(f"{name}: the service did not answer; nothing written", file=sys.stderr)
            return 1
    for name, recorder in recorders.items():
        recorder.save(Path(args.directory) / FIXTURES[name])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
