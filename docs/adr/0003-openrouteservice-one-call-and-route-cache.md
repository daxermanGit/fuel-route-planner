---
status: accepted
date: 2026-12-10
---

# openrouteservice for truck routing, one external call per request, shared route cache

## Context and Problem Statement

The assignment asks for a free map/routing API, called as little as possible ("one call is
ideal, two or three acceptable"), and for fast responses. Start and finish are given as text, so
they must become coordinates before routing; geocoding both ends and then routing would take
three calls. In November 2026 HeiGIT retired `api.openrouteservice.org` (now 410 Gone) in favour
of `api.heigit.org`, so most tutorials and older client libraries no longer work.

## Considered Options

Routing provider:

* openrouteservice (HeiGIT), `driving-hgv` profile
* Public OSRM demo server: no key, but its usage policy forbids heavy use, it has no truck profile
  and no geocoder
* GraphHopper free plan: similar features, smaller free quota

Input resolution: geocode both ends with the provider (3 calls per request) versus resolving
"City, ST" and coordinates locally first (1 call in the common case).

Route cache: per-process `LocMemCache` (lost on restart, not shared between workers), Redis (an
extra service to run), or Django's `DatabaseCache` (shared, persistent, already available).

## Decision Outcome

Chosen option: "openrouteservice + local resolution + DatabaseCache", because the provider is
free (2,000 directions and 3,000 geocoding requests per day on the Standard plan), has a
heavy-goods-vehicle profile that applies truck restrictions, returns GeoJSON, and offers a
geocoder for inputs we cannot resolve locally. Measured on 2026-12-10 against `api.heigit.org`:
Dallas, TX to Chicago, IL returned 921.9 miles and 5,422 points in 253 ms; one Pelias geocode
took 97 ms.

* "lat, lon" input and "City, ST" / "City, State" input whose city is in the bundled places table
  (51,215 places, ADR 0004) are resolved locally: no call. Other text (for example a street
  address, or a city missing from the table) costs one geocoder call per location. Alaska and
  Hawaii are rejected because the price list has no stations there. The common case therefore
  makes one external call: the route.
* Routes are cached for 24 hours in `DatabaseCache` (max 500 entries), keyed by start/finish
  rounded to ~1 m, so a repeated trip makes no call. If the cache fails, routing still works.
  Tests use an in-memory cache.
* The adapter (`fuel_planner/planner/ors.py`) calls the HTTP API directly with `httpx` (one
  pooled client per process), with `instructions=false` and `geometry_simplify=true` to keep the
  payload small. Provider errors become our own exceptions: route not found (ORS codes 2004,
  2009, 2010), quota exceeded (429, or 403 "Quota exceeded"), misconfigured key (401, or 403
  "Access to this API has been disallowed", verified with an invalid key), unavailable
  (timeouts, 5xx, malformed payloads).

### Consequences

* Good, because the usual request makes one external call and repeated requests make none.
* Good, because callers depend on `RouteProvider`/`Geocoder` protocols, so tests use in-memory
  fakes and never reach the network.
* Bad, because the free quota (40 directions per minute) caps throughput without a paid or
  self-hosted openrouteservice; the cache softens this for repeated trips.
* Bad, because beyond 500 entries Django culls a third of the cache (expired entries first, then by key order, not by recency).
* Bad, because raw coordinates are only checked against the contiguous-US bounding box, which
  also contains slivers of Canada and Mexico.
* Neutral, the database cache needs `createcachetable`, which the container entrypoint runs.
