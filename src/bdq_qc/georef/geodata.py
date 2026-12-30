"""The spatial datasets of the Step 16a Tests, their download and their queries.

Java reference: ``util/GISDataLoader``, ``util/SharedShapefiles`` and the spatial queries of
``util/GEOUtil``, which read four shapefiles from the geo_ref_qc jar through GeoTools. The
Python port reads the same files (pinned by commit and SHA-256) with the in-house reader of
``shapefile`` and answers ``ILIKE`` and ``DWITHIN`` queries with Shapely, the optional ``geo``
extra. Nothing is shipped in the wheel, because of the size of the files and to keep their
provenance and licences apart from the Apache-2.0 code: ``bdq-qc-data fetch`` downloads and
verifies the files into ``$BDQ_QC_DATA`` (default ``$XDG_DATA_HOME/bdq-qc``,
``~/.local/share/bdq-qc``). A Test whose data or Shapely is missing raises
``ServiceUnavailable``, which becomes ``EXTERNAL_PREREQUISITES_NOT_MET``.

Distances are the planar distance in degrees, as Java's: GeoTools ignores the unit of
``DWITHIN``, and Java divides kilometres by 111.
"""

import argparse
import dataclasses
import hashlib
import math
import os
import re
import threading
import urllib.request
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from bdq_qc.ffdq import ConfigurationError, ServiceUnavailable
from bdq_qc.georef import shapefile
from bdq_qc.georef.countrylookup import _like_pattern

SOURCE = (
    "https://raw.githubusercontent.com/FilteredPush/geo_ref_qc/"
    "7e86c5062e71c8f0cc157189fed2e93ccecdfc83/src/main/resources/org.filteredpush.kuration.services/"
)
# the minor islands were added to geo_ref_qc after the commit above
MINOR_ISLANDS_SOURCE = (
    "https://raw.githubusercontent.com/FilteredPush/geo_ref_qc/"
    "1e30cc1eeea5ee941b372f392aa3593b06935f1a/src/main/resources/org.filteredpush.kuration.services/"
)
KM_PER_DEGREE = 111.0

ADMIN_1 = "ne_10m_admin_1_states_provinces"
LAND = "ne_10m_land"
MINOR_ISLANDS = "ne_10m_minor_islands"
COUNTRIES_AND_EEZ = "merged_countries_and_eez"
CENTROIDS = "gbif_pcli_country_centroids"

# SHA-256 of each file of the pinned commit; the .cpg files all hold "UTF-8".
CHECKSUMS: dict[str, str] = {
    f"{ADMIN_1}.shp": "29314ae535d16b011b195b79aec19c77f8a5787ac5b340f5aa46e526aaaa95a3",
    f"{ADMIN_1}.dbf": "cf26d670f271108bdc8676aa6274f4a5b5409d379f3ee48f7cd3f8ffe6b8a9f0",
    f"{ADMIN_1}.cpg": "3ad3031f5503a4404af825262ee8232cc04d4ea6683d42c5dd0a2f2a27ac9824",
    f"{LAND}.shp": "4cad3a49bc75c1a4c2f3d7efae04f2f8e63151c96764b2658effabf524331fa6",
    f"{LAND}.dbf": "009462252ffb7d62d4acac447a57013dbb94d8deb59ec46fa0eb63a2d099c921",
    f"{LAND}.cpg": "3ad3031f5503a4404af825262ee8232cc04d4ea6683d42c5dd0a2f2a27ac9824",
    f"{MINOR_ISLANDS}.shp": "efc446b18c3496c88ccec8cfe937f1af3f3f8c2dd1b63d9722a153b0744f0b48",
    f"{MINOR_ISLANDS}.dbf": "f3ecdcdffe964cfbb855c107c0ea39fff38072ad2d5362a06544145a386bc81b",
    f"{MINOR_ISLANDS}.cpg": "3ad3031f5503a4404af825262ee8232cc04d4ea6683d42c5dd0a2f2a27ac9824",
    f"{COUNTRIES_AND_EEZ}.shp": "7f8b0513c5ba11e6fb1f24176d52f5e3b3942afb5300388833e8bc62d1e5cd68",
    f"{COUNTRIES_AND_EEZ}.dbf": "5de9d94ec1535948385dbe388d4bf4c16a0a4cf714176526f5ed588cf3278ed1",
    f"{COUNTRIES_AND_EEZ}.cpg": "3ad3031f5503a4404af825262ee8232cc04d4ea6683d42c5dd0a2f2a27ac9824",
    f"{CENTROIDS}.shp": "e082b4eb7831909bfbd0f4f2c18f46408a7ae7f6b7063ac6f10096f174d337b5",
    f"{CENTROIDS}.dbf": "3d13f7133138af556bac9ce2f6df7b5ecdd185be14ee8446d026a25ab2a0c209",
    f"{CENTROIDS}.cpg": "3ad3031f5503a4404af825262ee8232cc04d4ea6683d42c5dd0a2f2a27ac9824",
}

