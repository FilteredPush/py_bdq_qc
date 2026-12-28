"""Generate tests/data/datum_java_parity.jsonl (Step 13b) with the Java oracle.

Usage: python tools/gen_datum_parity.py JAR ORACLE_CLASSES_DIR

``tools/java_oracle/DatumOracle.java`` must be compiled into ORACLE_CLASSES_DIR (see
``tools/java_oracle/README.md``). Discrepancies from Java are not recorded here: see
``tests/test_georef_datum.py``.
"""

import itertools
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
OUT = ROOT / "tests" / "data" / "datum_java_parity.jsonl"
EPSG = json.loads((ROOT / "src" / "bdq_qc" / "data" / "epsg_geographic.json").read_text("utf-8"))

COUNTRY_CODES = [
    None,
    "",
    " ",
    "\t",
    "\x00",
    "\x0e\x0f",
    "US",
    "us",
    "Us",
    "ZZ",
    "XZ",
    "xz",
    "XK",
    "UK",
    "GB",
    "TL",
    "TLa",
    "GRL",
    "Austria",
    "A",
    " US",
    "US ",
    "U S",
    "U\u00a0",
    "\u00dfS",
    "\U0001f600",
    "0",
    "00",
    "AN",
    "SU",
    "EU",
]
DATUMS = [
    None,
    "",
    " ",
    "\x00",
    "\x0e\x0f",
    "not recorded",
    "Not recorded",
    "NOT RECORDED",
    "notrecorded",
    " not recorded ",
    "not  recorded",
    "unknown",
    "Unknown",
    "EPSG:4326",
    "epsg:4326",
    "Epsg:4326",
    " epsg:4326 ",
    "EPSG4326",
    "epsg4326",
    " epsg4326",
    "epsg: 4326",
    "epsg:",
    "epsg:43x",
    "EPSG:4326 ",
    "4326",
    "^4326$",
    "WGS84",
    "wgs84",
    "WGS 84",
    "wgs 84",
    " WGS84 ",
    "WGS  84",
    "W G S 8 4",
    "WGS8",
    "WGS 84 (DMS)",
    "EPSG:WGS 84",
    "NAD83",
    "nad83",
    "NAD 83",
    "NAD27",
    "NAD83(CSRS)",
    "NAD83 (CSRS)",
    "NAD83.CSRS.",
    "GDA",
    "GDA94",
    "GDA2020",
    "x",
    "UTM",
    "null",
    "EPSG:6326",
    "EPSG:7030",
    "EPSG:1730",
    "EPSG:23032",
    "EPSG:1168",
    "6326",
    "7030",
    "ED50",
    "International 1924",
    "World Geodetic System 1984",
    "World Geodetic System 1984 ensemble",
    "Clarke 1866",
    "GRS 1980",
    ".*",
    "(",
    "[",
    "WGS 84\n",
    "\u00e9",
    "\u0130",
]


def datum_cases():
    seen = set(DATUMS)
    extra = []
    for table in EPSG.values():
        for index, (name, code) in enumerate(table.items()):
            bare = name[len("EPSG:") :]
            values = [name, bare, code]
            if index % 5 == 0:
                values += [bare.lower(), bare.replace(" ", ""), code.lower().replace(":", "")]
            for value in values:
                if value not in seen:
                    seen.add(value)
                    extra.append(value)
    return DATUMS + extra


def cases():
    for value in COUNTRY_CODES:
        yield "VALIDATION_COUNTRYCODE_STANDARD", [value]
    for value in datum_cases():
        yield "VALIDATION_GEODETICDATUM_STANDARD", [value]
        yield "AMENDMENT_GEODETICDATUM_STANDARDIZED", [value]
    uncertainties = [None, "", " ", "0", "50", "50.5", "-5", "-5.5", "abc", "1e2", " 7 ", "1,5"]
    uncertainties += ["99999999999", "2147483647", "2147483646", "Infinity", "NaN", "0.0001"]
    coordinates = [
        (None, None),
        ("", ""),
        ("-30.00", "130.00"),
        ("-30.123", "130.321"),
        ("90", "180"),
        ("-90", "-180"),
        ("90", "-180"),
        ("-90", "180"),
        ("91", "0"),
        ("-90.0000001", "0"),
        ("0", "181"),
        ("0", "-180.1"),
        ("abc", "1"),
        ("1", "abc"),
        ("1e1", "2"),
        ("NaN", "0"),
        ("0", "NaN"),
        ("Infinity", "0"),
        ("-89.99", "-179.99"),
        ("89.99", "179.99"),
        ("0", "0"),
        ("-0", "-0"),
        ("12,5", "4"),
        (" 5 ", " 6 "),
    ]
    datums = [None, "", " ", "\x00", "WGS84", "EPSG:4326", "not recorded", "x"]
    parameters = [None, "", " ", "EPSG:4269", "NAD83", "x"]
    for datum, uncertainty, (lat, lon), parameter in itertools.product(
        datums, uncertainties, coordinates, parameters[:1]
    ):
        yield "AMENDMENT_GEODETICDATUM_ASSUMEDDEFAULT", [uncertainty, datum, lat, lon, parameter]
    for datum, parameter in itertools.product([None, "", "WGS84"], parameters):
        for uncertainty in (None, "10"):
            yield (
                "AMENDMENT_GEODETICDATUM_ASSUMEDDEFAULT",
                [uncertainty, datum, "10", "10", parameter],
            )
    steps = [x / 2 for x in range(-180, 181, 5)]
    for lat in steps:
        if -90 <= lat <= 90:
            for lon in range(-360, 361, 5):
                yield (
                    "AMENDMENT_GEODETICDATUM_ASSUMEDDEFAULT",
                    ["10", None, str(lat), str(lon / 2), None],
                )


def main() -> None:
    jar, classes = sys.argv[1:3]
    rows = [{"op": op, "args": args} for op, args in cases()]
    lines = "".join(json.dumps(row) + "\n" for row in rows)
    done = subprocess.run(
        ["java", "-cp", f"{jar}:{classes}", "DatumOracle"],
        input=lines,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
    )
    results = [json.loads(line) for line in done.stdout.split("\n") if line.startswith("{")]
    assert len(results) == len(rows)
    with OUT.open("w", encoding="utf-8") as handle:
        for result in results:
            row = {"op": result["op"], "args": result["args"], "java": result["java"]}
            handle.write(json.dumps(row) + "\n")
    print(f"{len(results)} rows")


if __name__ == "__main__":
    main()
