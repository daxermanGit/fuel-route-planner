"""Use case: plan a trip. Orchestrates resolution, routing, station search and optimisation.

Business rules live in the domain (`domain/refuelling.py`); this module only wires the steps
together, measures them and persists the result.
"""

import statistics
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field

from fuel_planner.core.geo import simplify_route
from fuel_planner.core.units import meters_to_miles
from fuel_planner.stations.selectors import stations_near_route

from . import presenters
from .config import PlannerConfig
from .domain.refuelling import RefuellingPlan, StationOnRoute, plan_refuelling
from .locations import LocationSource, ensure_different_places, resolve_location
from .models import TripPlan
from .ports import Geocoder, RouteProvider
from .route_cache import get_route


@dataclass
class _Stopwatch:
    started: float = field(default_factory=time.perf_counter)
    timings_ms: dict[str, float] = field(default_factory=dict)

    @contextmanager
    def measure(self, step: str) -> Iterator[None]:
        started = time.perf_counter()
        try:
            yield
        finally:
            self.timings_ms[step] = _elapsed_ms(started)

    def total(self) -> dict[str, float]:
        return {**self.timings_ms, "total": _elapsed_ms(self.started)}


def _elapsed_ms(started: float) -> float:
    return round((time.perf_counter() - started) * 1000, 1)


def plan_trip(
    *,
    start_text: str,
    finish_text: str,
    starting_fuel_gallons: float | None,
    route_provider: RouteProvider,
    geocoder: Geocoder,
    config: PlannerConfig,
    min_saving_per_stop: float | None = None,
) -> TripPlan:
    """Plan the cheapest refuelling for a truck trip and store the result.

    `starting_fuel_gallons=None` means a full tank; `min_saving_per_stop=None` uses the
    configured default. Raises `LocationError`, `NoReachableStationError` or a `RoutingError`;
    the API layer maps them to HTTP responses.
    """
    stopwatch = _Stopwatch()

    with stopwatch.measure("resolve_locations"):
        start = resolve_location(start_text, geocoder)
        finish = resolve_location(finish_text, geocoder)
        ensure_different_places(start, finish)

    with stopwatch.measure("routing"):
        lookup = get_route(
            route_provider, start.coordinate, finish.coordinate, config.route_cache_seconds
        )
    trip_miles = meters_to_miles(lookup.route.distance_meters)

    with stopwatch.measure("station_search"):
        simplified = simplify_route(lookup.route.coordinates, config.route_simplify_meters)
        corridor = stations_near_route(simplified, config.corridor_miles)

    effective_min_saving = (
        config.min_saving_per_stop if min_saving_per_stop is None else min_saving_per_stop
    )
    with stopwatch.measure("optimization"):
        candidates = [
            StationOnRoute(
                station_id=item.station.opis_id,
                route_mile=item.route_fraction * trip_miles,
                price_per_gallon=float(item.station.price_per_gallon),
            )
            for item in corridor
        ]
        plan = plan_refuelling(
            candidates,
            trip_miles,
            config.vehicle,
            starting_fuel_gallons,
            merge_within_miles=config.merge_within_miles,
            min_saving_per_stop=effective_min_saving,
        )

    reference_price = _reference_price(plan, candidates)
    with stopwatch.measure("presentation"):
        body = presenters.trip_result(
            start=start,
            finish=finish,
            route=lookup.route,
            simplified_route=simplified,
            plan=plan,
            corridor=corridor,
            reference_price=reference_price,
            config=config,
            min_saving_per_stop=effective_min_saving,
        )
    body["meta"] = {
        "external_api_calls": {
            "routing": 0 if lookup.from_cache else 1,
            "geocoding": sum(loc.source == LocationSource.GEOCODER for loc in (start, finish)),
        },
        "route_from_cache": lookup.from_cache,
        "candidate_stations": len(corridor),
        "timings_ms": stopwatch.total(),  # excludes saving the plan (one INSERT)
    }
    return TripPlan.objects.create(
        start_query=start_text,
        finish_query=finish_text,
        starting_fuel_gallons=plan.starting_fuel_gallons,
        result=body,
    )


def _reference_price(plan: RefuellingPlan, candidates: list[StationOnRoute]) -> float | None:
    """Price used to value the starting tank: the average paid on this trip, weighted by gallons,
    or the median price along the route when nothing is bought; None without stations."""
    if plan.gallons_purchased > 0:
        return plan.total_cost / plan.gallons_purchased
    if candidates:
        return statistics.median(candidate.price_per_gallon for candidate in candidates)
    return None
