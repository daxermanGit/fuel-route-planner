"""The openrouteservice adapter, tested against an in-memory HTTP transport (no network)."""

import json

import httpx
import pytest

from fuel_planner.planner.domain.geo import Coordinate
from fuel_planner.planner.ors import DIRECTIONS_PATH, GEOCODE_PATH, OpenRouteServiceClient
from fuel_planner.planner.ports import (
    RouteNotFoundError,
    RoutingConfigurationError,
    RoutingQuotaExceededError,
    RoutingUnavailableError,
)

DALLAS = Coordinate(latitude=32.7767, longitude=-96.7970)
CHICAGO = Coordinate(latitude=41.8781, longitude=-87.6298)

DIRECTIONS_RESPONSE = {
    "type": "FeatureCollection",
    "features": [
        {
            "type": "Feature",
            "properties": {"summary": {"distance": 1_500_000.0, "duration": 54_000.0}},
            "geometry": {
                "type": "LineString",
                "coordinates": [[-96.797, 32.7767], [-87.6298, 41.8781]],
            },
        }
    ],
}


def _client(handler):
    return OpenRouteServiceClient(
        "secret", "https://ors.test", 5, transport=httpx.MockTransport(handler)
    )


def test_route_sends_truck_request_with_raw_key_and_parses_geojson():
    seen = {}

    def handler(request):
        seen["request"] = request
        return httpx.Response(200, json=DIRECTIONS_RESPONSE)

    route = _client(handler).route(DALLAS, CHICAGO)

    request = seen["request"]
    body = json.loads(request.content)
    assert request.url.path == DIRECTIONS_PATH
    assert request.headers["Authorization"] == "secret"
    assert body["coordinates"] == [[-96.797, 32.7767], [-87.6298, 41.8781]]
    assert body["options"] == {"vehicle_type": "hgv"}
    assert body["instructions"] is False
    assert route.distance_meters == 1_500_000.0
    assert route.coordinates[0] == (-96.797, 32.7767)


@pytest.mark.parametrize(
    ("status", "body", "error"),
    [
        (401, {"error": "Authorization field missing"}, RoutingConfigurationError),
        (403, {"error": "Access to this API has been disallowed"}, RoutingConfigurationError),
        (403, {"error": "Quota exceeded"}, RoutingQuotaExceededError),
        (429, {"error": "Rate limit exceeded"}, RoutingQuotaExceededError),
        (404, {"error": {"code": 2010, "message": "Could not find point 0"}}, RouteNotFoundError),
        (404, {"error": {"code": 2009, "message": "Route could not be found"}}, RouteNotFoundError),
        (400, {"error": {"code": 2004, "message": "Distance exceeds limit"}}, RouteNotFoundError),
        (500, {"error": {"code": 2099, "message": "Unknown"}}, RoutingUnavailableError),
        (502, "<html>bad gateway</html>", RoutingUnavailableError),
    ],
)
def test_route_maps_provider_errors(status, body, error):
    def handler(request):
        if isinstance(body, str):
            return httpx.Response(status, text=body)
        return httpx.Response(status, json=body)

    with pytest.raises(error):
        _client(handler).route(DALLAS, CHICAGO)


def test_timeout_becomes_unavailable_error():
    def handler(request):
        raise httpx.ReadTimeout("slow", request=request)

    with pytest.raises(RoutingUnavailableError):
        _client(handler).route(DALLAS, CHICAGO)


def test_malformed_success_payload_becomes_unavailable_error():
    with pytest.raises(RoutingUnavailableError):
        _client(lambda request: httpx.Response(200, json={"features": []})).route(DALLAS, CHICAGO)


def test_geocode_city_restricts_to_usa_and_settlements():
    seen = {}

    def handler(request):
        seen["path"] = request.url.path
        seen["params"] = dict(request.url.params)
        return httpx.Response(
            200,
            json={
                "features": [
                    {
                        "geometry": {"coordinates": [-96.8, 32.78]},
                        "properties": {
                            "label": "Dallas, TX, USA",
                            "country_a": "USA",
                            "region_a": "TX",
                        },
                    }
                ]
            },
        )

    place = _client(handler).geocode_city("Dallas, TX")

    assert seen["path"] == GEOCODE_PATH
    assert seen["params"]["boundary.country"] == "USA"
    assert "locality" in seen["params"]["layers"]
    assert place.region_code == "TX"
    assert place.coordinate == Coordinate(latitude=32.78, longitude=-96.8)


def test_geocode_returns_none_without_matches():
    client = _client(lambda request: httpx.Response(200, json={"features": []}))

    assert client.geocode("Atlantis") is None


def test_missing_api_key_is_a_configuration_error():
    with pytest.raises(RoutingConfigurationError):
        OpenRouteServiceClient("", "https://ors.test", 5)
