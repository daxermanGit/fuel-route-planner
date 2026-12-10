"""Small GEOS helpers for presenting routes."""

from collections.abc import Sequence

from django.contrib.gis.geos import LineString

from fuel_planner.stations.selectors import CONUS_ALBERS_SRID, WGS84_SRID

COORDINATE_DECIMALS = 5  # ~1 m


def simplified_coordinates(
    coordinates: Sequence[tuple[float, float]], tolerance_meters: float
) -> list[list[float]]:
    """Return a lighter copy of a (lon, lat) polyline for display, rounded to ~1 m."""
    line = LineString(coordinates, srid=WGS84_SRID).transform(CONUS_ALBERS_SRID, clone=True)
    simplified = line.simplify(tolerance_meters).transform(WGS84_SRID, clone=True)
    return [
        [round(longitude, COORDINATE_DECIMALS), round(latitude, COORDINATE_DECIMALS)]
        for longitude, latitude in simplified.coords
    ]
