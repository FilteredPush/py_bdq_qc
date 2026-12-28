"""Baseline benchmark: synthetic records against a recorded stub provider.

Usage: python tools/benchmark.py [--records 1000000] [--distinct-names 20000]
       [--workers 4] [--json OUT]

Names repeat with a skewed (Zipf-like) frequency, as real occurrence data do.
Modes: sequential, threads, processes (fork and spawn), each with and without
distinct-tuple aggregation. Throughput is records per second; memory is the
peak resident set of this process (children excluded). It measures library and
framework overhead, not any real authority.
"""

import argparse
import json
import random
import resource
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "examples"), str(ROOT / "src")]

import mini_runner  # noqa: E402
import stub_provider_tests as stub  # noqa: E402
from bdq_qc.ffdq import Request, Response  # noqa: E402
from bdq_qc.providers import RecordingProvider  # noqa: E402


class _Authority:
    authority = "stub"
    dataset = "benchmark"

    def fetch(self, request: Request) -> Response:
        name = dict(request.params)["name"]
        return Response(200, json.dumps({"found": hash_free(name) % 3 != 0}))


def hash_free(name: str) -> int:
    return sum(ord(c) for c in name)


def make_fixture(path: str, names: list[str]) -> None:
    recorder = RecordingProvider(_Authority(), recorded_on="benchmark")
    for name in names:
        recorder.fetch(Request.of(stub.LOOKUP_URL, {"name": name}))
    recorder.save(path)


def make_records(count: int, names: list[str], seed: int = 1) -> list[dict[str, str | None]]:
    rng = random.Random(seed)
    weights = [1 / (rank + 1) for rank in range(len(names))]
    chosen = rng.choices(names, weights=weights, k=count)
    return [{"dwc:scientificName": name} for name in chosen]


def peak_mb() -> float:
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--records", type=int, default=1_000_000)
    parser.add_argument("--distinct-names", type=int, default=20_000)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--json")
    args = parser.parse_args()

    names = [f"Genus{i // 50} species{i}" for i in range(args.distinct_names)]
    records = make_records(args.records, names)
    with tempfile.TemporaryDirectory() as tmp:
        fixture = str(Path(tmp) / "fixture.json")
        make_fixture(fixture, names)
        spec = "stub_provider_tests:bound_registry"
        cases = [
            ("sequential", "", False),
            ("sequential", "", True),
            ("threads", "", False),
            ("threads", "", True),
            ("processes", "fork", False),
            ("processes", "fork", True),
            ("processes", "spawn", True),
        ]
        results = []
        for mode, method, distinct in cases:
            start = time.perf_counter()
            answers = mini_runner.run(
                stub.LABEL,
                records,
                spec,
                fixture,
                mode=mode,
                start_method=method or "spawn",
                distinct=distinct,
                workers=args.workers,
            )
            seconds = time.perf_counter() - start
            assert len(answers) == len(records)
            row = {
                "mode": mode,
                "start_method": method,
                "distinct": distinct,
                "seconds": round(seconds, 2),
                "records_per_second": round(len(records) / seconds),
                "peak_rss_mb": round(peak_mb()),
            }
            results.append(row)
            print(row, flush=True)
    if args.json:
        Path(args.json).write_text(
            json.dumps(
                {
                    "records": args.records,
                    "distinct_names": args.distinct_names,
                    "workers": args.workers,
                    "python": sys.version.split()[0],
                    "results": results,
                },
                indent=2,
            )
            + "\n"
        )


if __name__ == "__main__":
    main()
