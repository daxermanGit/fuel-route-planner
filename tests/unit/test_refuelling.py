"""Refuelling optimizer: hand-computed cases plus a cross-check against an exact search."""

import math
import random

import pytest

from fuel_planner.planner.domain.refuelling import (
    NoReachableStationError,
    RefuellingPlan,
    StationOnRoute,
    Vehicle,
    plan_refuelling,
)

TRUCK = Vehicle(range_miles=500, miles_per_gallon=10)  # 50-gallon tank
FUEL_TOLERANCE_GALLONS = 1e-9


def station(station_id: int, route_mile: float, price: float) -> StationOnRoute:
    return StationOnRoute(station_id=station_id, route_mile=route_mile, price_per_gallon=price)


def purchases_of(plan: RefuellingPlan) -> list[tuple[int, float]]:
    return [(p.station.station_id, pytest.approx(p.gallons)) for p in plan.purchases]


def assert_plan_is_drivable(plan: RefuellingPlan) -> None:
    """Simulate the trip: the tank never runs dry and never overflows."""
    vehicle = plan.vehicle
    fuel, position = plan.starting_fuel_gallons, 0.0
    for purchase in plan.purchases:
        fuel -= (purchase.station.route_mile - position) / vehicle.miles_per_gallon
        position = purchase.station.route_mile
        assert fuel >= -FUEL_TOLERANCE_GALLONS, f"runs dry before mile {position}"
        fuel += purchase.gallons
        assert fuel <= vehicle.tank_gallons + FUEL_TOLERANCE_GALLONS, f"overfills at {position}"
    fuel -= (plan.trip_miles - position) / vehicle.miles_per_gallon
    assert fuel >= -FUEL_TOLERANCE_GALLONS, "runs dry before the destination"


# --- Hand-computed cases ------------------------------------------------------------------


def test_trip_within_starting_fuel_needs_no_purchase():
    plan = plan_refuelling([station(1, 100, 2.0)], trip_miles=300, vehicle=TRUCK)

    assert plan.purchases == ()
    assert plan.total_cost == 0
    assert plan.gallons_consumed == pytest.approx(30)
    assert plan.ending_fuel_gallons == pytest.approx(20)


def test_buys_only_enough_to_reach_the_next_cheaper_station():
    stations = [station(1, 0, 3.00), station(2, 100, 2.00)]

    plan = plan_refuelling(stations, trip_miles=400, vehicle=TRUCK, starting_fuel_gallons=0)

    # 10 gal at $3 to reach the $2 station, then 30 gal there to finish: $30 + $60.
    assert purchases_of(plan) == [(1, 10), (2, 30)]
    assert plan.total_cost == pytest.approx(90)
    assert plan.ending_fuel_gallons == pytest.approx(0)


def test_fills_up_when_no_cheaper_station_is_in_range():
    stations = [station(1, 0, 2.00), station(2, 450, 3.00)]

    plan = plan_refuelling(stations, trip_miles=900, vehicle=TRUCK, starting_fuel_gallons=0)

    # 50 gal at $2 (full tank), arrive with 5 gal, buy 40 gal at $3 to finish: $100 + $120.
    assert purchases_of(plan) == [(1, 50), (2, 40)]
    assert plan.total_cost == pytest.approx(220)


def test_skips_the_cheapest_reachable_station_when_a_nearer_cheaper_one_exists():
    # Counterexample to "drive to the cheapest station in range": with 10 gal left at P ($3.00),
    # Q ($2.50) is 50 mi ahead and R ($2.00) 450 mi ahead. Buy nothing at P.
    stations = [station(1, 0, 3.00), station(2, 50, 2.50), station(3, 450, 2.00)]

    plan = plan_refuelling(stations, trip_miles=900, vehicle=TRUCK, starting_fuel_gallons=10)

    assert purchases_of(plan) == [(2, 35), (3, 45)]
    assert plan.total_cost == pytest.approx(35 * 2.50 + 45 * 2.00)


