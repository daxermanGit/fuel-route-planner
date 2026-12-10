"""Cost-optimal refuelling along a fixed route (pure Python, no Django).

Model: stations sit on the route at known miles with known positive prices; fuel can be bought in
any amount up to the tank size; cost is linear in gallons. For this model the greedy rule below
is optimal - the path case of the gas station problem (Khuller, Malekian and Mestre, "To fill or
not to fill: the gas station problem", ACM Transactions on Algorithms, 2011):

* At each station, if a strictly cheaper station is reachable on a full tank, buy only enough
  fuel to reach the nearest such station.
* Otherwise, if the destination is within range, buy only enough to reach the destination.
* Otherwise fill the tank (every station within range is at least as expensive).

Fuel already in the tank at departure is equivalent to a free station behind the start, so the
same argument holds with any starting level. `tests/unit/test_refuelling.py` cross-checks the
result against an exact search on random instances.
"""

import math
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, replace

# Absorbs floating-point noise when comparing fuel levels expressed in miles of range.
_TOLERANCE_MILES = 1e-9


@dataclass(frozen=True)
class Vehicle:
    """Fuel characteristics of the truck. Defaults follow the assignment (500 mi, 10 mpg)."""

    range_miles: float = 500.0
    miles_per_gallon: float = 10.0

    def __post_init__(self) -> None:
        if not (_is_positive(self.range_miles) and _is_positive(self.miles_per_gallon)):
            raise ValueError("Vehicle range and fuel economy must be positive.")

    @property
    def tank_gallons(self) -> float:
        """Tank capacity implied by range and economy (50 gallons for the defaults)."""
        return self.range_miles / self.miles_per_gallon


@dataclass(frozen=True)
class StationOnRoute:
    """A candidate station projected onto the route.

    `route_mile` must be measured on the same scale as the `trip_miles` passed to
    `plan_refuelling` (distance from the start along the route).
    """

    station_id: int
    route_mile: float
    price_per_gallon: float

    def __post_init__(self) -> None:
        if not math.isfinite(self.route_mile) or not _is_positive(self.price_per_gallon):
            raise ValueError(f"Invalid station on route: {self}")


@dataclass(frozen=True)
class FuelPurchase:
    """Fuel bought at one station."""

    station: StationOnRoute
    gallons: float

    @property
    def cost(self) -> float:
        """Price of this purchase in dollars."""
        return self.gallons * self.station.price_per_gallon


@dataclass(frozen=True)
class RefuellingPlan:
    """Purchases in route order plus the fuel balance of the whole trip."""

    purchases: tuple[FuelPurchase, ...]
    trip_miles: float
    starting_fuel_gallons: float
    vehicle: Vehicle
    # Cost of the exact cost-minimal plan; differs from `total_cost` only when low-value stops
    # were dropped (see `plan_refuelling(min_saving_per_stop=...)`).
    minimum_possible_cost: float | None = None

    @property
    def gallons_purchased(self) -> float:
        """Total gallons bought during the trip."""
        return math.fsum(purchase.gallons for purchase in self.purchases)

    @property
    def total_cost(self) -> float:
        """Money spent on fuel during the trip (the starting fuel is already paid for)."""
        return math.fsum(purchase.cost for purchase in self.purchases)

    @property
    def gallons_consumed(self) -> float:
        """Fuel burned over the whole trip."""
        return self.trip_miles / self.vehicle.miles_per_gallon

    @property
    def ending_fuel_gallons(self) -> float:
        """Fuel left at the destination (starting + purchased - consumed; 0 after any purchase)."""
        return self.starting_fuel_gallons + self.gallons_purchased - self.gallons_consumed

    def estimated_trip_cost(self, reference_price_per_gallon: float) -> float:
        """Cost of all fuel burned, valuing the net use of the starting tank at a reference price.

        Equals `total_cost` plus a term that does not depend on where we buy, so the plan that
        minimises `total_cost` also minimises this figure.
        """
        net_tank_gallons = self.starting_fuel_gallons - self.ending_fuel_gallons
        return self.total_cost + net_tank_gallons * reference_price_per_gallon


class NoReachableStationError(Exception):
    """A stretch of the route is longer than the vehicle can drive between fuel stops."""

    def __init__(self, from_mile: float, to_mile: float) -> None:
        self.from_mile = from_mile
        self.to_mile = to_mile
        super().__init__(
            f"No fuel station within range between mile {from_mile:.1f} and mile {to_mile:.1f}."
        )


