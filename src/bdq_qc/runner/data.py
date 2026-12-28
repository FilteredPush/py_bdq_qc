"""Reading TDWG validation-data CSV files, including ones that contain NUL bytes.

The non-printing-characters conformance file holds raw U+0000 characters.
Python 3.10's ``csv`` module rejects them (3.11 and later accept them), so
they are swapped for a private-use placeholder while parsing and restored in
every field, giving the same rows on every supported version.
"""

import csv
from collections.abc import Iterator
from pathlib import Path

PLACEHOLDER = "\ue000"


def read_rows(path: str | Path, required: tuple[str, ...] = ()) -> Iterator[dict[str, str]]:
    """Yield the rows of a validation-data CSV as dicts of strings.

    Raises ``ValueError`` for missing required columns, a file that already
    uses the placeholder character, or malformed CSV; ``OSError`` if unreadable.
    """
    with open(path, newline="", encoding="utf-8-sig") as handle:

        def lines() -> Iterator[str]:
            for line in handle:
                if PLACEHOLDER in line:
                    raise ValueError(f"{path} contains U+E000, which is reserved for NUL handling")
                yield line.replace("\x00", PLACEHOLDER)

        try:
            reader = csv.DictReader(lines())
            missing = [name for name in required if name not in (reader.fieldnames or ())]
            if missing:
                raise ValueError(f"{path} lacks the column(s) {', '.join(missing)}")
            for row in reader:
                yield {
                    (key or "").replace(PLACEHOLDER, "\x00"): (value or "").replace(
                        PLACEHOLDER, "\x00"
                    )
                    for key, value in row.items()
                    if key is not None
                }
        except csv.Error as error:
            raise ValueError(f"{path}: malformed CSV: {error}") from error
