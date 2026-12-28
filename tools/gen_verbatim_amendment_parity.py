"""Generate tests/data/verbatim_amendment_java_parity.jsonl (Step 14) with the Java oracle.

Usage: python tools/gen_verbatim_amendment_parity.py JAR ORACLE_CLASSES_DIR

``tools/java_oracle/VerbatimOracle.java`` must be compiled into ORACLE_CLASSES_DIR (see
``tools/java_oracle/README.md``). The oracle runs with the English locale. The cases are
deterministic: hand-picked values, grids of number and unit forms, and a seeded random fuzz over
the characters the Java patterns use. Discrepancies from Java are not recorded here: see
``tests/test_georef_verbatim.py``.
"""

import itertools
import json
import random
import subprocess
import sys
from pathlib import Path

OUT = Path(__file__).parent.parent / "tests" / "data" / "verbatim_amendment_java_parity.jsonl"
COORDS = "AMENDMENT_COORDINATES_FROM_VERBATIM"
DEPTH = "AMENDMENT_MINDEPTHMAXDEPTH_FROM_VERBATIM"
ELEVATION = "AMENDMENT_MINELEVATIONMAXELEVATION_FROM_VERBATIM"

DMS_VALUES = [
    "0",
    "-0",
    "5",
    "05",
    "90",
    "91",
    "100",
    "180",
    "181",
    "360",
    "361",
    "999",
    "-5",
    "-90",
    "-91",
    "-180",
    "-181",
    "-999",
    "23.712",
    "-23.712",
    "139.92",
    "0.5",
    "12.345678901",
    "5.",
    ".5",
    "1,5",
    "+5",
]
DM_VALUES = [
    "10 20",
    "10 20.5",
    "-10 20",
    "-10 20.5",
    "100 30",
    "180 1",
    "179 59.9999",
    "0 0",
    "5 60",
    "5 99",
    "10 5",
]
DMS_FORMS = [
    "10 20 30",
    "10 20 30.5",
    "10 20' 30\"",
    "10° 20' 30\"",
    "10°20'30\"",
    "10d20'30\"",
    "10 20' 30''",
    '10 20\' 30""',
    "10 20' 30'",
    "10° 20' 30.123456789\"",
    "-10 20 30",
    "-10° 20' 30\"",
    "-10° 20' 30''",
    "-10 20 30 ",
    "179 59 59.99",
    "180 0 1",
    "89 59 60",
    "99 99 99",
    "100 1 1",
    "0 0 0",
    "000 00 00",
    "10 20  30",
    "10  20 30",
    "10 20 3",
    "10 20 300",
    "10 2 30",
    "10 200 30",
    "1000 20 30",
]
SUFFIXES = [
    "",
    "N",
    "n",
    "S",
    "s",
    "E",
    "e",
    "W",
    "w",
    " N",
    " S",
    " E",
    " W",
    "d",
    "°",
    " °",
    "'",
    '"',
    "+",
]
TEXTS = [
    None,
    "",
    " ",
    "\x00",
    "x",
    "NaN",
    "Infinity",
    "1e2",
    "N",
    "S 10",
    "N 10",
    "10 N 20",
    "°",
    "10°",
    "10 °",
    "10 d",
    " 10 ",
    "\t10\t",
    "10\n",
    "\n10",
    "10 20 30 40",
    "1.2.3",
    "10.5.5 N",
    "10 N 20 E",
]

