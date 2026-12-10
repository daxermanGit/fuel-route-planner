from io import StringIO

import pytest
from django.contrib.gis.geos import Point
from django.core.management import CommandError, call_command

from fuel_planner.stations.models import FuelStation, LocationPrecision, Place

PLACES_CSV = "state,name,name_key,latitude,longitude\nTX,Dallas,dallas,32.79,-96.76\n"
STATIONS_HEADER = (
    "opis_id,name,address,city,state,rack_id,price_per_gallon,price_per_gallon_min,"
    "price_per_gallon_max,price_samples,latitude,longitude,location_precision\n"
)
STATION_ROW = (
    '7,WOODSHED,"I-44, EXIT 283",Big Cabin,OK,307,3.007333,3.0,3.1,2,36.53,-95.22,city_centroid\n'
)


@pytest.fixture
def write_datasets(tmp_path):
    def write(stations_body=STATION_ROW):
        places = tmp_path / "places.csv"
        stations = tmp_path / "stations.csv"
        places.write_text(PLACES_CSV, encoding="utf-8")
        stations.write_text(STATIONS_HEADER + stations_body, encoding="utf-8")
        return ["--places", str(places), "--stations", str(stations)]

    return write


def _import(*arguments):
    call_command("import_data", *arguments, stdout=StringIO())


@pytest.mark.django_db
def test_import_data_loads_places_and_stations(write_datasets):
    _import(*write_datasets())

    station = FuelStation.objects.get(opis_id=7)
    assert (station.location.x, station.location.y) == pytest.approx((-95.22, 36.53))
    assert station.location_precision == LocationPrecision.CITY_CENTROID
    assert Place.objects.get(state="TX", name_key="dallas").name == "Dallas"


@pytest.mark.django_db
def test_if_empty_loads_data_into_an_empty_database(write_datasets):
    _import("--if-empty", *write_datasets())

    assert FuelStation.objects.count() == 1
    assert Place.objects.count() == 1


@pytest.mark.django_db
def test_import_data_removes_rows_absent_from_the_csv(write_datasets):
    FuelStation.objects.create(
        opis_id=999, name="OLD", address="x", city="x", state="TX", rack_id=1,
        price_per_gallon=3, price_per_gallon_min=3, price_per_gallon_max=3, price_samples=1,
        location=Point(-96, 32, srid=4326), location_precision=LocationPrecision.CITY_CENTROID,
    )  # fmt: skip
    Place.objects.create(state="TX", name="Old", name_key="old", latitude=1, longitude=1)

    _import(*write_datasets())

    assert list(FuelStation.objects.values_list("opis_id", flat=True)) == [7]
    assert list(Place.objects.values_list("name_key", flat=True)) == ["dallas"]


@pytest.mark.django_db
def test_if_empty_skips_when_stations_exist(write_datasets):
    arguments = write_datasets()
    _import(*arguments)
    FuelStation.objects.update(name="CHANGED")

    _import("--if-empty", *arguments)

    assert FuelStation.objects.get().name == "CHANGED"


@pytest.mark.django_db
def test_invalid_row_aborts_with_file_and_line(write_datasets):
    bad_row = STATION_ROW.replace(",OK,", ",ON,")

    with pytest.raises(CommandError, match=r"stations\.csv:3"):
        _import(*write_datasets(STATION_ROW + bad_row))

    assert not FuelStation.objects.exists()
