"""The two cases of the Step 1c geospatial spike (skipped without the geo extra)."""

import sys
from pathlib import Path

import pytest

pytest.importorskip("shapely")
pytest.importorskip("pyproj")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))

from geospatial_spike import to_wgs84, within_buffer  # noqa: E402
from shapely.geometry import box  # noqa: E402

SQUARE = box(0, 0, 1, 1)


@pytest.mark.parametrize(
    ("lon", "lat", "metres", "expected"),
    [
        (0.5, 0.5, 0, True),
        (1.01, 0.5, 3000, True),  # about 1.1 km outside
        (1.05, 0.5, 3000, False),  # about 5.6 km outside
        (1.01, 0.5, 0, False),
    ],
)
def test_point_within_boundary_plus_buffer(lon, lat, metres, expected):
    assert within_buffer(SQUARE, lon, lat, metres) is expected


def test_buffer_is_metres_at_high_latitude():
    # 0.02 degrees of longitude at 70N is about 760 m, not 2 km
    square = box(10, 70, 11, 71)
    assert within_buffer(square, 11.02, 70.5, 1000) is True
    assert within_buffer(square, 11.05, 70.5, 1000) is False


def test_crs_transform_utm_central_meridian():
    lon, lat = to_wgs84(32633, 500000.0, 0.0)  # UTM 33N, central meridian 15E
    assert lon == pytest.approx(15.0, abs=1e-7)
    assert lat == pytest.approx(0.0, abs=1e-7)
