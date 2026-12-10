---
status: accepted
date: 2026-12-10
---

# Locate fuel stations at U.S. Census Gazetteer city points, bundled as CSV

## Context and Problem Statement

The provided price list (8,151 rows) has no coordinates. 620 rows are Canadian and 678 OPIS ids
appear more than once with the same address and rack but different prices (median spread $0.06,
maximum $0.90). Almost every address is a highway reference such as `I-44, EXIT 283 & US-69`:
only 4 of 6,626 US stations have a street number. How do we place ~6,600 stations on a map without
spending API calls at request time, in a way a reviewer can reproduce without an API key?

## Considered Options

* City internal points from the U.S. Census Gazetteer, geocoder only for the leftovers.
* Geocode every address with openrouteservice/Pelias or Nominatim: 6,626 lookups exceed the free
  quota of 3,000 per day, and highway references geocode poorly.
* Match interstate exits in OpenStreetMap through the Overpass API: covers only the ~53% of
  addresses with an `I-xx, EXIT n` pattern, needs per-exit matching rules, and Overpass answered
  in 34-50 s per query (one 502) in our tests.

## Decision Outcome

Chosen option: "Census Gazetteer city points, geocoder only for the leftovers", because it places
96.9% of the stations (6,419 of 6,626) without any geocoder, using deterministic, unit-tested
matching rules (accents, "St."/"Saint", "Ft."/"Fort", spacing, Census descriptors such as
"city"/"CDP", hyphenated names). The remaining cities were geocoded once with openrouteservice
Pelias, accepting a result only when its state matches (194 stations, 2.9%). 13 stations (0.2%)
stay unresolved and are left out.

Duplicated ids are merged with the **median** price (robust to outliers when we cannot know which
row is current), keeping min/max and the sample count. Canadian rows are dropped because the
assignment is limited to the USA.

`manage.py build_datasets` produces `data/places.csv` (51,215 places: Gazetteer places and county
subdivisions plus the geocoded cities) and `data/stations.csv` (6,613 stations). Both are
committed; `manage.py import_data` loads them with `bulk_create`. The places table will also
resolve "City, ST" request input without an API call (ADR 0003).

### Consequences

* Good, because no API key or network is needed to load data, and requests never geocode stations.
* Good, because each station stores `location_precision`, so better sources (for example OSM
  interstate exits) can replace coordinates later without a schema change.
* Bad, because a city's internal point can be several miles from the actual truck stop, more in
  large cities (estimated at up to ~20 miles, not measured). The corridor search adds a buffer for
  this (ADR 0005) and the README lists it as a limitation.
* Bad, because the median price may differ from the price actually charged on a given day.
* Neutral, `places.csv` adds 2.3 MB to the repository.
