"""Tunable parameters of the trip planning use case."""

from dataclasses import dataclass
from typing import Self

from django.conf import settings

from .domain.refuelling import Vehicle


@dataclass(frozen=True)
class PlannerConfig:
    """Parameters read from `settings.FUEL_PLANNER`."""

    vehicle: Vehicle
    corridor_miles: float
    merge_within_miles: float
    min_saving_per_stop: float
    route_cache_seconds: int
    display_simplify_meters: float

    @classmethod
    def from_settings(cls) -> Self:
        """Build the config from `settings.FUEL_PLANNER`."""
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
