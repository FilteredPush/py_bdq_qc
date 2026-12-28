"""Spike for Step 1c: the Python equivalent of what geo_ref_qc does with GeoTools.

Two cases, using Shapely and pyproj (the proposed ``geo`` extra):

* ``within_buffer`` - is a WGS84 point inside a boundary expanded by a distance
  in metres (``bdqval:spatialBufferInMeters``)? The boundary is buffered in a
  local azimuthal equidistant projection centred on the point, so the
  distance is in metres at any latitude.
* ``to_wgs84`` - transform coordinates from another CRS to WGS84 (the
  ``DwCGeoRefDQ`` datum handling).

This is a prototype and not part of the package.
"""

import numpy as np
import shapely
from pyproj import CRS, Transformer
from shapely.geometry import Point
from shapely.geometry.base import BaseGeometry
from shapely.prepared import prep

WGS84 = CRS.from_epsg(4326)


def within_buffer(boundary: BaseGeometry, longitude: float, latitude: float, metres: float) -> bool:
    """True if the point is inside the boundary or within ``metres`` of it."""
    point = Point(longitude, latitude)
    if prep(boundary).covers(point):
        return True
    local = CRS.from_proj4(f"+proj=aeqd +lat_0={latitude} +lon_0={longitude} +datum=WGS84 +units=m")
    to_local = Transformer.from_crs(WGS84, local, always_xy=True).transform
    projected = shapely.transform(boundary, lambda c: np.column_stack(to_local(c[:, 0], c[:, 1])))
    return bool(projected.distance(Point(0, 0)) <= metres)


def to_wgs84(source_epsg: int, x: float, y: float) -> tuple[float, float]:
    """Return (longitude, latitude) in WGS84 for a point in ``source_epsg``."""
    transformer = Transformer.from_crs(CRS.from_epsg(source_epsg), WGS84, always_xy=True)
    lon, lat = transformer.transform(x, y)
    return float(lon), float(lat)
