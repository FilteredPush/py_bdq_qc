"""A small reader for the ESRI shapefile (.shp) and dBase (.dbf) files the SPACE Tests use.

Only what the Natural Earth, Marine Regions and GBIF centroid files need: Point and
Polygon shapes (with their Z and M variants) and the character, numeric and logical dBase
field types. Reading polygons needs Shapely (the optional ``geo`` extra); reading points and
attributes needs nothing.
"""

import struct
from collections.abc import Iterator
from pathlib import Path
from typing import Any

_POINT = (1, 11, 21)
_POLYGON = (5, 15, 25)


# GeoTools trims dBase text as Java's String.trim: every character up to the space
_TRIMMED = "".join(map(chr, range(0x21)))


def read_dbf(path: Path, encoding: str = "utf-8") -> list[dict[str, Any]]:
    """The records of a dBase file as dicts (numbers as float or int, text stripped)."""
    data = path.read_bytes()
    count, header_length, record_length = struct.unpack_from("<IHH", data, 4)
    fields: list[tuple[str, str, int, int]] = []
    offset = 32
    while data[offset] != 0x0D:
        name = data[offset : offset + 11].split(b"\0", 1)[0].decode("ascii")
        kind = chr(data[offset + 11])
        fields.append((name, kind, data[offset + 16], data[offset + 17]))
        offset += 32
    records = []
    for index in range(count):
        start = header_length + index * record_length
        if data[start : start + 1] == b"*":  # deleted
            continue
        position = start + 1
        record: dict[str, Any] = {}
        for name, kind, length, decimals in fields:
            raw = data[position : position + length]
            position += length
            record[name] = _value(raw, kind, decimals, encoding)
        records.append(record)
    return records


def _value(raw: bytes, kind: str, decimals: int, encoding: str) -> Any:
    text = raw.decode(encoding, errors="replace").strip(_TRIMMED)
    if kind in "NF":
        if not text or text.startswith("*"):
            return None
        try:
            return float(text) if decimals or "." in text or "e" in text.lower() else int(text)
        except ValueError:
            return None
    if kind == "L":
        return {"T": True, "t": True, "Y": True, "y": True}.get(text, False) if text else None
    return text or None


def encoding_of(shapefile: Path) -> str:
    """The text encoding named in the sibling ``.cpg`` file, UTF-8 if there is none."""
    cpg = shapefile.with_suffix(".cpg")
    if cpg.exists():
        name = cpg.read_text(encoding="ascii", errors="ignore").strip()
        return {"": "utf-8", "UTF8": "utf-8"}.get(name.upper(), name)
    return "utf-8"


def _records(data: bytes) -> Iterator[tuple[int, int]]:
    """Yield (offset, length) of the content of each record."""
    offset = 100
    while offset + 8 <= len(data):
        length = struct.unpack_from(">i", data, offset + 4)[0] * 2
        yield offset + 8, length
        offset += 8 + length


def read_points(path: Path) -> list[tuple[float, float] | None]:
    """The (x, y) of each Point record of a shapefile, None for a null shape."""
    data = path.read_bytes()
    points: list[tuple[float, float] | None] = []
    for offset, _length in _records(data):
        kind = struct.unpack_from("<i", data, offset)[0]
        if kind in _POINT:
            points.append(struct.unpack_from("<2d", data, offset + 4))
        elif kind == 0:
            points.append(None)
        else:
            raise ValueError(f"{path.name}: shape type {kind} is not a point")
    return points


def read_polygons(path: Path) -> list[Any]:
    """The Shapely geometry (Polygon or MultiPolygon) of each record, None for a null shape.

    A ring is an exterior if its vertices run clockwise and a hole otherwise; a hole belongs to
    the smallest exterior that contains it.
    """
    import numpy as np
    import shapely

    data = path.read_bytes()
    geometries: list[Any] = []
    for offset, _length in _records(data):
        kind = struct.unpack_from("<i", data, offset)[0]
        if kind == 0:
            geometries.append(None)
            continue
        if kind not in _POLYGON:
            raise ValueError(f"{path.name}: shape type {kind} is not a polygon")
        parts, points = struct.unpack_from("<2i", data, offset + 36)
        starts = list(struct.unpack_from(f"<{parts}i", data, offset + 44)) + [points]
        flat = np.frombuffer(data, dtype="<f8", count=points * 2, offset=offset + 44 + 4 * parts)
        xy = flat.reshape(points, 2)
        shells: list[Any] = []
        hole_rings: list[Any] = []
        for begin, end in zip(starts, starts[1:], strict=False):
            ring = xy[begin:end]
            x, y = ring[:, 0], ring[:, 1]
            area2 = float(np.sum(x[:-1] * y[1:] - x[1:] * y[:-1]))
            if area2 <= 0 or not shells:
                shells.append(ring)
            else:
                hole_rings.append(ring)
        holes: list[list[Any]] = [[] for _ in shells]
        if hole_rings:
            outlines = [shapely.Polygon(shell) for shell in shells]
            for ring in hole_rings:
                hole = shapely.Polygon(ring)
                owners = [i for i, outline in enumerate(outlines) if outline.covers(hole)]
                if owners:
                    holes[min(owners, key=lambda i: outlines[i].area)].append(ring)
        polygons = [
            shapely.Polygon(shell, rings) for shell, rings in zip(shells, holes, strict=True)
        ]
        geometries.append(polygons[0] if len(polygons) == 1 else shapely.MultiPolygon(polygons))
    return geometries
