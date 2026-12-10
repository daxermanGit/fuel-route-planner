"""Geographic value objects shared by the domain, the adapters and the service layer."""

from dataclasses import dataclass

from fuel_planner.core.units import meters_to_miles


@dataclass(frozen=True)
class Coordinate:
    """A WGS84 position. Note the GeoJSON order is (longitude, latitude); this class names both."""

    latitude: float
    longitude: float

    def __post_init__(self) -> None:
        if not -90 <= self.latitude <= 90 or not -180 <= self.longitude <= 180:
            raise ValueError(f"Invalid coordinate: {self.latitude}, {self.longitude}")

    def as_lon_lat(self) -> tuple[float, float]:
        """Return (longitude, latitude), the order used by GeoJSON and routing APIs."""
        return (self.longitude, self.latitude)


@dataclass(frozen=True)
class Route:
    """A driving route returned by a routing provider."""

    coordinates: tuple[tuple[float, float], ...]  # (longitude, latitude) pairs, GeoJSON order
    distance_meters: float
    duration_seconds: float

    @property
    def distance_miles(self) -> float:
        """Route length in statute miles."""
        return meters_to_miles(self.distance_meters)
