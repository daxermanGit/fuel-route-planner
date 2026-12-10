"""Build the JSON body of a trip plan (units: miles, gallons, US dollars)."""

from collections.abc import Sequence
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from fuel_planner.core.geo import SimplifiedRoute
from fuel_planner.core.units import SECONDS_PER_HOUR, meters_to_miles
from fuel_planner.stations.selectors import CorridorStation

from .config import PlannerConfig
from .domain.geo import Route
from .domain.refuelling import FuelPurchase, RefuellingPlan
from .locations import ResolvedLocation

_CENT = Decimal("0.01")


def money(amount: float) -> float:
    """Round a dollar amount to cents (half up) for display."""
    return float(Decimal(str(amount)).quantize(_CENT, rounding=ROUND_HALF_UP))


def quantity(value: float, decimals: int = 2) -> float:
    """Round miles or gallons for display; normalizes -0.0 to 0.0."""
    return round(value, decimals) + 0.0


def trip_result(
    *,
    start: ResolvedLocation,
    finish: ResolvedLocation,
    route: Route,
    simplified_route: SimplifiedRoute,
    plan: RefuellingPlan,
    corridor: Sequence[CorridorStation],
    reference_price: float | None,
    config: PlannerConfig,
    min_saving_per_stop: float,
) -> dict[str, Any]:
    """Assemble the response body stored with the TripPlan (the caller adds `meta`)."""
    trip_miles = meters_to_miles(route.distance_meters)
    stations_by_id = {item.station.opis_id: item for item in corridor}
    minimum_cost = (
        plan.total_cost if plan.minimum_possible_cost is None else plan.minimum_possible_cost
    )
    estimated_cost = (
        None if reference_price is None else money(plan.estimated_trip_cost(reference_price))
    )
    return {
        "start": _location(start),
        "finish": _location(finish),
        "route": {
            "distance_miles": quantity(trip_miles, 1),
            "duration_hours": quantity(route.duration_seconds / SECONDS_PER_HOUR, 1),
            "geometry": {
                "type": "LineString",
                "coordinates": simplified_route.display_coordinates(),
            },
        },
        "fuel_stops": [
            _fuel_stop(index, purchase, stations_by_id[purchase.station.station_id], trip_miles)
            for index, purchase in enumerate(plan.purchases, start=1)
        ],
        "summary": {
            "total_fuel_cost": money(plan.total_cost),
            "minimum_possible_fuel_cost": money(minimum_cost),
            "gallons_purchased": quantity(plan.gallons_purchased),
            "stop_count": len(plan.purchases),
            "gallons_consumed": quantity(plan.gallons_consumed),
            "starting_fuel_gallons": quantity(plan.starting_fuel_gallons),
            "ending_fuel_gallons": quantity(plan.ending_fuel_gallons),
            "estimated_trip_fuel_cost": estimated_cost,
            "estimate_reference_price_per_gallon": (
                None if reference_price is None else round(reference_price, 3)
            ),
        },
        "assumptions": {
            "vehicle_range_miles": config.vehicle.range_miles,
            "vehicle_miles_per_gallon": config.vehicle.miles_per_gallon,
            "tank_gallons": config.vehicle.tank_gallons,
            "corridor_miles": config.corridor_miles,
            "min_saving_per_stop": min_saving_per_stop,
            "total_fuel_cost": "Money spent on fuel bought during the trip.",
            "minimum_possible_fuel_cost": (
                "Exact cost minimum. total_fuel_cost exceeds it by at most min_saving_per_stop "
                "for each stop avoided."
            ),
            "estimated_trip_fuel_cost": (
                "total_fuel_cost plus the net use of the starting tank, valued at the average "
                "price paid on this trip (or the median price along the route if nothing is "
                "bought)."
            ),
            "station_prices": "Median of the provided price rows for each station.",
            "station_positions": "City-level coordinates; see location_precision per stop.",
        },
    }


def _location(location: ResolvedLocation) -> dict[str, Any]:
    return {
        "query": location.query,
        "label": location.label,
        "latitude": location.coordinate.latitude,
        "longitude": location.coordinate.longitude,
        "resolved_by": location.source.value,
    }


def _fuel_stop(
    sequence: int, purchase: FuelPurchase, corridor_station: CorridorStation, trip_miles: float
) -> dict[str, Any]:
    station = corridor_station.station
    return {
        "sequence": sequence,
        "station_id": station.opis_id,
        "name": station.name,
        "address": station.address,
        "city": station.city,
        "state": station.state,
        "latitude": station.location.y,
        "longitude": station.location.x,
        "location_precision": station.location_precision,
        # The station's own position (the optimizer may have merged it with a neighbour).
        "route_mile": quantity(corridor_station.route_fraction * trip_miles, 1),
        "distance_from_route_miles": quantity(
            meters_to_miles(corridor_station.distance_from_route_meters), 1
        ),
        "price_per_gallon": float(station.price_per_gallon),
        "gallons": quantity(purchase.gallons),
        "cost": money(purchase.cost),
    }