_POINT_DATASETS = (CENTROIDS,)


def data_dir() -> Path:
    """The directory of the datasets: ``$BDQ_QC_DATA``, else the XDG data home's ``bdq-qc``."""
    configured = os.environ.get("BDQ_QC_DATA")
    if configured:
        return Path(configured)
    base = os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local" / "share")
    return Path(base) / "bdq-qc"


def _digest(path: Path) -> str:
    sha = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            sha.update(block)
    return sha.hexdigest()


def is_available(directory: Path | None = None) -> bool:
    """Are Shapely and all the dataset files present (not verified)?"""
    try:
        import shapely  # noqa: F401
    except ImportError:
        return False
    base = directory or data_dir()
    return all((base / name).is_file() for name in CHECKSUMS)


def check_available(names: Sequence[str], directory: Path | None = None) -> None:
    """Check local prerequisites without downloading; raise an actionable configuration error."""
    problems = []
    try:
        import shapely  # noqa: F401
    except ImportError:
        problems.append("Shapely is not installed (run: pip install 'py-bdq-qc[geo]')")
    base = directory or data_dir()
    missing = [
        name
        for name in names
        if not all((base / f"{name}.{extension}").is_file() for extension in ("shp", "dbf"))
    ]
    if missing:
        problems.append(
            f"spatial dataset(s) not found in {base}: {', '.join(missing)} (run: bdq-qc-data fetch)"
        )
    if problems:
        raise ConfigurationError(
            "missing prerequisites for the selected spatial Tests: " + "; ".join(problems)
        )


def _url(name: str) -> str:
    return (MINOR_ISLANDS_SOURCE if name.startswith(MINOR_ISLANDS) else SOURCE) + name


def fetch(
    directory: Path | None = None,
    *,
    opener: Callable[[str], Any] = urllib.request.urlopen,
    log: Callable[[str], None] = lambda message: None,
) -> list[Path]:
    """Download the missing or changed files into ``directory`` and verify their SHA-256."""
    base = directory or data_dir()
    base.mkdir(parents=True, exist_ok=True)
    fetched = []
    for name, expected in CHECKSUMS.items():
        target = base / name
        if target.is_file() and _digest(target) == expected:
            continue
        log(f"fetching {name}")
        partial = target.with_name(target.name + ".part")
        sha = hashlib.sha256()
        with opener(_url(name)) as response, partial.open("wb") as out:
            for block in iter(lambda: response.read(1 << 20), b""):
                sha.update(block)
                out.write(block)
        if sha.hexdigest() != expected:
            partial.unlink()
            raise ServiceUnavailable(f"{name}: checksum differs from the pinned file")
        partial.replace(target)
        fetched.append(target)
    return fetched


class CqlError(Exception):
    """Where Java's ECQL parser rejects the query it builds from the inputs."""


