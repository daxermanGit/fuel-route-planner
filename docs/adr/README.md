# Architecture Decision Records

Decisions are recorded with the [MADR](https://adr.github.io/madr/) minimal template. Records are
numbered sequentially and never rewritten: a changed decision gets a new record that supersedes or
amends the old one.

| ADR | Title | Status |
|---|---|---|
| [0001](0001-django-6-1-and-drf.md) | Django 6.1 and Django REST Framework on Python 3.14 | accepted |
| [0002](0002-geodjango-postgis-in-docker.md) | GeoDjango with PostGIS, run in Docker Compose | accepted |
| [0003](0003-openrouteservice-one-call-and-route-cache.md) | openrouteservice for truck routing, one external call per request, shared route cache | accepted |
| [0004](0004-station-locations-from-census-gazetteer.md) | Locate fuel stations at U.S. Census Gazetteer city points, bundled as CSV | accepted |
| [0005](0005-corridor-search-and-route-mile-in-postgis.md) | Corridor search and route-mile projection in one PostGIS query | accepted |
| [0006](0006-next-cheaper-station-refuelling.md) | "Next cheaper station" refuelling algorithm with partial fills | accepted, amended by 0008 |
| [0007](0007-service-layer-persisted-plans-and-error-contract.md) | Service layer, persisted trip plans and a single JSON error contract | accepted |
| [0008](0008-minimum-saving-per-stop.md) | Drop fuel stops that save less than $5 (amends ADR 0006) | accepted |
| [0009](0009-free-deployment-render-and-neon.md) | Free demo deployment: Render web service + Neon PostgreSQL/PostGIS | accepted |
