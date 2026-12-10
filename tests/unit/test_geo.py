import math

import pytest
from django.contrib.gis.geos import LineString, Point

from fuel_planner.core.geo import CONUS_ALBERS_SRID, WGS84_SRID, simplify_route


def _wavy_route(points: int) -> list[tuple[float, float]]:
    """A ~1,000 km east-west route at latitude 40 with ~300 m wiggles."""
    return [(-100 + index * 0.0025, 40 + 0.0027 * math.sin(index / 3)) for index in range(points)]


def test_simplified_route_stays_within_one_and_a_half_tolerances():
    coordinates = _wavy_route(4000)

    simplified = simplify_route(coordinates, tolerance_meters=100)

    assert len(simplified.projected.coords) < len(coordinates)
    worst = max(
        Point(lon, lat, srid=WGS84_SRID)
        .transform(CONUS_ALBERS_SRID, clone=True)
        .distance(simplified.projected)
        for lon, lat in coordinates[::7]
    )
    assert worst <= 150


def test_simplifying_keeps_the_endpoints():
    coordinates = _wavy_route(500)

    simplified = simplify_route(coordinates, tolerance_meters=100)

    assert simplified.geographic.coords[0] == pytest.approx(LineString(coordinates).coords[0])
    assert simplified.display_coordinates()[-1] == [
        round(coordinates[-1][0], 5),
        round(coordinates[-1][1], 5),
    ]


def test_display_coordinates_are_lon_lat_rounded_to_five_decimals():
    simplified = simplify_route([(-97.123456789, 32.987654321), (-96.0, 33.0)], 100)

    assert simplified.display_coordinates() == [[-97.12346, 32.98765], [-96.0, 33.0]]
