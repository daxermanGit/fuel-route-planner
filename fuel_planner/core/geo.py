"""Coordinate systems and GEOS helpers shared by the station search and the presenters."""

from collections.abc import Sequence

from django.contrib.gis.geos import LineString

WGS84_SRID = 4326
# NAD83 / Conus Albers (metres). Its linear scale error stays around 1% or less across the
# contiguous US: accurate enough for positions along a route and much faster than geography
# operations (measurements in ADR 0005).
CONUS_ALBERS_SRID = 5070
COORDINATE_DECIMALS = 5  # ~1 m


def simplified_route(
    coordinates: Sequence[tuple[float, float]], tolerance_meters: float
) -> tuple[LineString, LineString]:
    """Simplify a (lon, lat) polyline in metres; return it in EPSG:5070 and in WGS84."""
    projected = LineString(coordinates, srid=WGS84_SRID).transform(CONUS_ALBERS_SRID, clone=True)
    projected = projected.simplify(tolerance_meters)
    return projected, projected.transform(WGS84_SRID, clone=True)
