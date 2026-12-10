# Fuel Route Planner

A Django API that takes a start and a finish location in the USA, routes a truck between them and
returns where to refuel, how much to buy at each stop, the total fuel cost and a map of the trip.
Vehicle: 500-mile range, 10 miles per gallon (50-gallon tank). Prices come from the provided list
of 8,151 truck-stop prices.

* **Cost-optimal refuelling**: buys just enough fuel to reach the next cheaper station, fills up
  only when nothing cheaper is in range, and checks the result against an exact search in tests.
* **One external call** per request in the common case (the route), **zero** for repeated trips.
* **Real distances**: PostGIS measures the corridor around the route in miles, not degrees.

## Quick start

Requirements: Docker with Compose v2.24 or newer, and a free openrouteservice API key
([sign up](https://account.heigit.org/signup)).

```bash
cp .env.example .env        # set ORS_API_KEY=<your key>
docker compose up --build   # migrates, loads the bundled station data, serves on :8000
```

```bash
curl -X POST http://localhost:8000/api/v1/plans/ \
  -H "Content-Type: application/json" \
  -d '{"start": "Dallas, TX", "finish": "Chicago, IL"}'
```

Open the `map_url` from the response in a browser. A Postman collection is in
[docs/postman_collection.json](docs/postman_collection.json); its **Visualize** tab shows any plan
(route, fuel stops, costs, API calls and timings) or error directly in Postman. The Visualize view
is only a presentation aid for the demo video: it renders the JSON the API already returns and is
not part of the API.

* Without `ORS_API_KEY` the server starts (with a `planner.W001` warning in the logs) but every
  plan request answers 503 `routing_not_configured`.
* The bundled station data is loaded only on the first start. To reset the database:
  `docker compose down -v`.
* The server listens on `127.0.0.1:8000` only, because local settings run with `DEBUG=True`.

## API

### `POST /api/v1/plans/`

| Field | Type | Required | Description |
|---|---|---|---|
| `start`, `finish` | string | yes | `"City, ST"`, `"City, State"`, `"lat, lon"` or a street address |
| `starting_fuel_gallons` | number | no | Fuel at departure, 0-50. Default: full tank (50) |
| `min_saving_per_stop` | number | no | Dollars a stop must save to be kept, 0-1000. Default 5; `0` keeps every stop of the cost-minimal plan |

Response `201 Created` (excerpt; full example in
[docs/examples/dallas-chicago-response.json](docs/examples/dallas-chicago-response.json)):

```json
{
  "id": "439696a2-5f2a-4559-aea2-3cf397d055c1",
  "map_url": "http://localhost:8000/plans/439696a2-5f2a-4559-aea2-3cf397d055c1/map/",
  "start": {"query": "Dallas, TX", "label": "Dallas, TX", "latitude": 32.793333, "longitude": -96.766513, "resolved_by": "gazetteer"},
  "finish": {"query": "Chicago, IL", "label": "Chicago, IL", "latitude": 41.837045, "longitude": -87.684939, "resolved_by": "gazetteer"},
  "route": {"distance_miles": 921.9, "duration_hours": 18.1, "geometry": {"type": "LineString", "coordinates": [[-96.76642, 32.79325], "..."]}},
  "fuel_stops": [
    {"sequence": 1, "station_id": 64112, "name": "RAPID ROBERTS #123", "address": "I-44, EXIT 80",
     "city": "Springfield", "state": "MO", "route_mile": 419.1, "distance_from_route_miles": 3.9,
     "price_per_gallon": 2.899, "gallons": 41.91, "cost": 121.49, "location_precision": "city_centroid"},
    {"sequence": 2, "station_id": 2231, "name": "QUIKTRIP #605", "city": "Saint Louis", "state": "MO",
     "route_mile": 627.2, "price_per_gallon": 2.899, "gallons": 0.28, "cost": 0.81, "...": "..."}
  ],
  "summary": {
    "total_fuel_cost": 122.3,
    "minimum_possible_fuel_cost": 122.21,
    "gallons_purchased": 42.19,
    "stop_count": 2,
    "gallons_consumed": 92.19,
    "starting_fuel_gallons": 50.0,
    "ending_fuel_gallons": 0.0,
    "estimated_trip_fuel_cost": 267.25,
    "estimate_reference_price_per_gallon": 2.899
  },
  "assumptions": {"vehicle_range_miles": 500.0, "vehicle_miles_per_gallon": 10.0, "corridor_miles": 10.0, "min_saving_per_stop": 5.0, "...": "..."},
  "meta": {
    "external_api_calls": {"routing": 1, "geocoding": 0},
    "route_from_cache": false,
    "candidate_stations": 189,
    "timings_ms": {"resolve_locations": 14.2, "routing": 264.6, "station_search": 113.0, "optimization": 0.9, "presentation": 0.7, "total": 393.5}
  }
}
```

Repeating the same trip serves the route from the cache: `"routing": 0`, `"route_from_cache": true`.

* `total_fuel_cost` is the money spent on fuel during the trip (the requirement). The truck leaves
  with a full tank by default, so a trip under 500 miles costs $0;
  `estimated_trip_fuel_cost` adds the net use of the starting tank, valued at the average price
  paid on the trip.
* In the example, the second stop buys only 0.28 gallons: Springfield to Chicago is 502.8 miles,
  just over the range, and Saint Louis has the same price, so the plan tops up only what is missing.

### Other endpoints

| Endpoint | Description |
|---|---|
| `GET /api/v1/plans/<id>/` | The stored plan, without recomputing or calling any API |
| `GET /plans/<id>/map/` | Leaflet map: route, start/finish and numbered fuel stops with prices |
| `/admin/` | Stations (map widget per station), places and stored plans; create a user with `docker compose exec web python manage.py createsuperuser` |

### Errors

Every error has the shape `{"error": {"code": "...", "message": "...", "details": ...}}`.

| HTTP | `code` | When |
|---|---|---|
| 400 | `invalid_request` | Missing field, fuel outside 0-50, invalid `min_saving_per_stop` (`details` per field) |
| 400 | `location_not_found`, `outside_service_area`, `same_location` | Unknown place, outside the contiguous US (e.g. `Anchorage, AK`, `Toronto, ON`), start = finish |
| 404 | `not_found` | Unknown plan id |
| 422 | `route_not_found`, `no_reachable_station` | No road route, or a stretch longer than 500 miles without stations (`details` has the gap) |
| 502 | `routing_unavailable` | openrouteservice timed out or failed |
| 503 | `routing_quota_exceeded`, `routing_not_configured` | Free quota used up, or missing/invalid API key |
| 500 | `internal_error` | Unexpected error (details only in the server log) |

## How it works

```
"Dallas, TX" â”€â”€â–º 1. resolve locally (Census Gazetteer table)  â”€â”  0 calls; addresses: 1 geocoder call
"Chicago, IL" â”€â–º                                               â”‚
                 2. route: openrouteservice driving-hgv â—„â”€â”€â”€â”€â”€â”€â”˜  1 call, cached 24 h
                 3. PostGIS: stations within 10 mi of the route + their mile along it (1 query)
                 4. optimizer (pure Python): cheapest purchases, then drop stops saving < $5
                 5. store the plan (UUID) and return JSON + map_url
```

1. **Locations.** `"lat, lon"` is parsed directly; `"City, ST"` and `"City, State"` are looked up
   in a bundled table of 51,215 US places (U.S. Census Gazetteer). Neither needs a call. Other
   text goes to the openrouteservice geocoder. Locations outside the contiguous US are rejected (the price list has no stations
   elsewhere).
2. **Route.** One call to openrouteservice (`driving-hgv` profile, truck restrictions). Routes are
   cached in the database for 24 hours.
3. **Stations near the route.** One PostGIS query: `ST_DWithin` on a `geography` column keeps
   stations within 10 miles (metres on the spheroid, GiST index), and `ST_LineLocatePoint` gives
   each station's position along the route.
4. **Optimizer.** At each station: if a cheaper station is reachable, buy just enough to get there;
   else if the destination is reachable, buy just enough to finish; else fill up. This greedy rule
   is optimal for the model (path case of the gas station problem). Of stations closer than
   1 route mile, only the cheapest is considered. A second step removes stops that save less
   than `min_saving_per_stop` dollars; the cost minimum is still reported.
5. **Persistence.** The response is stored, so `GET` and the map never recompute or call the API.

### Station data

The price list has no coordinates and almost every address is a highway reference
(`I-44, EXIT 283 & US-69`). `manage.py build_datasets` (run once, output committed):

* drops 620 Canadian rows and merges 678 duplicated ids, using the **median** price;
* places 6,419 of 6,626 US stations at their city's Census Gazetteer point (accent, "St."/"Saint",
  "Ft."/"Fort", spacing and "city"/"CDP" variants handled), geocodes 194 more once, and leaves 13
  unresolved;
* writes `data/stations.csv` (6,613 stations) and `data/places.csv`, which `manage.py import_data`
  loads in a few seconds without network access. The container does this on first start.

## Performance

Measured on 2026-12-10 with the development server (Docker Desktop on Windows, `DEBUG=True`),
server-side `meta.timings_ms.total`:

| Trip | Distance | Stations in corridor | First request | Repeated (cached route) |
|---|---|---|---|---|
| Portland, OR -> Salt Lake City, UT | 764 mi | 83 | 355 ms | 23 ms |
| Denver, CO -> Atlanta, GA | 1,396 mi | 210 | 205 ms | 59 ms |
| Phoenix, AZ -> Boston, MA | 2,661 mi | 460 | 404 ms | 137 ms |

The openrouteservice call is 150-260 ms of the first request; the PostGIS query 15-135 ms; the
optimizer under 15 ms. Persistent database connections (`CONN_MAX_AGE`) saved ~10 ms per request. Building the route line from WKB and thinning it before reprojection cut
geometry preparation for a 15,844-point route from ~120 ms to ~11 ms.

## Assumptions and limitations

* **Station positions are city-level**, not exact truck-stop coordinates (the CSV has none). A
  station can be several miles from its city point; the 10-mile corridor absorbs part of this, and
  each stop reports `location_precision` and `distance_from_route_miles`.
* **Detours are not added to fuel use**: a stop 4 miles off the route costs about 8 extra miles in
  reality. There is no safety reserve: a planned leg can be exactly 500 miles.
* **Prices** are the median of the provided rows for each station; real prices change daily.
* **Contiguous US only**; raw coordinates are checked against a bounding box, which also contains
  small parts of Canada and Mexico.
* **Stop consolidation is a heuristic** on top of the cost minimum: each removed stop costs less
  than `min_saving_per_stop`, but the plan with the fewest stops in that budget is not guaranteed
  (the Dallas-Chicago example keeps a 0.28-gallon stop because no single station can replace it).
* Free openrouteservice plan: 2,000 routes per day, 40 per minute. No authentication or rate
  limiting on this API.
* The demo deployment uses free plans (sleeps when idle, 0.1 CPU); it is not sized for real traffic.

## Deployment (free)

[render.yaml](render.yaml) deploys the production image on Render's free plan with a free Neon
PostgreSQL/PostGIS database (no credit card on either; see
[ADR 0009](docs/adr/0009-free-deployment-render-and-neon.md)).

1. Create a Neon project (region AWS us-east-1) and copy the **direct** connection string
   (`postgresql://...neon.tech/neondb?sslmode=require`).
2. In Render: *New > Blueprint*, select this repository, and fill in `DATABASE_URL` and
   `ORS_API_KEY` when asked. `DJANGO_SECRET_KEY` is generated.
3. The first start migrates and loads the station data (~1.5 min on the free plan), then serves
   on `https://<service>.onrender.com`.

The free plan sleeps after 15 idle minutes (the next request waits ~1 min) and has 0.1 CPU, so
new routes take ~2 s instead of ~0.4 s locally. The production image can be tried locally with
`docker build -t fuel-prod .` and `DJANGO_SETTINGS_MODULE=config.settings.production`.

## Running the tests

```bash
docker compose run --rm web pytest      # 1,338 test cases, ~10 s
docker compose run --rm web ruff check . && docker compose run --rm web ruff format --check .
```

GitHub Actions ([.github/workflows/ci.yml](.github/workflows/ci.yml)) runs the same lint, Django checks,
migration check and tests on every push, inside the same Docker image and PostGIS database.

Tests use the same PostGIS database engine and never call external APIs (in-memory fakes and an
`httpx` mock transport). They include hand-computed optimizer cases, a cross-check of the
optimizer against an exact search on 400 random instances (at 1 and 10 mpg, without the 1-mile
merge; merged plans are checked separately for feasibility), corridor geometry
tests (east-west distances at latitude 47, the corridor boundary, points behind the start), and
end-to-end API tests for every error code.

## Project structure

```
config/settings/            base, local, test, production
fuel_planner/
  core/                     units, coordinate systems, route simplification
  stations/                 FuelStation and Place models, data commands, PostGIS selectors
  planner/
    domain/                 pure Python: refuelling optimizer, geographic value objects
    ports.py, ors.py        routing/geocoding interfaces and the openrouteservice adapter
    locations.py            input resolution
    route_cache.py          shared route cache
    services.py             plan_trip use case
    presenters.py           JSON response
    api/                    DRF serializer, views, error handler
    templates/              Leaflet map
data/                       source CSV and the generated stations/places CSVs
docs/adr/                   architecture decision records
tests/unit, tests/integration
```

## Key design decisions

Each decision has a short record in [docs/adr](docs/adr/README.md):

| | Decision |
|---|---|
| [0001](docs/adr/0001-django-6-1-and-drf.md) | Django 6.1 + DRF on Python 3.14 |
| [0002](docs/adr/0002-geodjango-postgis-in-docker.md) | GeoDjango + PostGIS in Docker Compose |
| [0003](docs/adr/0003-openrouteservice-one-call-and-route-cache.md) | openrouteservice, local place resolution, one call per request, route cache |
| [0004](docs/adr/0004-station-locations-from-census-gazetteer.md) | Station coordinates from the Census Gazetteer, bundled as CSV |
| [0005](docs/adr/0005-corridor-search-and-route-mile-in-postgis.md) | Corridor search and route position in one PostGIS query |
| [0006](docs/adr/0006-next-cheaper-station-refuelling.md) | "Next cheaper station" optimizer with partial fills |
| [0007](docs/adr/0007-service-layer-persisted-plans-and-error-contract.md) | Service layer, stored plans, JSON error contract |
| [0008](docs/adr/0008-minimum-saving-per-stop.md) | Drop stops that save less than $5 |
| [0009](docs/adr/0009-free-deployment-render-and-neon.md) | Free deployment on Render + Neon |

## Data sources and attribution

* Fuel prices: provided with the assessment (`data/fuel-prices-for-be-assessment.csv`).
* Place coordinates: U.S. Census Bureau, 2025 Gazetteer Files (U.S. government work).
* Routing and geocoding: [openrouteservice](https://openrouteservice.org/) by HeiGIT, based on
  OpenStreetMap data.
* Map tiles and data: Â© [OpenStreetMap](https://www.openstreetmap.org/copyright) contributors,
  available under the [Open Database License](https://opendatacommons.org/licenses/odbl/).
* Map library: [Leaflet](https://leafletjs.com/) 1.9.4.

## License

[MIT](LICENSE)
