"""In-memory implementations of the ports, used instead of mocking HTTP calls."""

from dataclasses import dataclass, field

from fuel_planner.planner.domain.geo import Coordinate, Route
from fuel_planner.planner.ports import GeocodedPlace, RoutingError

_FAKE_SPEED_METERS_PER_SECOND = 25  # ~56 mph


@dataclass
class FakeRouteProvider:
    """Return a fixed route (or raise a fixed error) and record every call."""

    route_to_return: Route | None = None
    error: RoutingError | None = None
    calls: list[tuple[Coordinate, Coordinate]] = field(default_factory=list)

    def route(self, start: Coordinate, finish: Coordinate) -> Route:
        self.calls.append((start, finish))
        if self.error is not None:
            raise self.error
        if self.route_to_return is not None:
            return self.route_to_return
        return straight_route(start, finish, distance_meters=100_000)


@dataclass
class FakeGeocoder:
    """Answer from a dictionary of known texts and record every call."""

    places: dict[str, GeocodedPlace] = field(default_factory=dict)
    calls: list[str] = field(default_factory=list)

    def geocode(self, text: str) -> GeocodedPlace | None:
        self.calls.append(text)
        return self.places.get(text)

    def geocode_city(self, text: str) -> GeocodedPlace | None:
        return self.geocode(text)


def straight_route(
    start: Coordinate, finish: Coordinate, distance_meters: float, points: int = 2
) -> Route:
    """Return a straight-line route between two points with `points` (>= 2) vertices."""
    if points < 2:
        raise ValueError("A route needs at least two points.")
    step = 1 / (points - 1)
    coordinates = tuple(
        (
            start.longitude + (finish.longitude - start.longitude) * index * step,
            start.latitude + (finish.latitude - start.latitude) * index * step,
        )
        for index in range(points)
    )
    duration_seconds = distance_meters / _FAKE_SPEED_METERS_PER_SECOND
    return Route(coordinates, distance_meters=distance_meters, duration_seconds=duration_seconds)


@dataclass
class FakeOpenRouteService:
    """Plays both ports, like the real openrouteservice client."""

    router: FakeRouteProvider = field(default_factory=FakeRouteProvider)
    geocoder: FakeGeocoder = field(default_factory=FakeGeocoder)

    def route(self, start: Coordinate, finish: Coordinate) -> Route:
        return self.router.route(start, finish)

    def geocode(self, text: str) -> GeocodedPlace | None:
        return self.geocoder.geocode(text)

    def geocode_city(self, text: str) -> GeocodedPlace | None:
        return self.geocoder.geocode_city(text)