DEPTH_NUMBERS = [
    "0",
    "1",
    "5",
    "10",
    "100",
    "1000",
    "5000",
    "1.5",
    "1.",
    "0.5",
    "1.1",
    "2.25",
    "10.123456789",
    "0.000000001",
    "0.000000005",
    "0.1",
    "33.3",
    "12345678",
    "123456789012",
    "1234567890123456789",
    "0001",
    "007",
]
DEPTH_UNITS = [
    "m",
    "m.",
    " m",
    "M",
    "meters",
    "Meters",
    "meter",
    "metres",
    "cm",
    " cm",
    "CM",
    "ft",
    "Ft",
    "ft.",
    "feet",
    "Feet",
    "foot",
    "Foot",
    " feet",
    "fm",
    "fms",
    "fms.",
    "Fms",
    "ftm",
    "Ftm",
    "fathom",
    "fathoms",
    "Fathom",
    "Fathoms",
    " fathoms",
    "fmsx",
    "fmsd",
    "yd",
    "yd.",
    "yds",
    "yds.",
    "yd}yds",
    "yard",
    "Yard",
    "yards",
    "Yards",
    "mi",
    "mi.",
    "mi}",
    "mile",
    "Mile",
    "miles",
    "Miles",
    "km",
    "in",
    "x",
    "",
]
RANGE_SEPARATORS = [
    "-",
    " - ",
    " to ",
    "to",
    ",",
    ", ",
    " ",
    "--",
    "- ",
    " -",
    "tt",
    "to-",
    "- to",
    ";",
    "/",
    "~",
    "–",
]
PREFIXES = [
    "",
    "Min depth ",
    "Maximum Depth ",
    "mindepth ",
    "Max depth=",
    "Minimum Depth: ",
    "Mindepth 10m, maxdepth=100m ",
    "Min elevation ",
    "Maximum Elevation ",
    "minelevation=",
    "Max elevation ",
    "to ",
    "To ",
    " ",
    "~",
    "approx. ",
]
SUFFIX_TEXT = ["", " ", "  ", "\n", " approx", "."]
HAND_PICKED = [
    "null",
    "x",
    "10 feet",
    "Mindepth 10m, maxdepth=100m",
    "25.8-34.9m",
    "10-15 ftm",
    "10-15",
    "1500 to 1800 ft",
    "100 m",
    "Max depth 100m",
    "Min depth 5 m",
    "Min depth 5 m, Max depth 10 m",
    "Minimum Elevation 100m",
    "100 feet",
    "200 - 300 m",
    "1000",
    "two thousand",
    "1500 - 2000 m",
    "1500 - 2000 Ft",
    "1000 m",
    "to 1 m",
    "to 10 meters",
    "0-1m",
    "1m-2m",
    "1 m to 2 m",
    "2-1 m",
    "2 - 2 m",
    "1.5-1.50 m",
    "12 m",
    "1  2 m",
    "5000-6000 ft",
    "5000 ft",
    "5000 - 6000 feet",
    "3000-1000 yds",
    "1,000 m",
    "10 m 20 m",
    "10-20-30 m",
    "10 to 20 to 30 m",
    "a 10 m",
    "10 m b",
    " 10 m",
    "10 m ",
    "10\u00a0m",
    "10\tm",
    "\u0661\u0660 m",
    "1.1 cm",
    "5 cm",
    "150 cm",
    "0 cm",
    "100 fathoms",
    "6 fathoms",
    "6-10 fathoms",
    "10-6 fathoms",
    "6 to 10 fms.",
    "99999999999999999999 ft",
    "1" * 25 + " ft",
    "1" * 400 + " m",
    "1" * 40 + " cm",
    "1" * 40 + "-" + "2" * 40 + " ft",
    "9" * 30 + " ft",
    "0." + "0" * 400 + "1 m",
    "0." + "0" * 60 + "1 cm",
]
ALPHABET = list("0123456789.,- ;:=")
WORDS = [
    "m",
    "ft",
    "to",
    "cm",
    "fm",
    "yd",
    "mi",
    "feet",
    "meters",
    "fathoms",
    "yards",
    "miles",
    "Min",
    "Max",
    "depth",
    "elevation",
    "imum",
    " ",
    "  ",
    "=",
]


def parse_cases():
    for text in TEXTS:
        yield "PARSE", [text]
    values = DMS_VALUES + DM_VALUES + DMS_FORMS
    for value, suffix in itertools.product(values, SUFFIXES):
        yield "PARSE", [value + suffix]
    for value in ("10", "10.5", "-10", "-10.5", "5", "95", "185", "999", "1000"):
        for separator in ("", " ", "°", "d", "° ", " °"):
            for tail in ("", "'", " N", " S", " E", " W", "'N", "'S"):
                yield "PARSE", [value + separator + tail]
    rng = random.Random(14)
    pieces = list("0123456789") + list(".-+ °d'\"NnSsEeWw") + ["  ", "10", "20", "30"]
    for _ in range(3000):
        yield "PARSE", ["".join(rng.choice(pieces) for _ in range(rng.randint(1, 14)))]


def simplify_cases():
    pairs = [
        "23 degrees 42.72 minutes south 140 degrees 30 minutes east",
        "23 degrees south 185 degrees, x degrees east",
        "10 degrees 20 minutes 30 seconds North 40 degrees 5 minutes West",
        "N 10 E 20",
        "10 N 20 E",
        "10N 20E",
        "10 S 20 W",
        "10 S, 20 W",
        "10 NORTH 20 EAST",
        "10 North 20 West",
        "10 south 20 east",
        "10 Southeast 20",
        "10 N 20 S 30 E 40 W",
        "10 N 20 N 30",
        "N 10",
        "10 N",
        "10 N 2",
        "10 NN 20",
        "10, 20",
        "10;20",
        "10 20",
        "",
        "degrees",
        "\u017fouth 10 20",
        "SOUTH 10 \u0130N 20",
        "10 N\n20 E",
        "10 N 20\nE",
    ]
    for text in pairs:
        yield "SIMPLIFY", [text]


