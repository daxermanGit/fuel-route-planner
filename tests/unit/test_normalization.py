import pytest

from fuel_planner.stations.normalization import (
    city_key_candidates,
    normalize_state,
    place_key,
    strip_census_descriptor,
)


@pytest.mark.parametrize(
    ("first", "second"),
    [
        ("St. Louis", "Saint Louis"),
        ("Fort Worth", "Ft. Worth"),
        ("Mount Vernon", "Mt Vernon"),
        ("De Forest", "DeForest"),
        ("Coeur d'Alene", "Coeur D Alene"),
        ("Española", "Espanola"),
        ("Winston-Salem", "Winston Salem"),
    ],
)
def test_place_key_treats_spelling_variants_as_equal(first, second):
    assert place_key(first) == place_key(second)


def test_place_key_keeps_different_places_apart():
    assert place_key("Kansas City") != place_key("Kansas")


@pytest.mark.parametrize(
    ("census_name", "expected"),
    [
        ("Austin city", "Austin"),
        ("Indianapolis city (balance)", "Indianapolis"),
        ("Nashville-Davidson metropolitan government (balance)", "Nashville-Davidson"),
        ("Big Cabin town", "Big Cabin"),
        ("Breezewood CDP", "Breezewood"),
        ("Bay City city", "Bay City"),
    ],
)
def test_strip_census_descriptor(census_name, expected):
    assert strip_census_descriptor(census_name) == expected


def test_city_key_candidates_also_try_without_trailing_city_word():
    assert city_key_candidates("Boise City") == ["boisecity", "boise"]
    assert city_key_candidates("Tomah") == ["tomah"]


@pytest.mark.parametrize(
    ("value", "expected"),
    [("tx", "TX"), ("Texas", "TX"), (" new york ", "NY"), ("ON", None), ("Ontario", None)],
)
def test_normalize_state_accepts_codes_and_names_but_only_us(value, expected):
    assert normalize_state(value) == expected