def test_carries_cheap_fuel_past_a_more_expensive_station():
    # Counterexample to "buy only for the next leg": fill at $2, top up at $3 only what is missing.
    stations = [station(1, 0, 2.00), station(2, 300, 3.00), station(3, 500, 4.00)]

    plan = plan_refuelling(stations, trip_miles=700, vehicle=TRUCK, starting_fuel_gallons=0)

    assert purchases_of(plan) == [(1, 50), (2, 20)]
    assert plan.total_cost == pytest.approx(160)


def test_never_buys_more_than_needed_to_finish():
    # Full tank (500 mi): arrive at mile 400 with 100 mi left, need 300 more -> 20 gal, not 40.
    plan = plan_refuelling([station(1, 400, 1.00)], trip_miles=700, vehicle=TRUCK)

    assert purchases_of(plan) == [(1, 20)]
    assert plan.ending_fuel_gallons == pytest.approx(0)


def test_ignores_stations_at_or_beyond_the_destination():
    stations = [station(1, 300, 2.0), station(2, 600, 0.5), station(3, 900, 0.5)]

    plan = plan_refuelling(stations, trip_miles=600, vehicle=TRUCK)

    assert purchases_of(plan) == [(1, 10)]


def test_uses_the_cheapest_station_when_several_share_a_mile():
    stations = [station(1, 300, 4.0), station(2, 300, 3.0)]

    plan = plan_refuelling(stations, trip_miles=600, vehicle=TRUCK)

    assert purchases_of(plan) == [(2, 10)]


NEIGHBOURS = [station(1, 0, 3.00), station(2, 0.5, 2.99)]


def test_without_merging_a_slightly_cheaper_neighbour_creates_a_tiny_stop():
    plan = plan_refuelling(NEIGHBOURS, trip_miles=300, vehicle=TRUCK, starting_fuel_gallons=0)

    assert purchases_of(plan) == [(1, 0.05), (2, 29.95)]


def test_merging_keeps_only_the_cheapest_of_nearby_stations():
    plan = plan_refuelling(
        NEIGHBOURS, trip_miles=300, vehicle=TRUCK, starting_fuel_gallons=0, merge_within_miles=1.0
    )

    assert purchases_of(plan) == [(2, 30)]
    assert plan.purchases[0].station.route_mile == 0


def test_estimated_trip_cost_values_the_net_use_of_the_starting_tank():
    plan = plan_refuelling([station(1, 400, 2.0)], trip_miles=700, vehicle=TRUCK)

    # Bought 20 gal at $2 = $40; the starting 50 gal were all burned, valued at $3.
    assert plan.estimated_trip_cost(reference_price_per_gallon=3.0) == pytest.approx(40 + 150)


def test_reports_the_gap_when_the_next_station_is_out_of_range():
    stations = [station(1, 0, 3.0), station(2, 600, 3.0)]

    with pytest.raises(NoReachableStationError) as error:
        plan_refuelling(stations, trip_miles=700, vehicle=TRUCK, starting_fuel_gallons=0)

    assert (error.value.from_mile, error.value.to_mile) == (0, 600)


def test_reports_the_gap_when_starting_fuel_cannot_reach_the_first_station():
    with pytest.raises(NoReachableStationError) as error:
        plan_refuelling([station(1, 150, 3.0)], 400, TRUCK, starting_fuel_gallons=10)

    assert (error.value.from_mile, error.value.to_mile) == (0, 150)


def test_reports_the_gap_to_the_destination():
    with pytest.raises(NoReachableStationError) as error:
        plan_refuelling([station(1, 100, 3.0)], trip_miles=700, vehicle=TRUCK)

    assert (error.value.from_mile, error.value.to_mile) == (100, 700)


@pytest.mark.parametrize("starting_fuel", [-1, 50.5])
def test_rejects_starting_fuel_outside_the_tank(starting_fuel):
    with pytest.raises(ValueError, match="starting fuel"):
        plan_refuelling([], trip_miles=10, vehicle=TRUCK, starting_fuel_gallons=starting_fuel)


@pytest.mark.parametrize("trip_miles", [-1, math.nan, math.inf])
def test_rejects_invalid_trip_length(trip_miles):
    with pytest.raises(ValueError, match="trip_miles"):
        plan_refuelling([], trip_miles=trip_miles, vehicle=TRUCK)


