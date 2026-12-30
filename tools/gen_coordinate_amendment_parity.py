"""Generate tests/data/coordinate_amendment_java_parity.jsonl (Step 16b) with the Java oracle.

Usage: python tools/gen_coordinate_amendment_parity.py JAR ORACLE_CLASSES_DIR [DATA_DIR]

``tools/java_oracle/SpatialOracle.java`` must be compiled into ORACLE_CLASSES_DIR (see
``tools/java_oracle/README.md``). DATA_DIR (default: the ``bdq-qc-data`` directory) holds the
fetched datasets; the points are drawn from them (vertices of each country's geometry moved by
small offsets, interior points, a world grid) and every branch of the two Amendments is reached:
the transpositions and sign reversals are made from points inside the country. The helpers
``COUNTRYFORPOINT`` and ``NEARCOUNTRY`` record the two ``GEOUtil`` queries the
Amendments are built from.
"""

import itertools
import json
import random
import subprocess
import sys
from pathlib import Path

import shapely

from bdq_qc.georef import geodata

sys.path.insert(0, str(Path(__file__).parent))
from gen_spatial_parity import vertices  # noqa: E402

OUT = Path(__file__).parent.parent / "tests" / "data" / "coordinate_amendment_java_parity.jsonl"

AUTHORITIES = [
    None,
    "",
    "10m-admin-1 boundaries UNION with Exclusive Economic Zones",
    "ADM1 boundaries UNION EEZ",
    "10m-admin-1 boundaries",
    "GBIF Catalogue of Country Centroides",
    "https://invalid/invalidservice",
    "invalid",
]
# Forms of the same number: ECQL reads some of them and not others, Double.parseDouble most
FORMS = [
    "{}",
    " {} ",
    "\t{}\n",
    "{}.0",
    "{}d",
    "{}F",
    "+{}",
    "- {}",
    "{}e0",
    "{}.",
    "0{}",
    "{}\u00a0",
    "0x{}",
]
ODD_NUMBERS = [
    None,
    "",
    " ",
    "NaN",
    "Infinity",
    "-Infinity",
    "abc",
    "1e999",
    "-1e999",
    "1e-999",
    "91",
    "181",
    "-181",
    "0",
    "-0",
    "0.0",
    "90",
    "-90",
    "180",
    "-180",
    "1,5",
    "1 5",
    "'",
    "\\",
]
CODES = ["AU", "AUS", "au", "Australia", "036", "36", "A", "Z", "ZZ", "XX", "XZ", "GL", "AW", "-99"]


def text(value):
    return f"{value:.10g}"


def points(rng):
    """Points of each country: boundary vertices, interior points and their EEZ side."""
    merged = geodata.layer(geodata.COUNTRIES_AND_EEZ)
    by_iso3 = {}
    for record, geom in zip(merged.records, merged.geometries, strict=True):
        by_iso3.setdefault(record["ISO_SOV1"], []).append(geom)
    centroids = geodata.layer(geodata.CENTROIDS)
    iso2_of = {}
    for record in centroids.records:
        if record["iso2"] and record["iso3"]:
            iso2_of.setdefault(record["iso3"], record["iso2"])
    for iso3, geoms in sorted(by_iso3.items()):
        union = shapely.union_all(geoms)
        coords = vertices(union, rng, 5)
        inside = shapely.point_on_surface(union)
        coords.append((inside.x, inside.y))
        yield iso3, iso2_of.get(iso3), coords


