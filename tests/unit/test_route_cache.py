import pytest
from django.core.cache import cache
from django.db import DatabaseError

from fuel_planner.planner.domain.geo import Coordinate
from fuel_planner.planner.route_cache import get_route
from tests.fakes import FakeRouteProvider

DALLAS = Coordinate(32.7767, -96.7970)
CHICAGO = Coordinate(41.8781, -87.6298)


@pytest.fixture(autouse=True)
def empty_cache():
    cache.clear()


def test_first_lookup_calls_the_provider_and_the_second_uses_the_cache():
    provider = FakeRouteProvider()

    first = get_route(provider, DALLAS, CHICAGO, timeout_seconds=60)
    second = get_route(provider, DALLAS, CHICAGO, timeout_seconds=60)

    assert (first.from_cache, second.from_cache) == (False, True)
    assert second.route == first.route
    assert len(provider.calls) == 1


def test_direction_matters():
    provider = FakeRouteProvider()

    get_route(provider, DALLAS, CHICAGO, timeout_seconds=60)
    get_route(provider, CHICAGO, DALLAS, timeout_seconds=60)

    assert len(provider.calls) == 2


def test_a_broken_cache_falls_back_to_the_provider(monkeypatch):
    def broken(*args, **kwargs):
        raise DatabaseError("cache table missing")

    monkeypatch.setattr(cache, "get", broken)
    monkeypatch.setattr(cache, "set", broken)
    provider = FakeRouteProvider()

    lookup = get_route(provider, DALLAS, CHICAGO, timeout_seconds=60)

    assert lookup.from_cache is False
    assert len(provider.calls) == 1