@pytest.mark.parametrize(
    ("route_mile", "price"), [(math.nan, 3.0), (10, 0), (10, -1), (10, math.nan)]
)
def test_station_rejects_invalid_values(route_mile, price):
    with pytest.raises(ValueError, match="Invalid station"):
        station(1, route_mile, price)


def test_vehicle_rejects_non_positive_values():
    with pytest.raises(ValueError, match="positive"):
        Vehicle(range_miles=0, miles_per_gallon=10)


# --- Cross-check against an exact search -------------------------------------------------


def _exact_minimum_cost(
    stations: list[StationOnRoute], trip_miles: int, tank_miles: int, starting_fuel_miles: int
) -> float:
    """Exact optimum by trying every integer fuel level at every station.

    Fuel is measured in miles of range (integers). The constraints are prefix sums of the
    purchases (an interval matrix, totally unimodular), so with integer data an optimal plan with
    integer purchases exists and this search finds the true minimum.
    """
    usable = sorted((s for s in stations if s.route_mile < trip_miles), key=lambda s: s.route_mile)
    best = {starting_fuel_miles: 0.0}  # fuel on hand -> cheapest cost so far
    position = 0
    for stop in usable:
        best = _drive(best, stop.route_mile - position)
        position = stop.route_mile
        price_per_mile = stop.price_per_gallon
        best = {
            level: min(
                cost + (level - fuel) * price_per_mile
                for fuel, cost in best.items()
                if fuel <= level
            )
            for level in range(tank_miles + 1)
            if any(fuel <= level for fuel in best)
        }
    best = _drive(best, trip_miles - position)
    return min(best.values(), default=math.inf)


def _drive(best: dict[int, float], distance: int) -> dict[int, float]:
    return {fuel - distance: cost for fuel, cost in best.items() if fuel >= distance}


def _random_instance(seed: int) -> tuple[list[StationOnRoute], int, int, int]:
    rng = random.Random(seed)
    tank_miles = rng.randint(4, 12)
    trip_miles = rng.randint(1, 40)
    stations = [
        station(index, rng.randint(0, trip_miles), rng.randint(1, 9))
        for index in range(rng.randint(2, 14))
    ]
    return stations, trip_miles, tank_miles, rng.randint(0, tank_miles)


@pytest.mark.parametrize("seed", range(400))
@pytest.mark.parametrize("miles_per_gallon", [1, 10])
def test_matches_the_exact_optimum_on_random_instances(seed, miles_per_gallon):
    stations, trip_miles, tank_miles, starting_fuel_miles = _random_instance(seed)
    expected = _exact_minimum_cost(stations, trip_miles, tank_miles, starting_fuel_miles)

    # Scale miles by mpg so gallons stay the same integers: prices per gallon are unchanged.
    scaled = [
        station(s.station_id, s.route_mile * miles_per_gallon, s.price_per_gallon) for s in stations
    ]
    vehicle = Vehicle(range_miles=tank_miles * miles_per_gallon, miles_per_gallon=miles_per_gallon)
    arguments = (scaled, trip_miles * miles_per_gallon, vehicle, starting_fuel_miles)

    if math.isinf(expected):
        with pytest.raises(NoReachableStationError):
            plan_refuelling(*arguments)
    else:
        plan = plan_refuelling(*arguments)
        assert plan.total_cost == pytest.approx(expected)
        assert_plan_is_drivable(plan)


def test_random_instances_are_mostly_feasible():
    feasible = sum(
        not math.isinf(_exact_minimum_cost(*_random_instance(seed))) for seed in range(400)
    )

    assert feasible >= 200


# --- Dropping low-value stops ------------------------------------------------------------

# A full tank passes A (.80) at mile 20: the exact optimum tops up 2 gal there (saving .20
# versus buying everything at B), so it makes two stops.
LOW_VALUE_STOP = [station(1, 20, 2.80), station(2, 400, 2.90)]


def test_exact_optimum_keeps_a_stop_that_saves_cents():
    plan = plan_refuelling(LOW_VALUE_STOP, trip_miles=800, vehicle=TRUCK)

    assert purchases_of(plan) == [(1, 2), (2, 28)]
    assert plan.total_cost == pytest.approx(86.80)
    assert plan.minimum_possible_cost == pytest.approx(86.80)


