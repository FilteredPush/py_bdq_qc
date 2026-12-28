"""Generate the Step 15 country data files from the Java reference implementation.

Usage: python tools/gen_country_data.py COUNTRY_LOOKUP_JAVA NE_ADMIN_0_DBF

Writes ``src/bdq_qc/data/country_codes.json`` (the country name to code table of
``CountryLookup``, in source order; a name repeated in the source keeps all its values, as the
Java ``ArrayListMultimap`` does) and ``src/bdq_qc/data/ne_admin0_names.json`` (the NAME column of
the Natural Earth 10m admin-0 countries dataset the Java library ships, which is public domain).
Only names are needed, so the dBase file is read directly.
"""

import json
import re
import struct
import sys
from pathlib import Path

DATA = Path(__file__).parent.parent / "src" / "bdq_qc" / "data"
PUT = re.compile(r'^\s*codes\.putAll\("((?:[^"\\]|\\.)*)",\s*ImmutableSet\.of\(([^)]*)\)\);', re.M)


def code_table(source: Path) -> dict[str, list[str]]:
    text = source.read_text(encoding="utf-8")
    table: dict[str, list[str]] = {}
    for name, values in PUT.findall(text):
        table.setdefault(name, []).extend(re.findall(r'"([^"]*)"', values))
    assert text.count("codes.putAll(") == len(PUT.findall(text)), "unparsed putAll"
    return table


def dbf_names(path: Path, column: str = "NAME") -> list[str]:
    data = path.read_bytes()
    count, header, size = struct.unpack("<IHH", data[4:12])
    fields, offset = [], 32
    while data[offset] != 0x0D:
        fields.append((data[offset : offset + 11].split(b"\0")[0].decode(), data[offset + 16]))
        offset += 32
    start = 1 + sum(width for _, width in fields[: [n for n, _ in fields].index(column)])
    width = dict(fields)[column]
    names = []
    for index in range(count):
        record = data[header + index * size : header + (index + 1) * size]
        names.append(record[start : start + width].decode("utf-8").strip())
    return names


def main() -> None:
    table = code_table(Path(sys.argv[1]))
    names = dbf_names(Path(sys.argv[2]))
    (DATA / "country_codes.json").write_text(
        json.dumps(table, ensure_ascii=False, indent=0) + "\n", encoding="utf-8"
    )
    (DATA / "ne_admin0_names.json").write_text(
        json.dumps(names, ensure_ascii=False, indent=0) + "\n", encoding="utf-8"
    )
    print(len(table), "names with codes;", len(names), "Natural Earth names")


if __name__ == "__main__":
    main()
