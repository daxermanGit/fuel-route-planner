"""Locations and CSV formats of the bundled datasets in `data/`.

`build_datasets` writes these files once (network needed); `import_data` loads them into the
database offline, so a reviewer never needs an API key to get the data.
"""

import csv
from collections.abc import Iterable, Iterator
from pathlib import Path

from django.conf import settings

from .datasets import LocatedStation, PlaceRecord

DATA_DIR: Path = settings.BASE_DIR / "data"
RAW_DIR = DATA_DIR / "raw"
SOURCE_PRICES_CSV = DATA_DIR / "fuel-prices-for-be-assessment.csv"
PLACES_CSV = DATA_DIR / "places.csv"
STATIONS_CSV = DATA_DIR / "stations.csv"

PLACE_FIELDS = ("state", "name", "name_key", "latitude", "longitude")
STATION_FIELDS = (
    "opis_id", "name", "address", "city", "state", "rack_id", "price_per_gallon",
    "price_per_gallon_min", "price_per_gallon_max", "price_samples", "latitude", "longitude",
    "location_precision",
)  # fmt: skip


def write_places(path: Path, places: Iterable[PlaceRecord]) -> int:
    """Overwrite `path` with the places sorted by state and key; return the row count."""
    rows = sorted(places, key=lambda place: (place.state, place.name_key))
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(PLACE_FIELDS)
        writer.writerows(
            (place.state, place.name, place.name_key, f"{place.latitude:.6f}",
             f"{place.longitude:.6f}")
            for place in rows
        )  # fmt: skip
    return len(rows)


def write_stations(path: Path, located: Iterable[LocatedStation]) -> int:
    """Overwrite `path` with the located stations sorted by OPIS id; return the row count."""
    rows = sorted(located, key=lambda entry: entry.station.opis_id)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(STATION_FIELDS)
        writer.writerows(
            (
                item.station.opis_id, item.station.name, item.station.address, item.station.city,
                item.station.state, item.station.rack_id, item.station.price_per_gallon,
                item.station.price_per_gallon_min, item.station.price_per_gallon_max,
                item.station.price_samples, f"{item.latitude:.6f}", f"{item.longitude:.6f}",
                item.precision,
            )
            for item in rows
        )  # fmt: skip
    return len(rows)


def read_rows(path: Path) -> Iterator[tuple[int, dict[str, str]]]:
    """Yield `(line_number, row)` pairs lazily; the file stays open until the iterator ends."""
    with path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            yield reader.line_num, row
