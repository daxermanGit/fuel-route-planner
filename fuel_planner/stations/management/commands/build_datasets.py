"""Rebuild `data/places.csv` and `data/stations.csv` from the raw sources.

Run once by the maintainer (network access needed); the output is committed so that
`import_data` works offline. Steps:

1. Download the U.S. Census Gazetteer place and county-subdivision files.
2. Merge duplicated OPIS ids of the price list and drop non-US rows.
3. Place each station at the internal point of its city (Gazetteer).
4. Unless `--skip-geocoding`, geocode the few cities the Gazetteer does not know
   (openrouteservice Pelias), accepting a result only when its state matches.
"""

import time
import zipfile
from pathlib import Path
from typing import Any

import httpx
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError, CommandParser

from fuel_planner.planner.ors import build_client
from fuel_planner.planner.ports import (
    Geocoder,
    RouteNotFoundError,
    RoutingConfigurationError,
    RoutingQuotaExceededError,
    RoutingUnavailableError,
)
from fuel_planner.stations import files
from fuel_planner.stations.datasets import (
    PlaceRecord,
    StationRecord,
    aggregate_station_rows,
    build_place_index,
    hyphenated_aliases,
    locate_stations,
    parse_gazetteer,
)
from fuel_planner.stations.models import LocationPrecision
from fuel_planner.stations.normalization import place_key

GAZETTEER_URL = (
    "https://www2.census.gov/geo/docs/maps-data/data/gazetteer/{year}_Gazetteer/"
    "{year}_Gaz_{layer}_national.zip"
)
DOWNLOAD_TIMEOUT_SECONDS = 120
GEOCODER_PAUSE_SECONDS = 0.7  # stays under the free plan's 100 requests/minute


class Command(BaseCommand):
    help = "Rebuild data/places.csv and data/stations.csv from the raw sources (needs network)."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--gazetteer-year", default="2025")
        parser.add_argument(
            "--skip-geocoding",
            action="store_true",
            help="Do not call openrouteservice for cities missing from the Gazetteer.",
        )

    def handle(self, *args: Any, **options: Any) -> None:
        geocode = not options["skip_geocoding"]
        if geocode and not settings.ORS_API_KEY:
            raise CommandError("ORS_API_KEY is not set; set it or pass --skip-geocoding.")

        year = options["gazetteer_year"]
        places = parse_gazetteer(self._read_gazetteer(year, "place"))
        subdivisions = parse_gazetteer(self._read_gazetteer(year, "cousubs"))
        index = build_place_index(
            places, subdivisions, hyphenated_aliases(places), hyphenated_aliases(subdivisions)
        )

        source_rows = (row for _, row in files.read_rows(files.SOURCE_PRICES_CSV))
        stations = aggregate_station_rows(source_rows)
        located, missing = locate_stations(stations, index, LocationPrecision.CITY_CENTROID)
        self.stdout.write(
            f"{len(stations)} US stations: {len(located)} located by the Gazetteer, "
            f"{len(missing)} missing."
        )

        if missing and geocode:
            with build_client() as client:
                geocoded_places = self._geocode_cities(_cities_of(missing), client)
            geocoded, missing = locate_stations(
                missing, build_place_index(geocoded_places), LocationPrecision.CITY_GEOCODED
            )
            located += geocoded
            for place in geocoded_places:
                index.setdefault((place.state, place.name_key), place)
            self.stdout.write(f"{len(geocoded)} stations located by the geocoder.")

        if missing:
            self.stdout.write("Unresolved cities: " + "; ".join(sorted(_cities_of(missing))))
        place_count = files.write_places(files.PLACES_CSV, index.values())
        station_count = files.write_stations(files.STATIONS_CSV, located)
        self.stdout.write(
            self.style.SUCCESS(
                f"Wrote {place_count} places and {station_count} stations "
                f"({len(missing)} stations left without coordinates)."
            )
        )

    def _read_gazetteer(self, year: str, layer: str) -> list[str]:
        archive = self._download_gazetteer(year, layer)
        try:
            with zipfile.ZipFile(archive) as bundle:
                member = next(name for name in bundle.namelist() if name.endswith(".txt"))
                return bundle.read(member).decode("utf-8").splitlines(keepends=True)
        except (zipfile.BadZipFile, StopIteration) as error:
            archive.unlink(missing_ok=True)
            raise CommandError(f"{archive.name} is not a valid Gazetteer archive.") from error

    def _download_gazetteer(self, year: str, layer: str) -> Path:
        """Download the archive into data/raw once; later runs reuse the cached file."""
        archive = files.RAW_DIR / f"{year}_Gaz_{layer}_national.zip"
        if archive.exists():
            return archive
        files.RAW_DIR.mkdir(parents=True, exist_ok=True)
        url = GAZETTEER_URL.format(year=year, layer=layer)
        self.stdout.write(f"Downloading {url}")
        partial = archive.with_suffix(".part")
        try:
            with (
                httpx.stream("GET", url, timeout=DOWNLOAD_TIMEOUT_SECONDS) as response,
                partial.open("wb") as handle,
            ):
                response.raise_for_status()
                for chunk in response.iter_bytes():
                    handle.write(chunk)
        except httpx.HTTPError as error:
            partial.unlink(missing_ok=True)
            raise CommandError(f"Could not download {url}: {error}") from error
        partial.replace(archive)
        return archive

    def _geocode_cities(self, cities: list[str], geocoder: Geocoder) -> list[PlaceRecord]:
        """Geocode "City, ST" strings; keep results whose state matches the requested one."""
        self.stdout.write(f"Geocoding {len(cities)} cities with openrouteservice...")
        places = []
        for city_and_state in cities:
            city, state = city_and_state.rsplit(", ", 1)
            try:
                result = geocoder.geocode_city(city_and_state)
            except (RoutingConfigurationError, RoutingQuotaExceededError) as error:
                raise CommandError(f"Geocoding stopped: {error}") from error
            except (RouteNotFoundError, RoutingUnavailableError) as error:
                self.stderr.write(f"  {city_and_state}: {error}")
                result = None
            if result is not None and result.region_code == state:
                places.append(
                    PlaceRecord(
                        state=state,
                        name=city,
                        name_key=place_key(city),
                        latitude=result.coordinate.latitude,
                        longitude=result.coordinate.longitude,
                    )
                )
            time.sleep(GEOCODER_PAUSE_SECONDS)
        return places


def _cities_of(stations: list[StationRecord]) -> list[str]:
    return sorted({f"{station.city}, {station.state}" for station in stations})
