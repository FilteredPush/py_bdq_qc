"""Generate the Step 13b datum data files from the Java reference implementation.

Usage: python tools/gen_datum_data.py JAR ORACLE_CLASSES_DIR UNKNOWN_TO_WGS84_ERROR_JAVA

Writes ``src/bdq_qc/data/epsg_geographic.json`` (the geographic CRS, datum and ellipsoid names
and codes that ``GEOUtil`` builds from the GeoTools EPSG database; the case and space
insensitive tables are derived from these names) and ``src/bdq_qc/data/datum_error_grid.json``
(``UnknownToWGS84Error.DATUM_ERROR_GRID``). ``tools/java_oracle/DatumOracle.java`` must be
compiled into ORACLE_CLASSES_DIR (see ``tools/java_oracle/README.md``).
"""

import json
import re
import subprocess
import sys
from pathlib import Path

DATA = Path(__file__).parent.parent / "src" / "bdq_qc" / "data"
TABLES = {
    "crs": "geographicEPSGNamesCodes",
    "datum": "geographicDatumEPSGNamesCodes",
    "ellipsoid": "geographicEllipsoidEPSGNamesCodes",
}


def main() -> None:
    jar, classes, source = sys.argv[1:4]
    done = subprocess.run(
        ["java", "-cp", f"{jar}:{classes}", "DatumOracle", "dump"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
    )
    dumped = json.loads(done.stdout.splitlines()[-1])
    tables = {name: dict(sorted(dumped[field].items())) for name, field in TABLES.items()}
    for name, field in TABLES.items():
        derived = {key.upper().replace(" ", ""): code for key, code in tables[name].items()}
        assert derived == dumped[field + "CI"], f"{field}: insensitive table is not derivable"
    (DATA / "epsg_geographic.json").write_text(
        json.dumps(tables, indent=0, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    text = Path(source).read_text(encoding="utf-8")
    body = re.search(r"DATUM_ERROR_GRID = \{(.*?)\};", text, re.DOTALL)
    assert body is not None
    grid = [int(item) for item in re.findall(r"-?\d+", body.group(1))]
    assert len(grid) == 36 * 72, len(grid)
    (DATA / "datum_error_grid.json").write_text(json.dumps(grid) + "\n", encoding="utf-8")
    print({name: len(table) for name, table in tables.items()}, len(grid))


if __name__ == "__main__":
    main()
