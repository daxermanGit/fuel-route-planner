from decimal import Decimal

from fuel_planner.stations.datasets import (
    PlaceRecord,
    aggregate_station_rows,
    build_place_index,
    find_place,
    hyphenated_aliases,
    locate_stations,
    parse_gazetteer,
)


def _price_row(opis_id, price, name="PILOT #1", state="TX", city="Dallas"):
    return {
        "OPIS Truckstop ID": str(opis_id),
        "Truckstop Name": name,
        "Address": "I-35,  EXIT 1",
        "City": city,
        "State": state,
        "Rack ID": "10",
        "Retail Price": str(price),
    }


def _place(name, latitude=1.0, state="TX", area=0):
    return PlaceRecord(state, name, name.lower().replace(" ", ""), latitude, -1.0, area)


def test_aggregate_merges_duplicated_ids_with_median_price_and_range():
    rows = [
        _price_row(1, "3.10"),
        _price_row(1, "3.50", name="PILOT TRAVEL CENTER #1"),
        _price_row(1, "3.20"),
        _price_row(2, "2.99"),
    ]

    stations = aggregate_station_rows(rows)

    assert [station.opis_id for station in stations] == [1, 2]
    merged = stations[0]
    assert merged.price_per_gallon == Decimal("3.200000")
    assert merged.price_per_gallon_min == Decimal("3.100000")
    assert merged.price_per_gallon_max == Decimal("3.500000")
    assert merged.price_samples == 3
    assert merged.name == "PILOT #1"
    assert merged.address == "I-35, EXIT 1"


def test_aggregate_drops_canadian_rows():
    stations = aggregate_station_rows([_price_row(1, "4.10", state="ON"), _price_row(2, "3.00")])

    assert [station.opis_id for station in stations] == [2]


GAZETTEER = (
    "USPS|GEOID|GEOIDFQ|ANSICODE|NAME|LSAD|FUNCSTAT|ALAND|AWATER|ALAND_SQMI|AWATER_SQMI|"
    "INTPTLAT|INTPTLONG\n"
    "TX|1|x|1|Dallas city|25|A|100|0|0|0|32.79|-96.76\n"
    "TN|2|x|2|Nashville-Davidson metropolitan government (balance)|00|F|500|0|0|0|36.17|-86.78\n"
    "TN|3|x|3|Nashville CDP|57|S|5|0|0|0|35.00|-85.00\n"
    "PR|4|x|4|Ponce zona urbana|62|S|5|0|0|0|18.0|-66.6\n"
)


def test_parse_gazetteer_strips_descriptors_and_skips_territories():
    records = parse_gazetteer(GAZETTEER.splitlines(keepends=True))

    assert [(record.state, record.name) for record in records] == [
        ("TX", "Dallas"),
        ("TN", "Nashville-Davidson"),
        ("TN", "Nashville"),
    ]
    assert (records[0].latitude, records[0].longitude) == (32.79, -96.76)


def test_hyphenated_aliases_use_the_first_part_of_the_name():
    aliases = hyphenated_aliases([_place("Winston-Salem"), _place("Dallas")])

    assert [(alias.name, alias.name_key) for alias in aliases] == [("Winston", "winston")]


def test_exact_name_beats_hyphenated_alias_even_if_alias_is_larger():
    records = parse_gazetteer(GAZETTEER.splitlines(keepends=True))

    index = build_place_index(records, hyphenated_aliases(records))

    assert index[("TN", "nashville")].latitude == 35.00


def test_largest_area_wins_within_a_source():
    index = build_place_index([_place("Paris", 1.0, area=1), _place("Paris", 2.0, area=9)])

    assert index[("TX", "paris")].latitude == 2.0


def test_earlier_source_wins_over_later_source():
    index = build_place_index([_place("Paris", 1.0, area=1)], [_place("Paris", 3.0, area=99)])

    assert index[("TX", "paris")].latitude == 1.0


def test_find_place_tries_name_variants():
    index = {("ID", "boise"): PlaceRecord("ID", "Boise", "boise", 43.6, -116.2)}

    assert find_place("Boise City", "ID", index).name == "Boise"


def test_find_place_respects_the_state():
    index = {("ID", "boise"): PlaceRecord("ID", "Boise", "boise", 43.6, -116.2)}

    assert find_place("Boise", "OR", index) is None


def test_locate_stations_splits_located_and_missing():
    stations = aggregate_station_rows(
        [_price_row(1, "3", city="Dallas"), _price_row(2, "3", city="Nowhere")]
    )
    index = {("TX", "dallas"): PlaceRecord("TX", "Dallas", "dallas", 32.79, -96.76)}

    located, missing = locate_stations(stations, index, "city_centroid")

    assert [(item.station.opis_id, item.latitude, item.precision) for item in located] == [
        (1, 32.79, "city_centroid")
    ]
    assert [station.opis_id for station in missing] == [2]
