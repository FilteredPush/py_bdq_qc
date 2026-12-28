"""Generate tests/data/country_java_parity.jsonl (Step 15) with the Java oracle.

Usage: python tools/gen_country_parity.py JAR ORACLE_CLASSES_DIR

``tools/java_oracle/CountryOracle.java`` must be compiled into ORACLE_CLASSES_DIR (see
``tools/java_oracle/README.md``). The cases cover only the local logic: the ``CountryLookup``
and ``GEOUtil`` helpers, the source authority names, the Natural Earth and datahub branches of
VALIDATION_COUNTRY_FOUND, the branches of VALIDATION_COUNTRYCOUNTRYCODE_CONSISTENT that do not
ask the Getty TGN, and AMENDMENT_COUNTRYCODE_STANDARDIZED. Discrepancies from Java are not
recorded here: see ``tests/test_georef_country_state.py``.
"""

import itertools
import json
import subprocess
import sys
from pathlib import Path

DATA = Path(__file__).parent.parent / "src" / "bdq_qc" / "data"
OUT = Path(__file__).parent.parent / "tests" / "data" / "country_java_parity.jsonl"

EXTRA = [
    None,
    "",
    " ",
    "\t",
    "\x00",
    "\x0e\x0f",
    "x",
    "null",
    "Fred",
    "Aust.",
    "Tasmania",
    "High Seas",
    "United States",
    "USA",
    "United States Minor Outlying Islands",
    "Eswatini",
    "Swaziland",
    "Slovakia",
    "México",
    "Mexico",
    "Cote d'Ivoire",
    "Côte d'Ivoire",
    "Cote d''Ivoire",
    "'",
    "''",
    "%",
    "_",
    "A%",
    "%a",
    "Aus_ralia",
    "Austr%",
    "aUsTrAlIa",
    "AUSTRALIA",
    "australia",
    " Australia",
    "Australia ",
    "Australia\n",
    "Korea\\",
    "Ä",
    "0",
    "00",
    "036",
    "36",
    "0036",
    "0000",
    "00a",
    "1",
    "-36",
    "+36",
    "XZ",
    "ZZ",
    "XX",
    "UK",
    "GB",
    "TL",
    "TLS",
    "tl",
    "TLa",
    "NO",
    "no",
    "No",
    "AU",
    "au",
    "Au",
    " au",
    "au ",
    " AU ",
    "\tAU",
    "AUS",
    "aus",
    "Aus",
    "USA",
    "us",
    "Us",
    "A",
    "AUA",
    "AUAU",
    "A U",
    "A.U.",
    "AU.",
]

SOURCES = [
    "NE_10m_admin_0_countries",
    "ne_10m_admin_0_countries",
    "datahub.io",
    "DataHub",
    "10m-admin-1 boundaries",
    "Getty TGN",
    "https://invalid/invalidservice",
    "HTTPS://INVALID/",
    "https://invalid",
    "The Getty Thesaurus of Geographic Names (TGN)",
    "the getty thesaurus of geographic names (tgn)",
    "NE_land_union_islands",
    "GBIF Catalogue of Country Centroids",
    "catalogue-of-centroids",
    "ADM1 boundaries",
    "ADM1 boundaries UNION EEZ",
    "10m-admin-1 boundaries UNION with Exclusive Economic Zones",
    "unknown",
    "",
    " ",
    None,
    " datahub",
]


def values():
    names = json.loads((DATA / "country_codes.json").read_text(encoding="utf-8"))
    ne = json.loads((DATA / "ne_admin0_names.json").read_text(encoding="utf-8"))
    codes = [code for codes in names.values() for code in codes]
    return EXTRA + list(names) + ne + codes + [name.lower() for name in ne[:40]]


def cases():
    every = values()
    for value in every:
        for op in ("CODE2MATCHED", "CODE2", "CODE3", "NAMEFROMCODE", "DATAHUB", "NECOUNTRY"):
            yield op, [value]
        yield "AMENDMENT_COUNTRYCODE_STANDARDIZED", [value]
    for source in SOURCES:
        yield "SOURCE", [source]
    countries = EXTRA + list(json.loads((DATA / "ne_admin0_names.json").read_text("utf-8")))[:60]
    for country, source in itertools.product(countries, SOURCES):
        if source is not None and source.upper().replace(" ", "") in {
            "GETTYTGN",
            "THEGETTYTHESAURUSOFGEOGRAPHICNAMES(TGN)",
            "",
        }:
            continue
        if source in (None, "", " "):
            continue
        yield "VALIDATION_COUNTRY_FOUND", [country, source]
    table = json.loads((DATA / "country_codes.json").read_text(encoding="utf-8"))
    names_by_code: dict[str, set[str]] = {}
    for name, codes in table.items():
        for code in codes:
            names_by_code.setdefault(code, set()).add(name)

    def asks_getty(country, code):
        if not country or not code or not country.strip(chr(0) + " ") or code == "XZ":
            return False
        found = names_by_code.get(code, set())
        return len(found) == 1 and country not in found and country.strip() == country

    for country, code in itertools.product(EXTRA + countries[:40], EXTRA):
        if not asks_getty(country, code):
            yield "VALIDATION_COUNTRYCOUNTRYCODE_CONSISTENT", [country, code]
    for name, codes in itertools.islice(table.items(), 60):
        for code in codes:
            yield "VALIDATION_COUNTRYCOUNTRYCODE_CONSISTENT", [name, code]


def main() -> None:
    jar, classes = sys.argv[1:3]
    rows = [{"op": op, "args": args} for op, args in cases()]
    lines = "".join(json.dumps(row) + "\n" for row in rows)
    done = subprocess.run(
        ["java", "-cp", f"{jar}:{classes}", "CountryOracle"],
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