_BLANKS = "[ \\t\\r\\n\\f]"
_NUMBER = rf"-?{_BLANKS}*(?:[0-9]+\.?[0-9]*|\.[0-9]+)(?:[eE][+-]?[0-9]+)?"
_ECQL_NUMBER = re.compile(rf"{_BLANKS}*({_NUMBER}){_BLANKS}*")
_ECQL_POINT = re.compile(rf"{_BLANKS}*({_NUMBER}){_BLANKS}+({_NUMBER}){_BLANKS}*")


def _value(text: str) -> float:
    return float(re.sub(_BLANKS, "", text))


def ecql_number(text: str | None) -> float:
    """The number ECQL reads where Java concatenates ``text`` into a ``POINT(x y)`` coordinate.

    A sign must be ``-`` (``+`` is rejected), a ``d``, ``f`` or ``L`` suffix, hexadecimal, ``NaN``
    and ``Infinity`` are not numbers, and only blanks, tabs and line breaks may surround it.
    """
    found = None if text is None else _ECQL_NUMBER.fullmatch(text)  # Java writes "null"
    if found is None:
        raise CqlError(f"Not an ECQL number: {text!r}")
    return _value(found.group(1))


def ecql_point(longitude: str | None, latitude: str | None) -> tuple[float, float]:
    """The ``(x, y)`` ECQL reads from ``POINT(<longitude> <latitude>)`` built from the two texts.

    Java concatenates the texts unchecked, so one text may hold both numbers (``"10 45"`` with an
    empty other); anything that is not exactly two numbers is an ECQL error.
    """
    joined = (
        f"{'null' if longitude is None else longitude} {'null' if latitude is None else latitude}"
    )
    found = _ECQL_POINT.fullmatch(joined)
    if found is None:
        raise CqlError(f"Not an ECQL point: POINT({joined})")
    return _value(found.group(1)), _value(found.group(2))


@dataclass
class Layer:
    """The attributes and geometries of one dataset, with Java's ``ILIKE`` and ``DWITHIN``."""

    records: list[dict[str, Any]]
    geometries: list[Any]
    _tree: Any = dataclasses.field(default=None, repr=False, compare=False)

    def matching(self, tests: Sequence[tuple[str, str]]) -> list[int]:
        """Indices of the records for which any ``(field, ILIKE pattern)`` holds.

        Raises ``ValueError`` where GeoTools throws (a pattern ending in its escape character).
        """
        compiled = []
        for field, pattern in tests:
            trailing = len(pattern) - len(pattern.rstrip("\\"))
            if trailing % 2:
                raise ValueError("The pattern ends with the escape character")
            # Java lower-cases both sides (so "İ" becomes "i" plus a combining dot and does not
            # match "I"), where a case-insensitive regex would fold them together
            like = _like_pattern(pattern.lower())
            compiled.append((field, None if like is None else re.compile(like.pattern, re.DOTALL)))
        found = []
        for index, record in enumerate(self.records):
            for field, regex in compiled:
                value = record.get(field)
                if value is not None and regex is not None and regex.fullmatch(str(value).lower()):
                    found.append(index)
                    break
        return found

    def near(
        self,
        longitude: float,
        latitude: float,
        degrees: float,
        among: list[int],
        *,
        negative_fails: bool = False,
    ) -> bool:
        """Is the point within ``degrees`` (planar) of the geometry of any record of ``among``?

        A negative distance is an error where Java's query raises one (``negative_fails``) and
        otherwise matches nothing.
        """
        import shapely

        if negative_fails and degrees < 0:
            raise CqlError("DWITHIN needs a distance of zero or more")
        if not all(math.isfinite(value) for value in (longitude, latitude, degrees)):
            raise CqlError("NaN and Infinity are not numbers in ECQL")
        if not among:
            return False
        point = shapely.Point(longitude, latitude)
        geoms = [self.geometries[i] for i in among if self.geometries[i] is not None]
        if not geoms:
            return False
        return bool(shapely.dwithin(geoms, point, degrees).any())

    def near_geodesic(
        self, longitude: float, latitude: float, distance_m: float, among: list[int]
    ) -> bool:
        """Is the point on, or within a geodesic (WGS84) distance of, a geometry of ``among``?"""
        geoms = [self.geometries[i] for i in among if self.geometries[i] is not None]
        return within_geodesic(geoms, longitude, latitude, distance_m)

    def containing(self, longitude: float, latitude: float) -> list[int]:
        """Indices of the records whose geometry contains the point (``CONTAINS``).

        As in Java a point on a boundary is not contained. NaN and infinite ordinates are
        contained by nothing.
        """
        import shapely

        if not all(math.isfinite(value) for value in (longitude, latitude)):
            return []
        if self._tree is None:
            geoms = [g for g in self.geometries if g is not None]
            shapely.prepare(geoms)
            self._tree = shapely.STRtree(self.geometries)
        found = self._tree.query(shapely.Point(longitude, latitude), predicate="within")
        return sorted(int(index) for index in found)

    def everything(self) -> list[int]:
        return list(range(len(self.records)))


