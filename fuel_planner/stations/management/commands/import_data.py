"""Load the bundled `data/places.csv` and `data/stations.csv` into the database (offline)."""

from collections.abc import Callable
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

from django.contrib.gis.geos import Point
from django.core.management.base import BaseCommand, CommandError, CommandParser
from django.db import transaction

from fuel_planner.core.geo import WGS84_SRID
from fuel_planner.stations import files
from fuel_planner.stations.models import FuelStation, LocationPrecision, Place
from fuel_planner.stations.normalization import US_STATE_CODES

BATCH_SIZE = 2000


class Command(BaseCommand):
    help = "Replace places and fuel stations with the contents of the bundled CSV files."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument(
            "--if-empty",
            action="store_true",
            help="Do nothing when stations are already loaded (used by the container entrypoint).",
        )
        parser.add_argument("--places", type=Path, default=files.PLACES_CSV)
        parser.add_argument("--stations", type=Path, default=files.STATIONS_CSV)

    def handle(self, *args: Any, **options: Any) -> None:
        if options["if_empty"] and FuelStation.objects.exists():
            self.stdout.write("Stations already loaded; skipping import.")
            return

        places = _load(options["places"], _place_from_row)
        stations = _load(options["stations"], _station_from_row)
        with transaction.atomic():
            Place.objects.all().delete()
            FuelStation.objects.all().delete()
            Place.objects.bulk_create(places, batch_size=BATCH_SIZE)
            FuelStation.objects.bulk_create(stations, batch_size=BATCH_SIZE)

        self.stdout.write(
            self.style.SUCCESS(f"Imported {len(places)} places and {len(stations)} stations.")
        )


def _load[T](path: Path, build: Callable[[dict[str, str]], T]) -> list[T]:
    """Build one object per CSV row, reporting the file and line of the first bad row."""
    if not path.exists():
        raise CommandError(f"{path} not found. Run `manage.py build_datasets` to create it.")
    objects = []
    for line_number, row in files.read_rows(path):
        try:
            objects.append(build(row))
        except (KeyError, ValueError, InvalidOperation) as error:
            raise CommandError(f"{path.name}:{line_number}: invalid row ({error!r}).") from error
    return objects


def _place_from_row(row: dict[str, str]) -> Place:
    return Place(
        state=_us_state(row["state"]),
        name=row["name"],
        name_key=row["name_key"],
        latitude=float(row["latitude"]),
        longitude=float(row["longitude"]),
    )


def _station_from_row(row: dict[str, str]) -> FuelStation:
    precision = row["location_precision"]
    if precision not in LocationPrecision.values:
        raise ValueError(f"unknown location_precision {precision!r}")
    return FuelStation(
        opis_id=int(row["opis_id"]),
        name=row["name"],
        address=row["address"],
        city=row["city"],
        state=_us_state(row["state"]),
        rack_id=int(row["rack_id"]),
        price_per_gallon=Decimal(row["price_per_gallon"]),
        price_per_gallon_min=Decimal(row["price_per_gallon_min"]),
        price_per_gallon_max=Decimal(row["price_per_gallon_max"]),
        price_samples=int(row["price_samples"]),
        location=Point(float(row["longitude"]), float(row["latitude"]), srid=WGS84_SRID),
        location_precision=precision,
    )


def _us_state(value: str) -> str:
    if value not in US_STATE_CODES:
        raise ValueError(f"{value!r} is not a US state code")
    return value