def plan_refuelling(
    stations: Iterable[StationOnRoute],
    trip_miles: float,
    vehicle: Vehicle,
    starting_fuel_gallons: float | None = None,
    merge_within_miles: float = 0.0,
    min_saving_per_stop: float = 0.0,
) -> RefuellingPlan:
    """Return the cheapest set of purchases to drive `trip_miles`.

    `starting_fuel_gallons` defaults to a full tank. Stations closer than `merge_within_miles`
    along the route are treated as one stop at the cheapest of them.

    With `min_saving_per_stop` (dollars) above zero, stops that save less than that amount are
    dropped: the result costs at most `min_saving_per_stop` more per removed stop than the
    cost-minimal plan, whose cost is kept in `minimum_possible_cost`. With 0 the plan is the
    exact minimum.

    Raises `NoReachableStationError` when the trip is impossible and `ValueError` for invalid
    inputs.
    """
    if not math.isfinite(trip_miles) or trip_miles < 0:
        raise ValueError("trip_miles must be a finite, non-negative number.")
    starting_fuel = vehicle.tank_gallons if starting_fuel_gallons is None else starting_fuel_gallons
    if not 0 <= starting_fuel <= vehicle.tank_gallons:
        raise ValueError(f"starting fuel must be between 0 and {vehicle.tank_gallons} gallons.")
    if not math.isfinite(min_saving_per_stop) or min_saving_per_stop < 0:
        raise ValueError("min_saving_per_stop must be a finite, non-negative amount.")

    stations = list(stations)
    stops = _usable_stops(stations, trip_miles, merge_within_miles)
    try:
        cheapest = _cheapest_plan(stops, trip_miles, vehicle, starting_fuel)
    except NoReachableStationError:
        if merge_within_miles == 0:
            raise
        # Merging shifts positions by up to `merge_within_miles`, which can break a stretch
        # that is just within range; plan on the unmerged stations instead.
        stops = _usable_stops(stations, trip_miles, merge_within_miles=0.0)
        cheapest = _cheapest_plan(stops, trip_miles, vehicle, starting_fuel)
    if min_saving_per_stop == 0:
        return cheapest
    return _drop_low_value_stops(cheapest, stops, min_saving_per_stop)


def _cheapest_plan(
    stops: Sequence[StationOnRoute], trip_miles: float, vehicle: Vehicle, starting_fuel: float
) -> RefuellingPlan:
    """Apply the greedy rule to stops already filtered and ordered by `_usable_stops`."""
    starting_fuel_miles = starting_fuel * vehicle.miles_per_gallon
    _ensure_trip_is_possible(stops, trip_miles, vehicle.range_miles, starting_fuel_miles)

    purchases = []
    next_cheaper = _index_of_next_cheaper(stops)
    fuel_miles, position = starting_fuel_miles, 0.0
    for stop, cheaper_index in zip(stops, next_cheaper, strict=True):
        fuel_miles -= stop.route_mile - position
        position = stop.route_mile
        cheaper_mile = None if cheaper_index is None else stops[cheaper_index].route_mile
        needed_miles = _fuel_needed_at(position, cheaper_mile, trip_miles, vehicle.range_miles)
        if needed_miles - fuel_miles > _TOLERANCE_MILES:
            gallons = (needed_miles - fuel_miles) / vehicle.miles_per_gallon
            purchases.append(FuelPurchase(station=stop, gallons=gallons))
            fuel_miles = needed_miles

    plan = RefuellingPlan(tuple(purchases), trip_miles, starting_fuel, vehicle)
    return replace(plan, minimum_possible_cost=plan.total_cost)


def _drop_low_value_stops(
    cheapest: RefuellingPlan, stops: Sequence[StationOnRoute], min_saving_per_stop: float
) -> RefuellingPlan:
    """Remove stops one at a time while each removal costs less than `min_saving_per_stop`.

    Removing a stop also excludes the unused stations between its neighbouring stops, otherwise
    the re-plan would often just pick the station next door. Each round keeps the removal with the
    smallest extra cost per stop saved. Excluded stations are never re-added, so the loop ends
    after at most as many rounds as the cheapest plan has stops.
    """
    current, excluded_ids = cheapest, frozenset[int]()
    while current.purchases:
        best: tuple[float, RefuellingPlan, frozenset[int]] | None = None
        for index in range(len(current.purchases)):
            trial_excluded = excluded_ids | _stations_skipped_by_removing(
                index, current.purchases, stops, current.trip_miles
            )
            remaining = [stop for stop in stops if stop.station_id not in trial_excluded]
            try:
                trial = _cheapest_plan(
                    remaining, current.trip_miles, current.vehicle, current.starting_fuel_gallons
                )
            except NoReachableStationError:
                continue
            stops_saved = len(current.purchases) - len(trial.purchases)
            if stops_saved <= 0:
                continue
            extra_cost_per_stop = (trial.total_cost - current.total_cost) / stops_saved
            if extra_cost_per_stop < min_saving_per_stop and (
                best is None or extra_cost_per_stop < best[0]
            ):
                best = (extra_cost_per_stop, trial, trial_excluded)
        if best is None:
            break
        _, current, excluded_ids = best
    return replace(current, minimum_possible_cost=cheapest.total_cost)