_LOCK = threading.Lock()
_LAYERS: dict[tuple[Path, str], Layer] = {}


def layer(name: str, directory: Path | None = None) -> Layer:
    """The loaded dataset ``name``, read once per process and data directory."""
    base = directory or data_dir()
    key = (base, name)
    with _LOCK:
        cached = _LAYERS.get(key)
        if cached is not None:
            return cached
        try:
            import shapely  # noqa: F401
        except ImportError as error:
            raise ServiceUnavailable(
                "Shapely is not installed (pip install 'py-bdq-qc[geo]')"
            ) from error
        shp = base / f"{name}.shp"
        if not all((base / f"{name}.{ext}").is_file() for ext in ("shp", "dbf")):
            raise ServiceUnavailable(
                f"The spatial dataset {name} is not in {base} (run 'bdq-qc-data fetch')"
            )
        records = shapefile.read_dbf(shp.with_suffix(".dbf"), shapefile.encoding_of(shp))
        if name in _POINT_DATASETS:
            import shapely as _shapely

            geoms: list[Any] = [
                None if xy is None else _shapely.Point(*xy) for xy in shapefile.read_points(shp)
            ]
        else:
            geoms = shapefile.read_polygons(shp)
        loaded = Layer(records, geoms)
        _LAYERS[key] = loaded
        return loaded


def clear_cache() -> None:
    with _LOCK:
        _LAYERS.clear()


def degrees(distance_km: float) -> float:
    return distance_km / KM_PER_DEGREE


_POLAR_RADIUS_M = 6356752.0
_METERS_PER_DEGREE_LATITUDE = 110500.0
_SEGMENT_DEGREES = 0.1


def _window(longitude: float, latitude: float, distance_m: float) -> tuple[float, float]:
    """Half-widths in degrees (latitude, longitude) of a window holding everything within range."""
    half_lat = distance_m / _METERS_PER_DEGREE_LATITUDE + 0.1
    extreme = min(abs(latitude) + half_lat, 90.0)
    if extreme >= 89.0:
        return half_lat, 180.0
    half_lon = (
        math.degrees(distance_m / (_POLAR_RADIUS_M * math.cos(math.radians(extreme)))) * 1.05 + 0.1
    )
    return half_lat, min(half_lon, 180.0)


