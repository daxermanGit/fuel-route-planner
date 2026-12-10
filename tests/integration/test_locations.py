import pytest

from fuel_planner.planner.domain.geo import Coordinate
from fuel_planner.planner.locations import (
    LocationNotFoundError,
    LocationOutsideServiceAreaError,
    LocationSource,
    resolve_location,
)
from fuel_planner.planner.ports import GeocodedPlace
from fuel_planner.stations.models import Place
from tests.fakes import FakeGeocoder

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def places():
    Place.objects.create(
        state="TX", name="Dallas", name_key="dallas", latitude=32.79, longitude=-96.76
    )
    Place.objects.create(
        state="MO", name="St. Louis", name_key="stlouis", latitude=38.63, longitude=-90.24
    )


@pytest.mark.parametrize("text", ["Dallas, TX", "dallas, texas", " Dallas , TX , USA "])
def test_city_and_state_resolve_locally_without_calling_the_geocoder(text):
    geocoder = FakeGeocoder()

    location = resolve_location(text, geocoder)

    assert location.source == LocationSource.GAZETTEER
    assert location.label == "Dallas, TX"
    assert location.coordinate == Coordinate(32.79, -96.76)
    assert geocoder.calls == []


def test_spelling_variants_resolve_locally():
    assert resolve_location("Saint Louis, MO", FakeGeocoder()).label == "St. Louis, MO"


def test_coordinates_resolve_without_any_lookup():
    location = resolve_location("41.8781, -87.6298", FakeGeocoder())

    assert location.source == LocationSource.COORDINATES
    assert location.coordinate == Coordinate(41.8781, -87.6298)


def test_unknown_text_falls_back_to_one_geocoder_call():
    address = "1600 Pennsylvania Ave NW, Washington"
    geocoder = FakeGeocoder(
        {
            address: GeocodedPlace(
                coordinate=Coordinate(38.8977, -77.0365),
                label="White House, DC, USA",
                country_code="USA",
                region_code="DC",
            )
        }
    )

    location = resolve_location(address, geocoder)

    assert location.source == LocationSource.GEOCODER
    assert geocoder.calls == [address]


def test_unknown_city_in_a_known_state_uses_the_geocoder():
    geocoder = FakeGeocoder()

    with pytest.raises(LocationNotFoundError):
        resolve_location("Atlantis, TX", geocoder)

    assert geocoder.calls == ["Atlantis, TX"]


@pytest.mark.parametrize(
    "text",
    [
        "Anchorage, AK",
        "Honolulu, Hawaii",
        "Toronto, ON",
        "Vancouver, British Columbia",
        "51.5, -0.12",
        "19.43, -99.13",
    ],
)
def test_locations_outside_the_contiguous_us_are_rejected(text):
    with pytest.raises(LocationOutsideServiceAreaError):
        resolve_location(text, FakeGeocoder())


def test_geocoder_results_outside_the_usa_are_rejected():
    geocoder = FakeGeocoder(
        {
            "Toronto": GeocodedPlace(
                coordinate=Coordinate(43.65, -79.38),
                label="Toronto",
                country_code="CAN",
                region_code="ON",
            )
        }
    )

    with pytest.raises(LocationOutsideServiceAreaError):
        resolve_location("Toronto", geocoder)


def test_empty_text_is_rejected():
    with pytest.raises(LocationNotFoundError):
        resolve_location("   ", FakeGeocoder())
