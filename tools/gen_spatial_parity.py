"""Generate tests/data/spatial_java_parity.jsonl (Step 16a) with the Java oracle.

Usage: python tools/gen_spatial_parity.py JAR ORACLE_CLASSES_DIR [DATA_DIR]

``tools/java_oracle/SpatialOracle.java`` must be compiled into ORACLE_CLASSES_DIR (see
``tools/java_oracle/README.md``). DATA_DIR (default: the ``bdq-qc-data`` directory) holds the
fetched datasets; the points are drawn from them (boundary vertices moved by small offsets,
the centroids), so the cases straddle each boundary and buffer. The cases cover COUNTRYCODE,
STATE, CENTER and the helpers NEARLAND and KNOWNPRIMARY; the TERRESTRIALMARINE Test needs the
live WoRMS service and is checked through its helpers and recorded fixtures.
"""

import itertools
import json
import random
import subprocess
import sys
from pathlib import Path

from bdq_qc.georef import geodata

OUT = Path(__file__).parent.parent / "tests" / "data" / "spatial_java_parity.jsonl"

BUFFERS = [None, "", "0", "1000", "3000", "30000", "300000", "-5", "abc", "5d", " 3000 ", "NaN"]
OFFSETS = [0.0, 0.004, 0.02, 0.1, 0.5]
ODD_NUMBERS = [
    None,
    "",
    " ",
    "NaN",
    "Infinity",
    "-Infinity",
    "abc",
    "5d",
    "0x10",
    "1e2",
    "91",
    "181",
]
ODD_TEXT = [
    None,
    "",
    " ",
    "'",
    "A'U",
    "''",
    "%",
    "_",
    "A%",
    "\\",
    "\\%",
    "x\\",
    "CÓRDOBA",
    "córdoba",
    "İstanbul",
    "Zürich",
    "zürich",
    " Tasmania",
    "Tasmania ",
    "tasmania",
    "TASMANIA",
    "Tasm%",
    "Tasmani_",
]
COUNTRY_CODES = ["AU", "AUS", "au", "aus", "Australia", "036", "36", "GL", "GRL", "DK", "XK", "ZX"]
COUNTRY_AUTHORITIES = [
    None,
    "10m-admin-1 boundaries UNION with Exclusive Economic Zones",
    "10m-admin-1 boundaries union with exclusive economic zones",
    "ADM1 boundaries UNION EEZ",
    "10m-admin-1 boundaries",
    "https://invalid/invalidservice",
    "invalid",
]
STATE_AUTHORITIES = [None, "10m-admin-1 boundaries", "ADM1 boundaries", "invalid", "Getty TGN"]
CENTER_AUTHORITIES = [
    None,
    "GBIF Catalogue of Country Centroides",
    "catalogue-of-centroids",
    "10m-admin-1 boundaries",
    "invalid",
]