def within_geodesic(
    geometries: Sequence[Any], longitude: float, latitude: float, distance_m: float
) -> bool:
    """Is the point on or within ``distance_m`` metres (geodesic, WGS84) of any geometry?

    Distances are the same in every direction, and wrap at the antimeridian and over the poles.
    A point on a boundary is within any distance (zero too); a negative distance matches nothing.
    The geometries are in longitude and latitude. Those near the point are clipped to a window
    around it, their segments cut to 0.1 degrees and projected into an azimuthal equidistant
    plane centred on the point, where the distance to the point is the geodesic distance.
    """
    import numpy as np
    import shapely

    if not all(math.isfinite(value) for value in (longitude, latitude, distance_m)):
        raise CqlError("NaN and Infinity are not numbers")
    geoms = [g for g in geometries if g is not None]
    if not geoms:
        return False
    point = shapely.Point(longitude, latitude)
    if bool(shapely.intersects(geoms, point).any()):
        return True
    if distance_m <= 0 or not (abs(latitude) <= 90.0 and abs(longitude) <= 180.0):
        return False
    try:
        from pyproj import Transformer
    except ImportError as error:  # pragma: no cover - declared in the geo extra
        raise ServiceUnavailable("pyproj is needed for geodesic distances") from error
    half_lat, half_lon = _window(longitude, latitude, distance_m)
    transformer = Transformer.from_crs(
        "EPSG:4326",
        f"+proj=aeqd +lat_0={latitude!r} +lon_0={longitude!r} +x_0=0 +y_0=0 +ellps=WGS84 +units=m",
        always_xy=True,
    )
    shifts = (-360.0, 0.0, 360.0) if half_lon < 180.0 else (0.0,)
    ymin, ymax = max(latitude - half_lat, -90.0), min(latitude + half_lat, 90.0)
    origin = shapely.Point(0.0, 0.0)
    tree = shapely.STRtree(geoms)
    for shift in shifts:
        xmin, xmax = longitude - half_lon + shift, longitude + half_lon + shift
        if half_lon >= 180.0:
            xmin, xmax = -180.0, 180.0
        window = shapely.box(xmin, ymin, xmax, ymax)
        for index in np.atleast_1d(tree.query(window)):
            clipped = shapely.clip_by_rect(geoms[int(index)], xmin, ymin, xmax, ymax)
            if clipped.is_empty:
                continue
            cut = shapely.segmentize(clipped, _SEGMENT_DEGREES)
            projected = shapely.transform(
                cut, lambda xy: np.column_stack(transformer.transform(xy[:, 0], xy[:, 1]))
            )
            if shapely.distance(origin, projected) <= distance_m:
                return True
    return False


ATTRIBUTION = """\
Data licences and credits:
  Natural Earth (ne_10m_land, ne_10m_minor_islands, ne_10m_admin_1_states_provinces, admin-0
    countries): public domain.
    Credit: Natural Earth. Free vector and raster map data @ naturalearthdata.com.
  Exclusive Economic Zones: World EEZ v11, licensed CC BY 4.0
    (https://creativecommons.org/licenses/by/4.0/); the CC BY provisions prevail over the
    Marine Regions terms of use. Marine Regions kindly requests that its products are not made
    available for download elsewhere and that marineregions.org is consulted for the latest data.
    Citation: Flanders Marine Institute (2019). Maritime Boundaries Geodatabase: Maritime
    Boundaries and Exclusive Economic Zones (200NM), version 11. Available online at
    https://www.marineregions.org/. https://doi.org/10.14284/386
  merged_countries_and_eez: a merger of the Natural Earth countries and the World EEZ v11,
    made by the geo_ref_qc project (FilteredPush); modified from the originals.
  gbif_pcli_country_centroids: from the Centroids for Country Codes PCLI file compiled by
    John Waller for GBIF (https://github.com/jhnwllr/catalogue-of-centroids); no licence is
    stated there, so its licence is unconfirmed.
"""


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="bdq-qc-data", description="Manage the spatial datasets of the SPACE Tests."
    )
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("fetch", help="download and verify the datasets (about 55 MB)")
    sub.add_parser("path", help="print the data directory")
    sub.add_parser("status", help="report whether the datasets are present")
    args = parser.parse_args(argv)
    if args.command == "path":
        print(data_dir())
    elif args.command == "status":
        available = is_available()
        print(f"{data_dir()}: {'complete' if available else 'incomplete or Shapely missing'}")
        return 0 if available else 1
    else:
        try:
            fetch(log=print)
        except (ServiceUnavailable, OSError) as error:
            print(f"bdq-qc-data: {error}")
            return 1
        print(f"datasets in {data_dir()}")
        print(ATTRIBUTION, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
