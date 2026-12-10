"""End-to-end API tests: real PostGIS queries and optimizer, fake routing provider."""

import pytest
from django.contrib.gis.geos import Point
from django.core.cache import cache
from django.urls import reverse
from rest_framework.test import APIClient

from fuel_planner.core.units import miles_to_meters
from fuel_planner.planner.api import views
from fuel_planner.planner.domain.geo import Coordinate
from fuel_planner.planner.ports import (
    RouteNotFoundError,
    RoutingConfigurationError,
    RoutingQuotaExceededError,
    RoutingUnavailableError,
)
from fuel_planner.stations.models import FuelStation, LocationPrecision, Place
from tests.fakes import FakeOpenRouteService, FakeRouteProvider, straight_route

pytestmark = pytest.mark.django_db

CREATE_URL = reverse("planner:api-plan-create")
TRIP_MILES = 900
SOUTH = Coordinate(latitude=30.0, longitude=-97.0)
NORTH = Coordinate(latitude=43.0, longitude=-97.0)


@pytest.fixture
def routing(monkeypatch):
    cache.clear()
    route = straight_route(SOUTH, NORTH, miles_to_meters(TRIP_MILES), points=50)
    client = FakeOpenRouteService(router=FakeRouteProvider(route_to_return=route))
    monkeypatch.setattr(views, "get_routing_client", lambda: client)
    return client


@pytest.fixture
def api():
    return APIClient()


@pytest.fixture(autouse=True)
def places():
    Place.objects.create(
        state="TX", name="Southville", name_key="southville", latitude=30.0, longitude=-97.0
    )
    Place.objects.create(
        state="SD", name="Northville", name_key="northville", latitude=43.0, longitude=-97.0
    )


def make_station(opis_id: int, latitude: float, price: float) -> None:
    FuelStation.objects.create(
        opis_id=opis_id, name=f"Station {opis_id}", address="I-35, EXIT 1", city="Town",
        state="TX", rack_id=1, price_per_gallon=price, price_per_gallon_min=price,
        price_per_gallon_max=price, price_samples=1, location=Point(-97.0, latitude, srid=4326),
        location_precision=LocationPrecision.CITY_CENTROID,
    )  # fmt: skip


@pytest.fixture
def stations():
    # Positions along the 900-mile route are roughly (latitude - 30) / 13 x 900.
    make_station(1, 33.0, 3.00)  # ~mile 208
    make_station(2, 36.0, 2.50)  # ~mile 415
    make_station(3, 39.0, 3.50)  # ~mile 623
    make_station(4, 40.0, 2.80)  # ~mile 692


def plan(api, **payload):
    body = {"start": "Southville, TX", "finish": "Northville, SD", **payload}
    return api.post(CREATE_URL, body, format="json")


def test_plan_returns_cost_optimal_stops_and_totals(api, routing, stations):
    response = plan(api)

    assert response.status_code == 201
    body = response.json()
    stops = body["fuel_stops"]
    # The full starting tank passes station 1 ($3.00) because station 2 ($2.50) is reachable and
    # is the cheapest ahead; from there the finish is within range, so it buys exactly what is
    # missing (900 - 500 miles = 40 gallons) and skips the dearer stations 3 and 4.
    assert [stop["station_id"] for stop in stops] == [2]
    assert stops[0]["gallons"] == pytest.approx(40, abs=0.01)
    assert stops[0]["cost"] == pytest.approx(100, abs=0.01)
    assert body["summary"]["total_fuel_cost"] == pytest.approx(
        sum(s["cost"] for s in stops), abs=0.02
    )
    assert body["summary"]["gallons_purchased"] == pytest.approx(TRIP_MILES / 10 - 50, abs=0.05)
    assert body["summary"]["ending_fuel_gallons"] == pytest.approx(0, abs=0.01)
    assert body["route"]["distance_miles"] == pytest.approx(TRIP_MILES)
    assert body["route"]["geometry"]["type"] == "LineString"


def test_common_case_makes_exactly_one_external_call(api, routing, stations):
    body = plan(api).json()

    assert body["meta"]["external_api_calls"] == {"routing": 1, "geocoding": 0}
    assert body["start"]["resolved_by"] == "gazetteer"
    assert len(routing.router.calls) == 1
    assert routing.geocoder.calls == []


def test_repeated_trip_is_served_from_the_route_cache(api, routing, stations):
    plan(api)
    body = plan(api).json()

    assert body["meta"]["route_from_cache"] is True
    assert body["meta"]["external_api_calls"]["routing"] == 0
    assert len(routing.router.calls) == 1


def test_stored_plan_is_returned_without_recomputing(api, routing, stations):
    created = plan(api).json()

    detail = api.get(reverse("planner:api-plan-detail", args=[created["id"]]))

    assert detail.status_code == 200
    assert detail.json() == created
    assert len(routing.router.calls) == 1


