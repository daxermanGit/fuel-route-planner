"""PostGIS corridor search: which stations are near a route and where along it they sit."""

import pytest
from django.contrib.gis.geos import Point
from django.db import connection
from django.test.utils import CaptureQueriesContext

from fuel_planner.core.geo import simplify_route
from fuel_planner.core.units import METERS_PER_MILE
from fuel_planner.stations.models import FuelStation, LocationPrecision
from fuel_planner.stations.selectors import stations_near_route as _stations_near_route

pytestmark = pytest.mark.django_db


def stations_near_route(coordinates, corridor_miles):
    return _stations_near_route(simplify_route(coordinates, 100), corridor_miles)


MILES_PER_DEGREE_LATITUDE = 69.0


def make_station(
    opis_id: int, longitude: float, latitude: float, price: float = 3.0
) -> FuelStation:
    return FuelStation.objects.create(
        opis_id=opis_id, name=f"Station {opis_id}", address="I-35, EXIT 1", city="Somewhere",
        state="TX", rack_id=1, price_per_gallon=price, price_per_gallon_min=price,
        price_per_gallon_max=price, price_samples=1, location=Point(longitude, latitude, srid=4326),
        location_precision=LocationPrecision.CITY_CENTROID,
    )  # fmt: skip


# A route running due north for 2 degrees of latitude (~138 miles) along longitude -97.
NORTHBOUND = [(-97.0, 32.0), (-97.0, 33.0), (-97.0, 34.0)]


def test_returns_stations_inside_the_corridor_ordered_along_the_route():
    make_station(1, -97.0, 33.5)  # on the route, three quarters of the way
    make_station(2, -97.05, 32.5)  # ~2.9 mi west, a quarter of the way
    make_station(3, -97.3, 33.0)  # ~17 mi west: outside a 10 mi corridor
    make_station(4, -97.0, 34.5)  # beyond the finish, ~35 mi away

    found = stations_near_route(NORTHBOUND, corridor_miles=10)

    assert [item.station.opis_id for item in found] == [2, 1]
    assert found[0].route_fraction == pytest.approx(0.25, abs=0.002)
    assert found[1].route_fraction == pytest.approx(0.75, abs=0.002)
    assert found[1].distance_from_route_meters == pytest.approx(0, abs=50)


def test_reports_the_real_distance_from_the_route():
    make_station(1, -97.05, 32.5)

    (found,) = stations_near_route(NORTHBOUND, corridor_miles=10)

    # 0.05 degrees of longitude at latitude 32.5 is ~2.92 miles.
    assert found.distance_from_route_meters / METERS_PER_MILE == pytest.approx(2.92, abs=0.05)


def test_east_west_offsets_are_measured_in_miles_not_degrees():
    # At latitude 47 a degree of longitude is ~47 miles, not 69. A station 0.12 degrees east is
    # ~5.7 miles away: inside a 7-mile corridor, although "degrees x 69" would say 8.3 miles.
    montana_route = [(-110.0, 46.5), (-110.0, 47.5)]
    make_station(1, -109.88, 47.0)

    (found,) = stations_near_route(montana_route, corridor_miles=7)

    assert found.distance_from_route_meters / METERS_PER_MILE == pytest.approx(5.66, abs=0.1)


def test_simplifying_a_wiggly_dense_route_keeps_positions_and_shrinks_the_sql():
    # 4,001 points zig-zagging +-20 m around the meridian: simplification removes the wiggles.
    wiggle_degrees = 0.0002
    dense_route = [
        (-97.0 + (wiggle_degrees if index % 2 else -wiggle_degrees), 32.0 + index * 0.0005)
        for index in range(4001)
    ]
    make_station(1, -97.02, 33.0)

    with CaptureQueriesContext(connection) as queries:
        (found,) = stations_near_route(dense_route, corridor_miles=5)

    assert found.route_fraction == pytest.approx(0.5, abs=0.002)
    assert found.distance_from_route_meters / METERS_PER_MILE == pytest.approx(1.17, abs=0.05)
    assert len(queries[0]["sql"]) < 20_000


def test_station_behind_the_start_projects_to_the_start():
    make_station(1, -97.0, 31.95)  # ~3.5 mi south of the start of a northbound route

    (found,) = stations_near_route(NORTHBOUND, corridor_miles=10)

    assert found.route_fraction == 0
    assert found.distance_from_route_meters / METERS_PER_MILE == pytest.approx(3.45, abs=0.05)


def test_station_beyond_the_finish_projects_to_the_finish():
    make_station(1, -97.0, 34.05)

    (found,) = stations_near_route(NORTHBOUND, corridor_miles=10)

    assert found.route_fraction == 1


def test_stations_at_the_same_point_are_ordered_by_price_then_id():
    for opis_id, price in [(3, 3.10), (2, 2.90), (1, 3.10)]:
        make_station(opis_id, -97.0, 33.0, price=price)

    found = stations_near_route(NORTHBOUND, corridor_miles=1)

    assert [item.station.opis_id for item in found] == [2, 1, 3]


def test_corridor_boundary_is_measured_in_miles():
    make_station(1, -97.0 - 0.1, 33.0)  # 0.1 degrees west at latitude 33 is ~5.8 miles

    assert len(stations_near_route(NORTHBOUND, corridor_miles=5.9)) == 1
    assert stations_near_route(NORTHBOUND, corridor_miles=5.7) == []
