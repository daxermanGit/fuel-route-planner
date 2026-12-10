---
status: accepted
date: 2026-12-10
---

# GeoDjango with PostGIS, run in Docker Compose

## Context and Problem Statement

For every request we must find the fuel stations near a route of thousands of points and know at
which mile of the route each one sits. Distances must be real distances (miles), not degrees of
latitude/longitude, whose east-west length shrinks with latitude. The project is developed on
Windows, where GDAL/GEOS (required by GeoDjango) are hard to install, and it must be easy for a
reviewer to run.

## Considered Options

* GeoDjango + PostGIS (`ST_DWithin`, `ST_LineLocatePoint`, GiST index), everything in Docker Compose
* In-memory spatial index (Shapely `STRtree` + pyproj) with SQLite, no Docker required
* scipy KD-tree on raw coordinates (common in other solutions)

## Decision Outcome

Chosen option: "GeoDjango + PostGIS in Docker Compose", because the two spatial operations we need
are well-tested database functions (`ST_DWithin` on a `geography` column measures metres on the
spheroid; `ST_LineLocatePoint` on a metre-based projection gives the position along the route, see
ADR 0005), the station table gets a GiST index, data can be refreshed without restarting workers,
and the reviewer starts everything with one command. Images: `python:3.14-slim-trixie` (GDAL 3.10, GEOS 3.13, PROJ 9.6) and
`postgis/postgis:18-3.6`.

PostGIS 3.6 is the newest version documented by Django 6.1. Upstream has stopped refreshing the
`18-3.6` tag in favour of `18-3.7`; moving to 3.7 only requires changing the image tag once Django
confirms support.

### Consequences

* Good, because corridor distances are computed in metres, avoiding the degree-based errors of
  approaches that treat latitude/longitude as a flat plane.
* Good, because development and tests use the same database engine (*Two Scoops of Django*).
* Bad, because it requires Docker; running without Docker needs a local GDAL install, and even
  pure unit tests run inside the container because settings load `django.contrib.gis`.
* Bad, because each request sends the route geometry to the database (expected to be small next to
  the routing API call; measured timings are in the README).
* Neutral, on Windows the bind-mounted source folder is slower than a native Linux filesystem;
  database data lives in a named volume to avoid permission and speed issues.
