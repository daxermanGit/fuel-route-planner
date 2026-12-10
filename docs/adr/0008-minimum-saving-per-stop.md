---
status: accepted
date: 2026-12-10
---

# Drop fuel stops that save less than $5 (amends ADR 0006)

## Context and Problem Statement

The cost minimum from ADR 0006 is mathematically right but sometimes impractical. On real
routes it produced plans such as Los Angeles to New York with 14 stops, several buying 2-3 gallons
to save a few cents, and Dallas to Chicago with a 1.55-gallon top-up that saved about $0.09. A
driver loses far more than that in time per stop, and a reviewer reading the plan sees noise.
The assignment says "optimal mostly means cost effective", which leaves room for this trade-off.

## Considered Options

* Keep the cost minimum only.
* Exact optimisation of "cost + fixed cost per stop": feasible with a dynamic programme over
  stations and arrival fuel states (Khuller et al. 2011; each stop either fills up or buys just
  enough to reach a later stop, so about O(n k^2) with k stations within range), but not built
  and tested within the one-day budget.
* Start from the cost minimum and remove low-value stops with a local search, bounded by a
  configurable minimum saving per stop.

## Decision Outcome

Chosen option: "bounded local search", because it keeps the cost minimum as the reference and
gives a clear, testable guarantee: each removed stop increases the total by less than
`min_saving_per_stop` dollars (default **$5**, `FUEL_PLANNER["MIN_SAVING_PER_STOP_DOLLARS"]`).
Each round tries two kinds of move: remove one stop (also excluding the unused stations between
its neighbours, so the re-plan does not simply pick the station next door), and remove two
consecutive stops so a single station in between can replace them. It applies the move with the
smallest extra cost per stop saved and stops when no move is cheap enough.

The API returns both `summary.total_fuel_cost` (the plan) and
`summary.minimum_possible_fuel_cost` (the cost minimum of ADR 0006), and clients can send
`"min_saving_per_stop": 0` to keep every stop of that minimum.

Measured on 2026-12-10 (full starting tank unless noted):

| Trip | Cost minimum (ADR 0006) | With $5 rule |
|---|---|---|
| Dallas, TX -> Chicago, IL | 4 stops, $122.21 | 2 stops, $122.30 |
| Los Angeles, CA -> New York, NY | 14 stops, $676.84 | 5 stops, $683.81 |
| Seattle, WA -> Miami, FL (empty tank) | 21 stops, $1,030.46 | 9 stops, $1,035.18 |

### Consequences

* Good, because plans have fewer, larger stops for a few dollars more, and the cost difference is
  visible in every response.
* Good, because the bound is enforced by tests on 200 random instances.
* Bad, because the local search is not guaranteed to find the plan with the fewest stops within
  the budget; it is a heuristic on top of the cost minimum. Dallas-Chicago keeps a 0.28-gallon
  stop because no single station can replace the last two stops.
* Neutral, `total_fuel_cost` is no longer always the minimum by default; ADR 0006 still
  describes the optimal algorithm, used as the starting point.
