"""Interfaces (ports) for external services, and the errors they may raise.

The service layer depends on these protocols; `ors.py` implements them for openrouteservice and
the tests implement them with in-memory fakes.
"""

from dataclasses import dataclass
from typing import Protocol

from .domain.geo import Coordinate, Route


@dataclass(frozen=True)
class GeocodedPlace:
    """Best match returned by a geocoder."""

    coordinate: Coordinate
    label: str
    country_code: str  # ISO 3166-1 alpha-3, e.g. "USA"
    region_code: str  # state code for US results, e.g. "TX"


class RouteProvider(Protocol):
    """Builds truck routes."""

    def route(self, start: Coordinate, finish: Coordinate) -> Route:
        """Return a truck route between two points or raise a `RoutingError`."""
        ...


class Geocoder(Protocol):
    """Turns free text into coordinates, restricted to the USA."""

    def geocode(self, text: str) -> GeocodedPlace | None:
        """Return the best US match for an address or place, None if nothing matches.

        Raises a `RoutingError` when the provider fails.
        """
        ...

    def geocode_city(self, text: str) -> GeocodedPlace | None:
        """Like `geocode`, but only accept cities, towns and similar settlements."""
        ...


class RoutingError(Exception):
    """Base class for failures of the routing/geocoding provider."""


class RouteNotFoundError(RoutingError):
    """The provider cannot build a route between the points (no road, too long, off-network)."""


class RoutingQuotaExceededError(RoutingError):
    """The provider's daily or per-minute quota is exhausted."""


class RoutingUnavailableError(RoutingError):
    """The provider timed out, is down or answered something unexpected."""


class RoutingConfigurationError(RoutingError):
    """The provider rejected our credentials or the API key is missing."""


class RoutingClient(RouteProvider, Geocoder, Protocol):
    """A provider offering both routing and geocoding (such as openrouteservice)."""
