---
status: accepted
date: 2026-12-10
---

# Service layer, persisted trip plans and a single JSON error contract

## Context and Problem Statement

A request touches input validation, location resolution, routing (external), a spatial query,
the optimizer and the response format. The map must be viewable from a URL in the response
without planning the trip again (which would cost another routing call). Errors come from very
different places (bad input, unknown places, impossible trips, provider outages) and clients need
to tell them apart.

## Considered Options

* Thin DRF view + `plan_trip` service function + presenter, plans stored as JSON (`TripPlan`)
* "Fat model" style: logic in model methods/managers (*Two Scoops of Django* default)
* Repository + unit of work + domain events (*Architecture Patterns with Python*)
* Recompute the plan when the map is requested (no persistence)

## Decision Outcome

Chosen option: "thin view + service function + presenter, plans stored as JSON", because it keeps
the flow readable in one function (`fuel_planner/planner/services.py`), keeps business rules in the
pure domain (ADR 0006), and lets tests swap external services through the ports (ADR 0003). The
Django ORM already acts as the repository; a unit of work or events would add ceremony without a
use case in this assignment. Fat models do not fit because the use case spans several models and
an external API.

* `POST /api/v1/plans/` validates input with a DRF serializer, calls `plan_trip`, and returns 201
  with the plan, a `Location` header and a `map_url`.
* `TripPlan` stores the response body (`JSONField`) under a UUID. `GET /api/v1/plans/<id>/` and the
  Leaflet page `/plans/<id>/map/` read it without recomputing anything.
* Every error has the shape `{"error": {"code", "message", "details?"}}`, produced by one DRF
  exception handler (`fuel_planner/planner/api/exceptions.py`):

| Situation | HTTP | `code` |
|---|---|---|
| Invalid body (missing field, fuel outside 0-50 gal) | 400 | `invalid_request` |
| Unexpected server error | 500 | `internal_error` |
| Place not found / outside the contiguous US / same start and finish | 400 | `location_not_found` / `outside_service_area` / `same_location` |
| No road route, or a stretch longer than 500 mi without stations | 422 | `route_not_found` / `no_reachable_station` |
| Provider quota exhausted or API key rejected | 503 | `routing_quota_exceeded` / `routing_not_configured` |
| Provider timeout, 5xx or malformed answer | 502 | `routing_unavailable` |

* The response includes `meta.external_api_calls`, `meta.route_from_cache` and per-step
  `meta.timings_ms`, so the "one call" and "fast" requirements are observable on every request.
* Prices are `Decimal` in the database and converted explicitly to `float` for the optimizer;
  money is rounded half-up to cents only when presenting.

### Consequences

* Good, because views stay a few lines long and the whole use case is tested end to end with a
  fake routing provider and the real PostGIS query (`tests/integration/test_api.py`).
* Good, because the map and GET requests are free (no routing call) and show exactly what the POST
  returned.
* Bad, because stored plans are snapshots: if station data changes, old plans are not updated, and
  the table grows without a retention policy (acceptable for the assessment).
* Bad, because the stored JSON is the v1 response format: changing the API means migrating stored
  rows or keeping a presenter per version. `meta` (calls, timings) describes the creating request,
  also when the plan is read again.
* Bad, because the API is unauthenticated and has no rate limiting; a public deployment would need
  both to protect the routing quota.