def test_drops_a_stop_that_saves_less_than_the_minimum_saving():
    plan = plan_refuelling(LOW_VALUE_STOP, trip_miles=800, vehicle=TRUCK, min_saving_per_stop=1.0)

    assert purchases_of(plan) == [(2, 30)]
    assert plan.total_cost == pytest.approx(87.00)
    assert plan.minimum_possible_cost == pytest.approx(86.80)


def test_keeps_a_stop_that_saves_more_than_the_minimum_saving():
    plan = plan_refuelling(LOW_VALUE_STOP, trip_miles=800, vehicle=TRUCK, min_saving_per_stop=0.1)

    assert len(plan.purchases) == 2


def test_never_drops_a_stop_needed_to_finish():
    plan = plan_refuelling(
        [station(1, 400, 3.0)], trip_miles=700, vehicle=TRUCK, min_saving_per_stop=1000
    )

    assert purchases_of(plan) == [(1, 20)]


def test_rejects_a_negative_minimum_saving():
    with pytest.raises(ValueError, match="min_saving_per_stop"):
        plan_refuelling([], trip_miles=10, vehicle=TRUCK, min_saving_per_stop=-1)


@pytest.mark.parametrize("seed", range(200))
def test_dropping_stops_respects_the_cost_bound_on_random_instances(seed):
    stations, trip_miles, tank_miles, starting_fuel = _random_instance(seed)
    vehicle = Vehicle(range_miles=tank_miles, miles_per_gallon=1)
    if math.isinf(_exact_minimum_cost(stations, trip_miles, tank_miles, starting_fuel)):
        return
    cheapest = plan_refuelling(stations, trip_miles, vehicle, starting_fuel)

    plan = plan_refuelling(stations, trip_miles, vehicle, starting_fuel, min_saving_per_stop=3)

    removed = len(cheapest.purchases) - len(plan.purchases)
    assert removed >= 0
    assert plan.total_cost <= cheapest.total_cost + 3 * removed + 1e-9
    assert plan.minimum_possible_cost == pytest.approx(cheapest.total_cost)
    assert_plan_is_drivable(plan)


def test_station_next_to_the_start_counts_as_the_start_when_merging():
    stations = [station(1, 0.4, 3.0)]

    plan = plan_refuelling(
        stations, trip_miles=300, vehicle=TRUCK, starting_fuel_gallons=0, merge_within_miles=1.0
    )

    assert purchases_of(plan) == [(1, 30)]


def test_merging_falls_back_when_the_shifted_position_breaks_a_stretch():
    # B (cheapest of the A/B group) is at 100.8, but the merged stop sits at A's mile 100: from
    # there the truck could not reach C at 600.5. The plan must still succeed.
    stations = [station(1, 100, 4.0), station(2, 100.8, 3.0), station(3, 600.5, 3.5)]

    plan = plan_refuelling(stations, trip_miles=700, vehicle=TRUCK, merge_within_miles=1.0)

    assert_plan_is_drivable(plan)
    assert [p.station.station_id for p in plan.purchases][-1] == 3


@pytest.mark.parametrize("seed", range(200))
def test_merging_never_makes_a_feasible_trip_fail(seed):
    stations, trip_miles, tank_miles, starting_fuel = _random_instance(seed)
    if math.isinf(_exact_minimum_cost(stations, trip_miles, tank_miles, starting_fuel)):
        return
    vehicle = Vehicle(range_miles=tank_miles, miles_per_gallon=1)

    plan = plan_refuelling(stations, trip_miles, vehicle, starting_fuel, merge_within_miles=1.0)

    assert_plan_is_drivable(plan)


def test_merged_station_keeps_its_own_position_and_falls_back_when_out_of_reach():
    # B is the cheapest of the group but sits at mile 500.3, beyond a full tank: keeping it at
    # its real position makes the merged plan impossible, so A (499.5) must be used.
    stations = [station(1, 499.5, 4.0), station(2, 500.3, 3.0)]

    plan = plan_refuelling(stations, trip_miles=900, vehicle=TRUCK, merge_within_miles=1.0)

    assert plan.purchases[0].station.station_id == 1
    assert_plan_is_drivable(plan)