def cases():
    rng = random.Random(16)
    seen = []
    for iso3, iso2, coords in points(rng):
        for lon, lat in coords:
            code = rng.choice([iso2, iso3] if iso2 else [iso3])
            seen.append((lat, lon, code))
            yield "FROMCOORDINATES", [text(lat), text(lon), "", None]
            yield "COUNTRYFORPOINT", [text(lat), text(lon)]
            yield "TRANSPOSED", [text(lat), text(lon), code, None]
            yield "NEARCOUNTRY", [iso3, text(lat), text(lon), "3"]
            # the same point reversed: swapped, and with each sign reversed
            for a, b in ((lon, lat), (-lat, lon), (lat, -lon), (-lat, -lon), (-lon, -lat)):
                yield "TRANSPOSED", [text(a), text(b), code, None]
    # The buffer is geodesic and wraps: points near the antimeridian and the poles
    for iso3 in ("FJI", "RUS", "NZL", "USA", "ATA", "KIR", "NOR"):
        for lat, lon in itertools.product(
            (-80, -60, -17, 0, 17, 52, 65, 70, 85), (-180, -179, 178, 180)
        ):
            for km in ("3", "50", "500", "1500"):
                yield "NEARCOUNTRY", [iso3, text(lat), text(lon), km]
    for lat in range(-90, 91, 10):
        for lon in range(-180, 181, 10):
            yield "FROMCOORDINATES", [str(lat), str(lon), "", None]
    for _ in range(1500):
        lat, lon = rng.uniform(-90, 90), rng.uniform(-180, 180)
        yield "FROMCOORDINATES", [text(lat), text(lon), None, None]
        yield "COUNTRYFORPOINT", [text(lat), text(lon)]
    # Forms of the same coordinate, in land, EEZ and the high seas
    for lat, lon in (("25", "135"), ("-25", "135"), ("45", "10"), ("-38", "72"), ("12", "-70")):
        for form_lat, form_lon in itertools.product(FORMS, repeat=2):
            for op in ("FROMCOORDINATES", "TRANSPOSED"):
                code = "" if op == "FROMCOORDINATES" else "AU"
                yield op, [form_lat.format(lat), form_lon.format(lon), code, None]
    for lat, lon in itertools.product(ODD_NUMBERS, repeat=2):
        yield "FROMCOORDINATES", [lat, lon, "", None]
        yield "TRANSPOSED", [lat, lon, "AU", None]
        yield "COUNTRYFORPOINT", [lat, lon]
    for code, authority in itertools.product(CODES + [None, "", " ", "a'b", "%"], AUTHORITIES):
        yield "FROMCOORDINATES", ["-25", "135", code, authority]
        yield "TRANSPOSED", ["-25", "135", code, authority]
        yield "TRANSPOSED", ["25", "135", code, authority]
        yield "TRANSPOSED", ["135", "25", code, authority]
    for lat, lon, code in rng.sample(seen, 200):
        for other in rng.sample(CODES, 3):
            yield "TRANSPOSED", [text(lat), text(lon), other, None]
        for case in (str.upper, str.lower, lambda value: f" {value} "):
            yield "TRANSPOSED", [text(lat), text(lon), case(code), None]
    for lat, lon in itertools.product(
        ["-12.5", "-0", "0", "+3", "3 ", " -3", "--3", "-3-", "3-"], repeat=2
    ):
        for code in ("AW", "AU", "BR"):
            yield "TRANSPOSED", [lat, lon, code, None]


def main() -> None:
    jar, classes = sys.argv[1:3]
    if len(sys.argv) > 3:
        geodata_dir = Path(sys.argv[3])
        geodata.data_dir = lambda: geodata_dir  # type: ignore[assignment]
    rows = [{"op": op, "args": args} for op, args in cases()]
    lines = "".join(json.dumps(row) + "\n" for row in rows)
    done = subprocess.run(
        ["java", "-Duser.language=en", "-cp", f"{jar}:{classes}", "SpatialOracle"],
        input=lines,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
    )
    results = [json.loads(line) for line in done.stdout.split("\n") if line.startswith("{")]
    assert len(results) == len(rows), (len(results), len(rows))
    with OUT.open("w", encoding="utf-8") as handle:
        for result in results:
            row = {"op": result["op"], "args": result["args"], "java": result["java"]}
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
    print(f"{len(results)} rows")


if __name__ == "__main__":
    main()