def coordinate_cases():
    parts = [
        ("23 degrees 42.72 minutes south 140 degrees 30 minutes east", None, None, None),
        ("23 degrees south 185 degrees, x degrees east", None, None, None),
        ("139.92, -23.712", None, None, "EPSG:4326"),
        ("-23.712, 139.92", None, None, "EPSG:4326"),
        ("-23.712; 139.92", None, None, None),
        ("23.712 S, 139.92 E", None, None, None),
        ("139.92 E, 23.712 S", None, None, None),
        ("23.712S 139.92E", None, None, "epsg:4326"),
        ("23.712 S 139.92 E", None, None, None),
        ("23 42.72 S 139 55.2 E", None, None, None),
        ("23 42 43.2 S, 139 55 12 E", None, None, None),
        ("23° 42' 43.2\" S, 139° 55' 12\" E", None, None, None),
        ("23° 42' 43.2'' S, 139° 55' 12'' E", None, None, None),
        ("N 23.712, E 139.92", None, None, None),
        ("23.712N, 139.92W", None, None, None),
        ("23.712 North, 139.92 West", None, None, None),
        ("95, 10", None, None, None),
        ("10, 95", None, None, None),
        ("10, 185", None, None, None),
        ("10, 20, 30", None, None, None),
        ("10,", None, None, None),
        (",10", None, None, None),
        (",", None, None, None),
        ("10", None, None, None),
        ("10 20", None, None, None),
        ("x", None, None, None),
        ("54K 0390210 7377243", None, None, "EPSG:32754"),
        ("54K 0390210 7377243 ", None, None, None),
        ("55H EB 12345 12345", None, None, None),
        ("55H EB 123 12345", None, None, None),
        ("55H EB 12345 12345 6", None, None, None),
        ("999N, 20", None, None, None),
        ("20, 999N", None, None, None),
        ("999S, 20", None, None, None),
        ("-999, 20", None, None, None),
        ("5, 999", None, None, None),
        ("0, 0", None, None, None),
        ("-0, -0", None, None, None),
        ("90, 180", None, None, None),
        ("-90, -180", None, None, None),
        ("90.0000001, 0", None, None, None),
        ("0, 180.0000001", None, None, None),
        ("40, 100", None, None, None),
        ("100, 40", None, None, None),
        ("40, 100E", None, None, None),
        ("40E, 100", None, None, None),
        ("40S, 100W", None, None, None),
        ("40 W, 20 S", None, None, None),
        ("40 W, 20 N", None, None, None),
        ("  40.5 N ,  100.5 W  ", None, None, None),
        ("10\n20", None, None, None),
        ("10 N,\n20 E", None, None, None),
    ]
    for coordinates, latitude, longitude, srs in parts:
        yield (
            COORDS,
            [None, None, None, coordinates, latitude, longitude, srs, None],
        )
        yield (
            COORDS,
            [
                None,
                None,
                "WGS84",
                coordinates,
                "-23.712",
                "139.92",
                " EPSG:4326 ",
                "decimal degrees",
            ],
        )
    pairs = [
        ("-23.712", "139.92"),
        ("23.712 S", "139.92 E"),
        ("23 42.72 S", "139 55.2 E"),
        ("23 42 43.2 S", "139 55 12 E"),
        ("23 degrees 42 minutes 43.2 seconds south", "139 degrees 55 minutes 12 seconds east"),
        ("23 degrees south", "139 degrees east"),
        ("-23.712", "x"),
        ("x", "139.92"),
        ("-23.712", None),
        (None, "139.92"),
        ("", "139.92"),
        (" ", " "),
        ("139.92", "-23.712"),
        ("139.92 E", "23.712 S"),
        ("91", "0"),
        ("0", "181"),
        ("-91", "0"),
        ("0", "-181"),
        ("90", "180"),
        ("-90", "-180"),
        ("95N", "10"),
        ("999N", "10"),
        ("10", "999E"),
        ("-999S", "10"),
        ("-10 20", "10 20"),
        ("10 20", "-10 20"),
        ("0", "0"),
        ("-0", "-0"),
        ("10 N", "20 E"),
        ("10 S", "20 W"),
        ("10 E", "20 N"),
        ("10, 20", "30"),
        ("10° 20' 30''", "10° 20' 30\""),
        ("1,5", "2,5"),
        ("10\n", "20"),
    ]
    for latitude, longitude in pairs:
        for srs in (None, "", "EPSG:4326", " NAD27"):
            yield COORDS, [None, None, None, None, latitude, longitude, srs, None]
    for coordinates in ("10, 20", "10 N, 20 E"):
        for decimal in (
            [None, None],
            ["", ""],
            [" ", " "],
            ["1", None],
            [None, "1"],
            ["1", "2"],
            ["x", None],
            ["\x00", "\x0e\x0f"],
        ):
            for verbatim in (
                [coordinates, None, None],
                [None, "10", "20"],
                [None, "10", None],
                [None, None, "20"],
                [None, None, None],
                ["", "", ""],
                [" ", "10", "20"],
                ["\x00", "10", "20"],
                [None, "\x00", "20"],
            ):
                yield COORDS, [*decimal, None, *verbatim, "EPSG:4326", None]


