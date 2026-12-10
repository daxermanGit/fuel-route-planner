---
status: accepted (amended by ADR 0008)
date: 2026-12-10
---

# "Next cheaper station" refuelling algorithm with partial fills

## Context and Problem Statement

Given the stations along the route (each with a route mile and a price), a 500-mile range and
10 mpg, choose where to refuel and how much to buy so that the money spent on fuel is minimal.
"Optimal mostly means cost effective" in the assignment. Published solutions to this assignment
commonly use heuristics that are not cost-minimal: "drive to the cheapest station in range",
fixed windows ("cheapest station between mile 350 and 480"), always filling up, or buying only for
the next leg, which never carries cheap fuel past an expensive station. We also need to decide
what happens to the fuel already in the tank at departure.

## Considered Options

* Greedy "next cheaper station" rule with partial fills (path case of the gas station problem).
* Exact dynamic programme over discretised fuel levels: also optimal, but slower
  (stations x fuel levels x purchases) and its precision depends on the discretisation step.
* Heuristics (cheapest station in range, fixed window, always fill up): simple but not
  cost-minimal; the tests include counterexamples.

## Decision Outcome

Chosen option: "next cheaper station" greedy, because it is optimal for this model (Khuller,
Malekian and Mestre, "To fill or not to fill: the gas station problem", ACM Transactions on
Algorithms, 2011), runs in O(n log n), handles partial fills and is easy to explain: at each
station, if a strictly cheaper station is within range buy just enough to reach the nearest one;
otherwise buy just enough to finish if the destination is within range; otherwise fill the tank.
Fuel in the tank at departure is equivalent to a free station behind the start, so the result
holds for any starting level. Code: `fuel_planner/planner/domain/refuelling.py`, no Django imports.

Of stations closer than 1 route mile, only the cheapest is kept (at its own position), so the
plan does not stop twice a few hundred yards apart to save fractions of a cent; the plan is
optimal for the kept stations. If dropping the dearer neighbours makes the trip impossible, all
stations are used. With less than 1 mile of fuel at departure, stations within 1 mile of the
start count as being at the start (positions are city-level). ADR 0008 adds a rule, on by
default, that drops stops saving less than a configurable amount ($5).

Departure assumption: the truck starts with a full tank by default (`starting_fuel_gallons` is
configurable from 0 to 50). `total_cost` is the money spent during the trip.
`RefuellingPlan.estimated_trip_cost(reference_price)` adds the net use of the starting tank valued
at a reference price; it differs from `total_cost` by a term independent of where fuel is bought,
so the same plan minimises both.

Evidence: hand-computed tests, including counterexamples to the heuristics above, and a
cross-check against an exact search over integer fuel levels on 400 random instances, at 1 and
10 mpg, that also simulates the trip to verify the tank never runs dry or overflows
(`tests/unit/test_refuelling.py`).

### Consequences

* Good, because the cost is minimal for the model, and the claim is backed by tests.
* Good, because the function is pure and fast, so it is never the bottleneck.
* Bad, because `total_cost` excludes the fuel that was already in the tank (up to 50 gallons);
  the API therefore also reports `estimated_trip_fuel_cost`.
* Bad, because the model assumes stations lie on the route: the detour to the station (reported
  as `distance_from_route_miles`) is not added, and there is no safety reserve, so a planned leg
  can be exactly 500 miles.
* Bad, because it optimises cost only; with strictly cheaper stations close together it may stop
  more often than a "fewest stops" plan of similar cost (mitigated by the 1-mile rule and
  ADR 0008).
* Neutral, an impossible trip (a stretch longer than 500 miles without stations in the corridor)
  raises an error naming the gap, which the API turns into HTTP 422.
