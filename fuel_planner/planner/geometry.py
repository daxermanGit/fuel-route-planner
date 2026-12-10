"""Route geometry for display."""

from collections.abc import Sequence

from fuel_planner.core.geo import COORDINATE_DECIMALS, simplified_route


def display_coordinates(
    coordinates: Sequence[tuple[float, float]], tolerance_meters: float
) -> list[list[float]]:
    """Return a lighter copy of a (lon, lat) polyline for display, rounded to ~1 m."""
    _, simplified = simplified_route(coordinates, tolerance_meters)
    return [
        [round(longitude, COORDINATE_DECIMALS), round(latitude, COORDINATE_DECIMALS)]
        for longitude, latitude in simplified.coords
    ]