def range_cases(label, nouns):
    def make(text):
        return [text, None, None]

    for text in HAND_PICKED:
        yield label, make(text)
    for noun in nouns:
        for text in (None, "", " ", "\x00", "\x0e\x0f", "\t", "\n"):
            yield label, [text, None, None]
        for text in ("10 m", "x", None, ""):
            for existing in ("", " ", "\x00", "5", "x", "0", "-1"):
                yield label, [text, existing, None]
                yield label, [text, None, existing]
                yield label, [text, existing, existing]
        del noun
    for prefix in PREFIXES:
        for text in (
            "10 m",
            "10m",
            "10-20 m",
            "10 to 20 m",
            "10 ft",
            "10-20 ft",
            "5 fathoms",
            "10 m, 20 m",
            "10",
            "10 20",
            "100m",
        ):
            yield label, make(prefix + text)
    for number in DEPTH_NUMBERS:
        for unit in DEPTH_UNITS:
            yield label, make(number + unit)
    pairs = [
        ("1", "2"),
        ("2", "1"),
        ("1.5", "1.50"),
        ("10", "10"),
        ("0", "0.5"),
        ("1000", "1500"),
        ("5", "10.25"),
    ]
    pairs += [
        ("1.1", "2.2"),
        ("100", "99.9"),
        ("0.1", "0.2"),
        ("33.3", "66.6"),
        ("12345", "23456"),
        ("2", "12"),
    ]
    for (low, high), separator, unit in itertools.product(pairs, RANGE_SEPARATORS, DEPTH_UNITS):
        yield label, make(low + separator + high + unit)
    for (low, high), unit in itertools.product(
        pairs, ("m", "ft", "fathoms", "yd", "yds", "mi", "miles", "cm")
    ):
        yield label, make(f"{low}{unit}-{high}{unit}")
        yield label, make(f"{low}{unit} to {high}{unit}")
        yield label, make(f"{low} {unit}, {high} {unit}")
        yield label, make(f"{low}-{high} {unit}")
        yield label, make(f"{low}  {high} {unit}")
    rng = random.Random(15)
    for _ in range(2500):
        pieces = []
        for _ in range(rng.randint(1, 7)):
            if rng.random() < 0.55:
                pieces.append("".join(rng.choice(ALPHABET) for _ in range(rng.randint(1, 5))))
            else:
                pieces.append(rng.choice(WORDS))
        yield label, make("".join(pieces))


def cases():
    yield from parse_cases()
    yield from simplify_cases()
    yield from coordinate_cases()
    yield from range_cases(DEPTH, "depth")
    yield from range_cases(ELEVATION, "elevation")


def main() -> None:
    jar, classes = sys.argv[1:3]
    seen = set()
    rows = []
    for op, args in cases():
        key = json.dumps([op, args])
        if key not in seen:
            seen.add(key)
            rows.append({"op": op, "args": args})
    lines = "".join(json.dumps(row) + "\n" for row in rows)
    done = subprocess.run(
        [
            "java",
            "-Duser.language=en",
            "-Duser.country=US",
            "-cp",
            f"{jar}:{classes}",
            "VerbatimOracle",
        ],
        input=lines,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
    )
    results = [json.loads(line) for line in done.stdout.split("\n") if line.startswith("{")]
    assert len(results) == len(rows), (len(results), len(rows))
    with OUT.open("w", encoding="utf-8") as handle:
        for row, result in zip(rows, results, strict=True):
            assert result["op"] == row["op"] and result["args"] == row["args"]
            handle.write(json.dumps({**row, "java": result["java"]}) + "\n")
    print(f"{len(results)} rows")


if __name__ == "__main__":
    main()