def _stations_skipped_by_removing(
    index: int,
    purchases: Sequence[FuelPurchase],
    stops: Sequence[StationOnRoute],
    trip_miles: float,
) -> frozenset[int]:
    """Ids of the removed stop and of every station strictly between its neighbouring stops."""
    previous_mile = purchases[index - 1].station.route_mile if index > 0 else -math.inf
    next_mile = (
        purchases[index + 1].station.route_mile if index + 1 < len(purchases) else trip_miles
    )
    used = {purchase.station.station_id for purchase in purchases}
    skipped = {
        stop.station_id
        for stop in stops
        if previous_mile < stop.route_mile < next_mile and stop.station_id not in used
    }
    return frozenset(skipped | {purchases[index].station.station_id})


def _usable_stops(
    stations: Iterable[StationOnRoute], trip_miles: float, merge_within_miles: float
) -> list[StationOnRoute]:
    """Stations before the destination in route order, nearby ones merged.

    A merged group keeps the identity and price of its cheapest station and the route mile of its
    first one (positions shift by at most `merge_within_miles`; `plan_refuelling` falls back to
    unmerged stations if that shift makes the trip impossible). Stations within that distance of
    the start count as being at the start, so a truck leaving with an empty tank can refuel there.
    """
    ordered = sorted(
        (
            replace(s, route_mile=0.0) if s.route_mile <= merge_within_miles else s
            for s in stations
            if 0 <= s.route_mile < trip_miles
        ),
        key=lambda s: (s.route_mile, s.price_per_gallon, s.station_id),
    )
    stops: list[StationOnRoute] = []
    for station in ordered:
        group = stops[-1] if stops else None
        if group is not None and station.route_mile - group.route_mile <= merge_within_miles:
            if station.price_per_gallon < group.price_per_gallon:
                stops[-1] = replace(station, route_mile=group.route_mile)
        else:
            stops.append(station)
    return stops


def _ensure_trip_is_possible(
    stops: Sequence[StationOnRoute],
    trip_miles: float,
    range_miles: float,
    starting_fuel_miles: float,
) -> None:
    """Raise `NoReachableStationError` for the first stretch the vehicle cannot cover."""
    reach = starting_fuel_miles
    last_stop_mile = 0.0
    for stop in stops:
        if stop.route_mile > reach + _TOLERANCE_MILES:
            raise NoReachableStationError(last_stop_mile, stop.route_mile)
        reach = max(reach, stop.route_mile + range_miles)
        last_stop_mile = stop.route_mile
    if trip_miles > reach + _TOLERANCE_MILES:
        raise NoReachableStationError(last_stop_mile, trip_miles)


def _index_of_next_cheaper(stops: Sequence[StationOnRoute]) -> list[int | None]:
    """For each stop, the index of the nearest later stop with a strictly lower price (O(n))."""
    result: list[int | None] = [None] * len(stops)
    pending: list[int] = []  # indices still waiting for a cheaper successor; prices non-decreasing
    for index, stop in enumerate(stops):
        while pending and stops[pending[-1]].price_per_gallon > stop.price_per_gallon:
            result[pending.pop()] = index
        pending.append(index)
    return result


def _fuel_needed_at(
    here_mile: float, cheaper_mile: float | None, trip_miles: float, range_miles: float
) -> float:
    """Miles of range the tank should hold when leaving `here_mile` (the greedy rule)."""
    if cheaper_mile is not None and cheaper_mile - here_mile <= range_miles + _TOLERANCE_MILES:
        return cheaper_mile - here_mile
    if trip_miles - here_mile <= range_miles + _TOLERANCE_MILES:
        return trip_miles - here_mile
    return range_miles


def _is_positive(value: float) -> bool:
    return math.isfinite(value) and value > 0
