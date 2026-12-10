"""Route caching: the same start/finish pair never calls the routing API twice within the TTL."""

import logging
from dataclasses import dataclass
from typing import TypedDict

from django.core.cache import cache
from django.db import DatabaseError

from .domain.geo import Coordinate, Route
from .ports import RouteProvider

logger = logging.getLogger(__name__)

_CACHE_VERSION = "v1"
_COORDINATE_DECIMALS = 5  # ~1 m; coordinates closer than that share a cache entry


class _CachedRoute(TypedDict):
    coordinates: list[list[float]]
    distance_meters: float
    duration_seconds: float


@dataclass(frozen=True)
class RouteLookup:
    """A route and whether it came from the cache."""

    route: Route
    from_cache: bool


def get_route(
    provider: RouteProvider, start: Coordinate, finish: Coordinate, timeout_seconds: int
) -> RouteLookup:
    """Return the route from the shared cache, or ask the provider once and cache the result.

    A broken cache never breaks routing: errors are logged and the provider is used directly.
    """
    key = _cache_key(start, finish)
    try:
        cached = cache.get(key)
    except DatabaseError:
        logger.warning("Route cache unavailable; calling the routing provider.", exc_info=True)
        cached = None
    if cached is not None:
        return RouteLookup(_route_from_dict(cached), from_cache=True)

    route = provider.route(start, finish)
    try:
        cache.set(key, _route_to_dict(route), timeout=timeout_seconds)
    except DatabaseError:
        logger.warning("Could not store the route in the cache.", exc_info=True)
    return RouteLookup(route, from_cache=False)


def _cache_key(start: Coordinate, finish: Coordinate) -> str:
    def point(coordinate: Coordinate) -> str:
        latitude = round(coordinate.latitude, _COORDINATE_DECIMALS)
        longitude = round(coordinate.longitude, _COORDINATE_DECIMALS)
        return f"{latitude},{longitude}"

    return f"route:{_CACHE_VERSION}:hgv:{point(start)}:{point(finish)}"


def _route_to_dict(route: Route) -> _CachedRoute:
    return {
        "coordinates": [list(pair) for pair in route.coordinates],
        "distance_meters": route.distance_meters,
        "duration_seconds": route.duration_seconds,
    }


def _route_from_dict(data: _CachedRoute) -> Route:
    return Route(
        coordinates=tuple((lon, lat) for lon, lat in data["coordinates"]),
        distance_meters=data["distance_meters"],
        duration_seconds=data["duration_seconds"],
    )
