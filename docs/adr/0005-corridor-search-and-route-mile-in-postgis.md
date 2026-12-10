---
status: accepted
date: 2026-12-10
---

# Corridor search and route-mile projection in one PostGIS query

## Context and Problem Statement

For each trip we need the stations close enough to the route to be usable, and for each one the
mile along the route where it would be reached (the input of the refuelling algorithm, ADR 0006).
Stations are placed at city points that can be several miles from the actual truck stop
(ADR 0004). The route from openrouteservice has thousands of points (5,422 for Dallas-Chicago).
Common pitfalls in other solutions: measuring distances in degrees (a degree of longitude is
~62 miles in south Texas but ~47 at the Canadian border), sampling the route every N miles
(stations misplaced by up to N/2), or very wide search radii that accept unreachable stations.

## Considered Options

* One PostGIS query: `ST_DWithin` and `ST_Distance` on the `geography` column, plus
  `ST_LineLocatePoint` on the route projected to EPSG:5070 (NAD83 / Conus Albers, metres).
* Same query with `ST_LineLocatePoint` on geography (PostGIS 3.4+), no projection: more exact
  but slower (measured below).
* PostGIS only for the corridor filter, positions computed in Python by projecting each station
  on the full polyline: exact on the full-resolution line, but a nearest-segment search per
  station (189 x 5,422 segments) written and tested by hand.
* In-memory index (Shapely `STRtree` or scipy KD-tree): no database round trip, but another
  dependency and a copy of the station table in every worker (ADR 0002).

## Decision Outcome

Chosen option: "one PostGIS query with EPSG:5070 line locating", because it gives real-mile
corridor distances and sub-2-mile positions in a single, fast query
(`fuel_planner/stations/selectors.py`, `stations_near_route`):

1. The route is simplified once per request (`core.geo.simplify_route`): built from WKB, thinned in
   degrees with half the tolerance, projected to EPSG:5070 and simplified with a 100 m tolerance
   (maximum deviation ~150 m). The same simplified line is returned to clients for drawing.
2. `location__dwithin=(route, D(mi=10))` on the `geography` column keeps stations within
   10 miles, measured in metres on the spheroid.
3. `LineLocatePoint` returns each station's fraction (0-1) along the projected route. It does not
   accept geography, so the column is cast to geometry and transformed to EPSG:5070 in the query.
   Stations behind the start or beyond the finish get fraction 0 or 1.
4. `Distance` on geography returns the station's distance from the route in metres.

The service multiplies the fraction by the road distance reported by openrouteservice to obtain
the route mile, so stations and trip length share one scale.

Measurements for Dallas-Chicago (5,422 points, 6,613 stations, 189 in the corridor):

| Variant | Query time (warm) | Max / mean position difference vs geodesic on the full line |
|---|---|---|
| Chosen: 5070 locating, 100 m simplification | 66-67 ms | 1.26 mi / 0.34 mi |
| Geography locating, 50 m simplification | ~200 ms | 0.16 mi |
| Geography locating, full line | ~1,400 ms | reference |

The ORS road distance and the geodesic length of the returned line agree within 0.01%, the 100 m
simplification shortens the line by 0.24%, and the projected length differs from the geodesic
length by 0.11%. The 10-mile corridor (`FUEL_PLANNER["CORRIDOR_MILES"]`) is a compromise between
absorbing city-point errors and rejecting stations that need long detours.

### Consequences

* Good, because corridor distances are real miles in every direction (tests cover a north-south
  route, an east-west offset at latitude 47, the corridor boundary, points behind the start and
  beyond the finish, and a wiggly 4,001-point route).
* Good, because it is a single query: 67 ms warm in isolation on the example route; 50-250 ms
  per request on the development server depending on route length (README, Performance).
* Bad, because positions along the route can be off by about a mile; with no fuel reserve
  (ADR 0006) a planned leg close to 500 miles may be slightly longer in reality.
* Bad, because the route geometry travels to the database with every request (about 48 KB of SQL
  for Dallas-Chicago after simplification), and for long diagonal routes the bounding-box index
  prefilter selects many rows, so the exact distance check dominates the cost.
* Neutral, EPSG:5070 is only suitable for the contiguous US, which input validation enforces.