def vertices(geom, rng, count):
    polygons = list(getattr(geom, "geoms", [geom]))
    polygons.sort(key=lambda p: -p.area)
    points = []
    for _ in range(count):
        polygon = polygons[0] if rng.random() < 0.6 else rng.choice(polygons)
        ring = list(polygon.exterior.coords)
        x, y = ring[rng.randrange(len(ring))]
        step = rng.choice(OFFSETS)
        dx, dy = rng.choice([(1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (-1, -1)])
        points.append((x + dx * step, y + dy * step))
    return points


def text(value):
    return f"{value:.10g}"


def cases():
    rng = random.Random(16)
    centroids = geodata.layer(geodata.CENTROIDS)
    merged = geodata.layer(geodata.COUNTRIES_AND_EEZ)
    states = geodata.layer("ne_10m_admin_1_states_provinces")
    land = geodata.layer(geodata.LAND)

    by_iso3 = {}
    for record, geom in zip(merged.records, merged.geometries, strict=True):
        by_iso3.setdefault(record["ISO_SOV1"], []).append(geom)
    codes = {}
    for record in centroids.records:
        if record["iso2"] and record["iso3"]:
            codes.setdefault(record["iso2"], record["iso3"])
    for iso2, iso3 in sorted(codes.items()):
        if iso3 not in by_iso3:
            continue
        import shapely

        union = shapely.union_all(by_iso3[iso3])
        for lon, lat in vertices(union, rng, 6):
            for code in (iso2, iso3):
                yield "COUNTRYCODE", [text(lat), text(lon), code, rng.choice(BUFFERS), None]
            other = rng.choice(sorted(codes))
            yield "COUNTRYCODE", [text(lat), text(lon), other, "3000", None]
    for lat, lon in itertools.product(["-41.0525925872862", "0", "89.9", "-90", "NaN"], repeat=2):
        for code, auth in itertools.product(COUNTRY_CODES, COUNTRY_AUTHORITIES):
            yield "COUNTRYCODE", [lat, lon, code, None, auth]
    for lat, lon, code in itertools.product(ODD_NUMBERS, ODD_NUMBERS, ["AUS", None, ""]):
        yield "COUNTRYCODE", [lat, lon, code, None, None]
    for code in ODD_TEXT:
        yield "COUNTRYCODE", ["-25", "134", code, None, None]

    named = [
        (r, g)
        for r, g in zip(states.records, states.geometries, strict=True)
        if r.get("name") and g is not None
    ]
    for record, geom in rng.sample(named, 250):
        points = vertices(geom, rng, 3)
        for lon, lat in points:
            field = rng.choice(["name", "name_alt", "name_local", "gn_name", "woe_label"])
            value = record.get(field) or record["name"]
            if field == "woe_label":
                value = value.split(",")[0]
            if field == "name_alt":
                value = rng.choice(value.split("|"))
            yield "STATE", [text(lat), text(lon), value, None, rng.choice(BUFFERS)]
        lon, lat = points[0]
        yield "STATE", [text(lat), text(lon), rng.choice(named)[0]["name"], None, "3000"]
    for lat, lon in itertools.product(["-42", "0", "NaN", "Infinity"], ["147", "0", "NaN"]):
        for name, auth in itertools.product(
            ["Tasmania", "tasmania", "Tasm%", "Victoria"], STATE_AUTHORITIES
        ):
            yield "STATE", [lat, lon, name, auth, None]
    for lat, lon, name in itertools.product(ODD_NUMBERS, ODD_NUMBERS, ["Tasmania", None]):
        yield "STATE", [lat, lon, name, None, None]
    for name in ODD_TEXT:
        yield "STATE", ["-42", "147", name, None, None]
    for name, lat, lon in itertools.product(
        ["İstanbul", "İSTANBUL", "Constantinople", "Stamboul", " Istanbul ", "stanbul", "Calif"],
        ["41.01", "38.42"],
        ["28.97", "27.14"],
    ):
        yield "STATE", [lat, lon, name, None, None]
    for name in ["İstanbul|Constantinople", "İstanbul|", "|Constantinople", "Ist%", "İstanb_l"]:
        yield "STATE", ["41.01", "28.97", name, None, None]
    for lat, lon in [("95", "28.97"), ("41.01", "200"), ("-91", "0"), ("0", "-181")]:
        yield "STATE", [lat, lon, "Istanbul", None, None]

    for record, geom in zip(centroids.records, centroids.geometries, strict=True):
        if geom is None or not record["iso2"]:
            continue
        for step in (0.0, 0.01, 0.04, 0.2):
            lon, lat = geom.x + step, geom.y
            yield (
                "CENTER",
                [
                    text(lat),
                    text(lon),
                    record["iso2"],
                    rng.choice([None, "", "100", "5000", "50000", "1000000", "abc", "NaN"]),
                    rng.choice(BUFFERS),
                    None,
                ],
            )
    for lat, lon, code in itertools.product(
        ["-25", "NaN", "Infinity", "abc", "", None],
        ["134", "NaN", None],
        ["AU", "A'U", "A%", "", None, "au", "Australia"],
    ):
        yield "CENTER", [lat, lon, code, None, None, None]
    for auth in CENTER_AUTHORITIES:
        yield "CENTER", ["-25", "134", "AU", None, None, auth]
    for unc in ODD_NUMBERS + ["1000", "2500000", "2000000"]:
        yield "CENTER", ["-25", "134", "AU", unc, None, None]

    for x, y in vertices(land.geometries[0], rng, 120):
        for buffer in ("0", "1000", "3000", "50000", "-1"):
            for invert in ("false", "true"):
                yield "NEARLAND", [text(x), text(y), invert, buffer]
    for x, y in itertools.product(["NaN", "0", "10"], repeat=2):
        yield "NEARLAND", [x, y, "false", "3000"]
    for name in ODD_TEXT + ["Tasmania", "Victoria", "New South Wales", "Île-de-France", "Zürich"]:
        yield "KNOWNPRIMARY", [name]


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
