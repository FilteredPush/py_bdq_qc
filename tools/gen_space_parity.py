"""Generate tests/data/space_java_parity.jsonl (Step 13a) with the Java oracle.

Usage: python tools/gen_space_parity.py JAR ORACLE_CLASSES_DIR

``tools/java_oracle/SpaceOracle.java`` must be compiled into ORACLE_CLASSES_DIR (see
``tools/java_oracle/README.md``). Discrepancies from Java are not recorded here: see
``tests/test_georef_space.py``.
"""

import itertools
import json
import subprocess
import sys
from pathlib import Path

OUT = Path(__file__).parent.parent / "tests" / "data" / "space_java_parity.jsonl"

NUMBERS = [
    None,
    "",
    " ",
    "\t",
    "0",
    "-0",
    "0.0",
    "-0.0",
    "00",
    "1",
    "-1",
    "0.5",
    "-0.5",
    "5.",
    ".5",
    "-.5",
    "90",
    "-90",
    "90.0",
    "90.0000001",
    "-90.0000001",
    "-90.1",
    "91",
    "180",
    "-180",
    "180.0000001",
    "-180.1",
    "181.0554",
    "121.0534",
    "12.5",
    "12,5",
    "1,5",
    "1e2",
    "1E2",
    "1.0E2",
    "1e-2",
    "+5",
    "+0",
    "5d",
    "5f",
    "NaN",
    "Infinity",
    "-Infinity",
    "0x1p3",
    "1_0",
    ".",
    "-",
    "--5",
    "1-2",
    "1.2.3",
    "5-",
    "abc",
    "12abc",
    "null",
    "N/A",
    "1 2",
    " 12 ",
    "\t12\t",
    "12\n",
    "\n12",
    "12\u0085",
    "\u00a012",
    "٣",
    "１２",
    "1" * 310,
    "-" + "1" * 310,
    "0." + "0" * 330 + "1",
    "20037509",
    "20037509.1",
    "20037510",
    "301",
    "0.99",
    "1.0",
    "430",
    "-430",
    "-430.1",
    "8850",
    "8850.1",
    "8851",
    "11000",
    "11000.1",
    "12000",
    "99999",
    "-500",
    "10994",
]
PAIRS = [
    None,
    "",
    " ",
    "0",
    "-0",
    "1",
    "-1",
    "0.0",
    "5",
    "10",
    "-5",
    "1e2",
    "+5",
    "abc",
    "1,5",
    "1.5",
    "1.2.3",
    "100",
    "NaN",
    "Infinity",
]
PARAMS = [(None, None), ("0", "100"), ("-10", "10"), (None, "5"), ("5", None), ("10", "0")]
FIELDS = ["" for _ in range(20)]


def cases():
    for label in (
        "VALIDATION_DECIMALLATITUDE_NOTEMPTY",
        "VALIDATION_DECIMALLONGITUDE_NOTEMPTY",
        "VALIDATION_COUNTRYCODE_NOTEMPTY",
        "VALIDATION_GEODETICDATUM_NOTEMPTY",
    ):
        for value in [None, "", " ", "\t\n", "\u0000", "a", "0", "null", "\u00a0", "\u2003", "XZ"]:
            yield label, [value]
    for country, code in itertools.product(
        [None, "", " ", "High seas", "Eswatini", "XZ"], [None, "", " ", "XZ", "xz", " XZ", "AU"]
    ):
        yield "VALIDATION_COUNTRY_NOTEMPTY", [country, code]
    yield "VALIDATION_LOCATION_NOTEMPTY", [""] * 20
    yield "VALIDATION_LOCATION_NOTEMPTY", [None] * 20
    yield "VALIDATION_LOCATION_NOTEMPTY", [" \t"] * 20
    for index in range(20):
        for value in ["x", "0", " x ", "\u00a0"]:
            fields = ["" if i != index else value for i in range(20)]
            yield "VALIDATION_LOCATION_NOTEMPTY", fields
    for label in (
        "VALIDATION_DECIMALLATITUDE_INRANGE",
        "VALIDATION_DECIMALLONGITUDE_INRANGE",
        "VALIDATION_COORDINATEUNCERTAINTY_INRANGE",
    ):
        for value in NUMBERS:
            yield label, [value]
    for lat, lon in itertools.product(PAIRS, PAIRS):
        yield "VALIDATION_COORDINATES_NOTZERO", [lat, lon]
    for value in ["0", "-0", "0.0", "-0.0", "1", "1e2", "12,5"]:
        for other in NUMBERS[:30]:
            yield "VALIDATION_COORDINATES_NOTZERO", [value, other]
            yield "VALIDATION_COORDINATES_NOTZERO", [other, value]
    for label in (
        "VALIDATION_MINDEPTH_INRANGE",
        "VALIDATION_MAXDEPTH_INRANGE",
        "VALIDATION_MINELEVATION_INRANGE",
        "VALIDATION_MAXELEVATION_INRANGE",
    ):
        for value in NUMBERS:
            yield label, [value, None, None]
        for value in ["0", "5", "-5", "10", "-10", "11", "100", "101", "abc", "", "5.5"]:
            for low, high in PARAMS:
                yield label, [value, low, high]
    for label in (
        "VALIDATION_MINDEPTH_LESSTHAN_MAXDEPTH",
        "VALIDATION_MINELEVATION_LESSTHAN_MAXELEVATION",
    ):
        for low, high in itertools.product(PAIRS, PAIRS):
            yield label, [low, high]
        for low, high in itertools.product(NUMBERS[::3], NUMBERS[1::4]):
            yield label, [low, high]


def main() -> None:
    jar, classes = sys.argv[1:3]
    rows = [{"op": op, "args": args} for op, args in cases()]
    lines = "".join(json.dumps(row) + "\n" for row in rows)
    done = subprocess.run(
        ["java", "-cp", f"{jar}:{classes}", "SpaceOracle"],
        input=lines,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
    )
    results = [json.loads(line) for line in done.stdout.split("\n") if line]
    assert len(results) == len(rows)
    with OUT.open("w", encoding="utf-8") as handle:
        for result in results:
            row = {"op": result["op"], "args": result["args"], "java": result["java"]}
            handle.write(json.dumps(row) + "\n")
    print(f"{len(results)} rows")


if __name__ == "__main__":
    main()
