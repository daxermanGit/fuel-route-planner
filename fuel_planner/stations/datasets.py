"""Pure functions that turn the raw source files into clean station and place records.

Nothing here touches the database or the network, so the rules are unit-tested directly.
"""

import csv
import statistics
from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from decimal import Decimal
from typing import Literal

from .normalization import (
    US_STATE_CODES,
    city_key_candidates,
    place_key,
    strip_census_descriptor,
)

PRICE_QUANTUM = Decimal("0.000001")

# Values of `models.LocationPrecision`, repeated here to keep this module free of Django.
PrecisionValue = Literal["city_centroid", "city_geocoded"]


@dataclass(frozen=True)
class StationRecord:
    """One fuel station after merging duplicated rows of the source CSV."""

    opis_id: int
    name: str
    address: str
    city: str
    state: str
    rack_id: int
    price_per_gallon: Decimal  # median of the source rows
    price_per_gallon_min: Decimal
    price_per_gallon_max: Decimal
    price_samples: int


@dataclass(frozen=True)
class PlaceRecord:
    """A named place with representative coordinates.

    Coordinates are the Census Gazetteer internal point, or a geocoder result for the few cities
    the Gazetteer does not list.
    """

    state: str
    name: str
    name_key: str
    latitude: float
    longitude: float
    land_area_square_meters: int = 0


@dataclass(frozen=True)
class LocatedStation:
    """A station with the coordinates and the precision of the source that placed it."""

    station: StationRecord
    latitude: float
    longitude: float
    precision: PrecisionValue


def aggregate_station_rows(rows: Iterable[Mapping[str, str]]) -> list[StationRecord]:
    """Keep US rows and merge rows that share an OPIS id.

    Duplicated ids always share address and rack, but list different prices (median spread
    $0.06) and sometimes slightly different names. We do not know which row is current, so the
    price is the median of the samples (robust to outliers) and the most common name wins.
    """
    rows_by_id: dict[int, list[Mapping[str, str]]] = defaultdict(list)
    for row in rows:
        if row["State"].strip().upper() in US_STATE_CODES:
            rows_by_id[int(row["OPIS Truckstop ID"])].append(row)

    return [_merge_duplicates(opis_id, group) for opis_id, group in sorted(rows_by_id.items())]


def _merge_duplicates(opis_id: int, rows: list[Mapping[str, str]]) -> StationRecord:
    prices = [Decimal(row["Retail Price"].strip()) for row in rows]
    first = rows[0]
    return StationRecord(
        opis_id=opis_id,
        name=_most_common(row["Truckstop Name"] for row in rows),
        address=" ".join(first["Address"].split()),
        city=first["City"].strip(),
        state=first["State"].strip().upper(),
        rack_id=int(first["Rack ID"]),
        price_per_gallon=statistics.median(prices).quantize(PRICE_QUANTUM),
        price_per_gallon_min=min(prices).quantize(PRICE_QUANTUM),
        price_per_gallon_max=max(prices).quantize(PRICE_QUANTUM),
        price_samples=len(prices),
    )


def _most_common(values: Iterable[str]) -> str:
    """Return the most frequent value; ties go to the first one seen."""
    return Counter(value.strip() for value in values).most_common(1)[0][0]


def parse_gazetteer(lines: Iterable[str]) -> list[PlaceRecord]:
    """Parse a pipe-delimited Census Gazetteer file (2025 layout) into US place records."""
    reader = csv.DictReader(lines, delimiter="|")
    reader.fieldnames = [name.strip() for name in reader.fieldnames or []]
    records: list[PlaceRecord] = []
    for row in reader:
        state = row["USPS"].strip()
        if state not in US_STATE_CODES:
            continue
        name = strip_census_descriptor(row["NAME"])
        records.append(
            PlaceRecord(
                state=state,
                name=name,
                name_key=place_key(name),
                latitude=float(row["INTPTLAT"]),
                longitude=float(row["INTPTLONG"].strip()),
                land_area_square_meters=int(row["ALAND"] or 0),
            )
        )
    return records


def hyphenated_aliases(records: Iterable[PlaceRecord]) -> list[PlaceRecord]:
    """Return weaker aliases for hyphenated names: "Nashville-Davidson" -> "Nashville".

    Pass them to `build_place_index` after the exact records so an exact name always wins.
    """
    aliases = []
    for record in records:
        if "-" in record.name:
            first_part = record.name.split("-", 1)[0].strip()
            aliases.append(
                PlaceRecord(
                    state=record.state,
                    name=first_part,
                    name_key=place_key(first_part),
                    latitude=record.latitude,
                    longitude=record.longitude,
                    land_area_square_meters=record.land_area_square_meters,
                )
            )
    return aliases


def build_place_index(*sources: Iterable[PlaceRecord]) -> dict[tuple[str, str], PlaceRecord]:
    """Index places by (state, name_key). Earlier sources win; inside one, the largest area wins."""
    index: dict[tuple[str, str], PlaceRecord] = {}
    for source in sources:
        best_in_source: dict[tuple[str, str], PlaceRecord] = {}
        for record in source:
            lookup = (record.state, record.name_key)
            current = best_in_source.get(lookup)
            if current is None or record.land_area_square_meters > current.land_area_square_meters:
                best_in_source[lookup] = record
        for lookup, record in best_in_source.items():
            index.setdefault(lookup, record)
    return index


def find_place(
    city: str, state: str, index: Mapping[tuple[str, str], PlaceRecord]
) -> PlaceRecord | None:
    """Return the indexed place for a city name from the price CSV, trying name variants."""
    for key in city_key_candidates(city):
        place = index.get((state, key))
        if place is not None:
            return place
    return None


def locate_stations(
    stations: Iterable[StationRecord],
    index: Mapping[tuple[str, str], PlaceRecord],
    precision: PrecisionValue,
) -> tuple[list[LocatedStation], list[StationRecord]]:
    """Split stations into those whose city is in the index (with coordinates) and the rest."""
    located: list[LocatedStation] = []
    missing: list[StationRecord] = []
    for station in stations:
        place = find_place(station.city, station.state, index)
        if place is None:
            missing.append(station)
        else:
            located.append(LocatedStation(station, place.latitude, place.longitude, precision))
    return located, missing
