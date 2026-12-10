"""Turn the user's start/finish text into coordinates, avoiding API calls whenever possible.

Accepted inputs, tried in this order:

1. Coordinates, "lat, lon" (no API call).
2. "City, ST" or "City, State" with an optional ", USA" suffix, looked up in the bundled
   Census Gazetteer table (no API call).
3. Anything else is sent to the geocoder (one API call).
"""

import re
from dataclasses import dataclass
from enum import StrEnum

from fuel_planner.core.geo import COORDINATE_DECIMALS
from fuel_planner.stations.normalization import CANADIAN_REGION_CODES, normalize_state
from fuel_planner.stations.selectors import find_place

from .domain.geo import Coordinate
from .ports import Geocoder

# Fuel prices only cover the contiguous United States (48 states + DC).
_STATES_WITHOUT_STATIONS = frozenset({"AK", "HI"})
# Bounding box of the contiguous US. It is a coarse check for raw coordinates: it also contains
# slivers of Canada and Mexico, which the routing and station search then handle.
_CONTIGUOUS_US_LATITUDE = (24.3, 49.5)
_CONTIGUOUS_US_LONGITUDE = (-125.0, -66.8)

_COORDINATES = re.compile(r"^\s*(?P<lat>[-+]?\d+(?:\.\d+)?)\s*,\s*(?P<lon>[-+]?\d+(?:\.\d+)?)\s*$")
_USA_SUFFIX = re.compile(r",\s*(usa|us|united states)\s*$", flags=re.IGNORECASE)


class LocationSource(StrEnum):
    """Where a resolved location's coordinates came from."""

    COORDINATES = "coordinates"
    GAZETTEER = "gazetteer"
    GEOCODER = "geocoder"


@dataclass(frozen=True)
class ResolvedLocation:
    """A user-supplied location and where its coordinates came from."""

    query: str
    label: str
    coordinate: Coordinate
    source: LocationSource


class LocationError(Exception):
    """Base class: the start or finish text cannot be used for planning."""


class LocationNotFoundError(LocationError):
    """The text does not match any known place."""


class LocationOutsideServiceAreaError(LocationError):
    """The location is not in the contiguous United States."""


class SameLocationError(LocationError):
    """Start and finish resolve to the same point."""


def resolve_location(text: str, geocoder: Geocoder) -> ResolvedLocation:
    """Resolve free text to a location in the contiguous US, or raise a LocationError."""
    query = text.strip()
    if not query:
        raise LocationNotFoundError("Location must not be empty.")
    return _from_coordinates(query) or _from_gazetteer(query) or _from_geocoder(query, geocoder)


def _from_coordinates(query: str) -> ResolvedLocation | None:
    match = _COORDINATES.match(query)
    if match is None:
        return None
    try:
        coordinate = Coordinate(latitude=float(match["lat"]), longitude=float(match["lon"]))
    except ValueError as error:
        raise LocationNotFoundError(f"Invalid coordinates: {query!r}.") from error
    if not _inside_contiguous_us(coordinate):
        raise _outside_service_area(query)
    label = f"{coordinate.latitude:.5f}, {coordinate.longitude:.5f}"
    return ResolvedLocation(query, label, coordinate, LocationSource.COORDINATES)


def _from_gazetteer(query: str) -> ResolvedLocation | None:
    city, separator, state_text = _USA_SUFFIX.sub("", query).rpartition(",")
    if separator and state_text.strip().upper() in CANADIAN_REGION_CODES:
        raise _outside_service_area(query)
    state = normalize_state(state_text) if separator else None
    if not city.strip() or state is None:
        return None
    _ensure_state_has_stations(state, query)
    place = find_place(city.strip(), state)
    if place is None:
        return None
    coordinate = Coordinate(latitude=place.latitude, longitude=place.longitude)
    return ResolvedLocation(query, f"{place.name}, {state}", coordinate, LocationSource.GAZETTEER)


def _from_geocoder(query: str, geocoder: Geocoder) -> ResolvedLocation:
    result = geocoder.geocode(query)
    if result is None:
        raise LocationNotFoundError(f"Could not find {query!r} in the United States.")
    if result.country_code != "USA" or not _inside_contiguous_us(result.coordinate):
        raise _outside_service_area(query)
    return ResolvedLocation(query, result.label, result.coordinate, LocationSource.GEOCODER)


def _ensure_state_has_stations(state: str, query: str) -> None:
    if state in _STATES_WITHOUT_STATIONS:
        raise _outside_service_area(query)


def _outside_service_area(query: str) -> LocationOutsideServiceAreaError:
    return LocationOutsideServiceAreaError(
        f"{query} is outside the contiguous United States, where fuel prices are available."
    )


def _inside_contiguous_us(coordinate: Coordinate) -> bool:
    south, north = _CONTIGUOUS_US_LATITUDE
    west, east = _CONTIGUOUS_US_LONGITUDE
    return south <= coordinate.latitude <= north and west <= coordinate.longitude <= east


def ensure_different_places(start: ResolvedLocation, finish: ResolvedLocation) -> None:
    """Raise SameLocationError when both ends are within ~1 m of each other."""
    if _rounded(start.coordinate) == _rounded(finish.coordinate):
        raise SameLocationError("Start and finish are the same place.")


def _rounded(coordinate: Coordinate) -> tuple[float, float]:
    return (
        round(coordinate.latitude, COORDINATE_DECIMALS),
        round(coordinate.longitude, COORDINATE_DECIMALS),
    )
