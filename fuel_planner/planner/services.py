"""Use case: plan a trip. Orchestrates resolution, routing, station search and optimisation.

Business rules live in the domain (`domain/refuelling.py`); this module only wires the steps
together, measures them and persists the result.
"""

import statistics
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Self

from django.conf import settings

from fuel_planner.core.units import meters_to_miles
from fuel_planner.stations.selectors import stations_near_route

from . import presenters
from .domain.refuelling import StationOnRoute, Vehicle, plan_refuelling
from .locations import LocationError, LocationSource, resolve_location
from .models import TripPlan
from .ports import Geocoder, RouteProvider
from .route_cache import get_route


class SameLocationError(LocationError):
    """Start and finish resolve to the same point."""


@dataclass(frozen=True)
class PlannerConfig:
    """Tunable parameters of the use case (see `FUEL_PLANNER` in settings)."""

    vehicle: Vehicle
    corridor_miles: float
    merge_within_miles: float
    min_saving_per_stop: float
    route_cache_seconds: int
    display_simplify_meters: float

    @classmethod
    def from_settings(cls) -> Self:
        values = settings.FUEL_PLANNER
        return cls(
            vehicle=Vehicle(
                range_miles=values["VEHICLE_RANGE_MILES"],
                miles_per_gallon=values["VEHICLE_MILES_PER_GALLON"],
            ),
            corridor_miles=values["CORRIDOR_MILES"],
            merge_within_miles=values["MERGE_STATIONS_WITHIN_MILES"],
            min_saving_per_stop=values["MIN_SAVING_PER_STOP_DOLLARS"],
            route_cache_seconds=values["ROUTE_CACHE_SECONDS"],
            display_simplify_meters=values["DISPLAY_SIMPLIFY_METERS"],
        )


@dataclass
class _Stopwatch:
    timings_ms: dict[str, float] = field(default_factory=dict)

    @contextmanager
    def measure(self, step: str) -> Iterator[None]:
        started = time.perf_counter()
        try:
            yield
        finally:
            self.timings_ms[step] = round((time.perf_counter() - started) * 1000, 1)


def plan_trip(
    *,
    start_text: str,
    finish_text: str,
    starting_fuel_gallons: float | None,
    route_provider: RouteProvider,
    geocoder: Geocoder,
    config: PlannerConfig,
) -> TripPlan:
    """Plan the cheapest refuelling for a truck trip and store the result.

    Raises `LocationError`, `NoReachableStationError` or a `RoutingError`; the API layer maps
    them to HTTP responses.
    """
    stopwatch = _Stopwatch()
    started = time.perf_counter()

    with stopwatch.measure("resolve_locations"):
        start = resolve_location(start_text, geocoder)
        finish = resolve_location(finish_text, geocoder)
    if start.coordinate == finish.coordinate:
        raise SameLocationError("Start and finish are the same place.")

    with stopwatch.measure("routing"):
        lookup = get_route(
            route_provider, start.coordinate, finish.coordinate, config.route_cache_seconds
        )
    trip_miles = meters_to_miles(lookup.route.distance_meters)

    with stopwatch.measure("station_search"):
        corridor = stations_near_route(lookup.route.coordinates, config.corridor_miles)
    candidates = [
        StationOnRoute(
            station_id=item.station.opis_id,
            route_mile=item.route_fraction * trip_miles,
            price_per_gallon=float(item.station.price_per_gallon),
        )
        for item in corridor
    ]

    with stopwatch.measure("optimization"):
        plan = plan_refuelling(
            candidates,
            trip_miles,
            config.vehicle,
            starting_fuel_gallons,
            merge_within_miles=config.merge_within_miles,
            min_saving_per_stop=config.min_saving_per_stop,
        )

    reference_price = (
        statistics.median(candidate.price_per_gallon for candidate in candidates)
        if candidates
        else None
    )
    geocoding_calls = sum(
        location.source == LocationSource.GEOCODER for location in (start, finish)
    )
    stopwatch.timings_ms["total"] = round((time.perf_counter() - started) * 1000, 1)

    result = presenters.trip_result(
        start=start,
        finish=finish,
        route=lookup.route,
        plan=plan,
        corridor=corridor,
        reference_price=reference_price,
        config=config,
        meta={
            "external_api_calls": {
                "routing": 0 if lookup.from_cache else 1,
                "geocoding": geocoding_calls,
            },
            "route_from_cache": lookup.from_cache,
            "candidate_stations": len(corridor),
            "timings_ms": stopwatch.timings_ms,
        },
    )
    return TripPlan.objects.create(
        start_query=start_text,
        finish_query=finish_text,
        starting_fuel_gallons=plan.starting_fuel_gallons,
        result=result,
    )