def test_map_page_renders_the_stored_plan_with_attribution(api, routing, stations):
    created = plan(api).json()

    page = api.get(created["map_url"])

    assert page.status_code == 200
    assert b"Station 2" in page.content
    assert b"OpenStreetMap" in page.content
    assert b"openrouteservice" in page.content
    assert len(routing.router.calls) == 1


# A cheap station right after the start saves only cents: the default $5 rule drops it.
@pytest.fixture
def cents_saving_station():
    make_station(10, 30.3, 2.49)  # ~mile 21, one cent cheaper than station 2
    make_station(2, 36.0, 2.50)


def test_default_minimum_saving_drops_a_stop_that_saves_cents(api, routing, cents_saving_station):
    body = plan(api).json()

    assert [stop["station_id"] for stop in body["fuel_stops"]] == [2]
    assert body["summary"]["total_fuel_cost"] > body["summary"]["minimum_possible_fuel_cost"]
    assert body["assumptions"]["min_saving_per_stop"] == 5.0


def test_zero_minimum_saving_returns_the_exact_minimum(api, routing, cents_saving_station):
    body = plan(api, min_saving_per_stop=0).json()

    assert [stop["station_id"] for stop in body["fuel_stops"]] == [10, 2]
    assert body["summary"]["total_fuel_cost"] == body["summary"]["minimum_possible_fuel_cost"]


@pytest.mark.parametrize("value", [-1, 1001, "abc"])
def test_invalid_minimum_saving_returns_400(api, routing, value):
    response = plan(api, min_saving_per_stop=value)

    assert response.status_code == 400
    assert "min_saving_per_stop" in response.json()["error"]["details"]


def test_unexpected_errors_keep_the_json_error_shape(api, routing, monkeypatch):
    def explode(*args, **kwargs):
        raise RuntimeError("boom")

    monkeypatch.setattr(views, "plan_trip", explode)
    api.raise_request_exception = False

    response = plan(api)

    assert response.status_code == 500
    assert response.json() == {"error": {"code": "internal_error", "message": "Internal error."}}


def test_starting_with_an_empty_tank_buys_fuel_at_the_first_station(api, routing, stations):
    make_station(5, 30.0, 4.00)  # at the start

    body = plan(api, starting_fuel_gallons=0).json()

    # Each stop buys just enough to reach the next cheaper station: $4.00 -> $3.00 -> $2.50.
    assert [stop["station_id"] for stop in body["fuel_stops"]] == [5, 1, 2]
    assert body["summary"]["gallons_purchased"] == pytest.approx(TRIP_MILES / 10, abs=0.01)
    assert body["summary"]["starting_fuel_gallons"] == 0
    assert body["summary"]["estimated_trip_fuel_cost"] == body["summary"]["total_fuel_cost"]


def test_trip_without_reachable_stations_is_unprocessable(api, routing):
    response = plan(api)

    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "no_reachable_station"
    assert error["details"]["gap_to_mile"] == pytest.approx(TRIP_MILES)


@pytest.mark.parametrize(
    ("payload", "field"),
    [
        ({"start": ""}, "start"),
        ({"finish": None}, "finish"),
        ({"starting_fuel_gallons": 51}, "starting_fuel_gallons"),
        ({"starting_fuel_gallons": -1}, "starting_fuel_gallons"),
    ],
)
def test_invalid_input_returns_400_with_field_details(api, routing, payload, field):
    response = plan(api, **payload)

    assert response.status_code == 400
    error = response.json()["error"]
    assert error["code"] == "invalid_request"
    assert field in error["details"]


@pytest.mark.parametrize(
    ("payload", "code"),
    [
        ({"finish": "Southville, TX"}, "same_location"),
        ({"start": "30.0, -97.0", "finish": "30.000001, -97.0"}, "same_location"),
        ({"finish": "Anchorage, AK"}, "outside_service_area"),
        ({"finish": "Atlantis, TX"}, "location_not_found"),
    ],
)
def test_unusable_locations_return_400(api, routing, payload, code):
    response = plan(api, **payload)

    assert response.status_code == 400
    assert response.json()["error"]["code"] == code
    assert routing.router.calls == []


@pytest.mark.parametrize(
    ("error", "status", "code"),
    [
        (RouteNotFoundError("Could not find point 1"), 422, "route_not_found"),
        (RoutingQuotaExceededError("quota"), 503, "routing_quota_exceeded"),
        (RoutingConfigurationError("bad key"), 503, "routing_not_configured"),
        (RoutingUnavailableError("timeout"), 502, "routing_unavailable"),
    ],
)
def test_routing_failures_map_to_http_errors(api, routing, error, status, code):
    routing.router.error = error

    response = plan(api)

    assert response.status_code == status
    assert response.json()["error"]["code"] == code


def test_unknown_plan_returns_404(api):
    response = api.get(
        reverse("planner:api-plan-detail", args=["00000000-0000-0000-0000-000000000000"])
    )

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"
