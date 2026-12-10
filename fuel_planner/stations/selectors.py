"""Read-only queries over stations and places used by the planner."""

from collections.abc import Sequence
from dataclasses import dataclass

from django.contrib.gis.db.models import GeometryField
from django.contrib.gis.db.models.functions import Distance, LineLocatePoint, Transform
from django.contrib.gis.geos import LineString
from django.contrib.gis.measure import D
from django.db.models.functions import Cast

from .models import FuelStation, Place
from .normalization import city_key_candidates

# NAD83 / Conus Albers (metres). Its linear scale error stays around 1% or less across the
# contiguous US, which is accurate enough for positions along the route (measured: positions
# within 1.3 miles of a geodesic computation on Dallas-Chicago, see ADR 0005) and much faster
# than geography-based line locating.
CONUS_ALBERS_SRID = 5070
WGS84_SRID = 4326
# Simplifying the route before the query keeps the SQL small; 100 m of deviation is negligible
# next to the corridor width and to the city-level station positions.
ROUTE_SIMPLIFY_TOLERANCE_METERS = 100


@dataclass(frozen=True)
class CorridorStation:
    """A station near the route, with its relative position along it."""

    station: FuelStation
    route_fraction: float  # 0 at the start, 1 at the finish
    distance_from_route_meters: float


def find_place(city: str, state: str) -> Place | None:
    """Return the place for a city name in a state, trying the same variants as the data import."""
    keys = city_key_candidates(city)
    places = {
        place.name_key: place for place in Place.objects.filter(state=state, name_key__in=keys)
    }
    return next((places[key] for key in keys if key in places), None)


def stations_near_route(
    route_coordinates: Sequence[tuple[float, float]], corridor_miles: float
) -> list[CorridorStation]:
    """Return stations within `corridor_miles` of the route, ordered along it, in one query.

    `route_coordinates` are (longitude, latitude) pairs. The corridor test runs on the
    `geography` column (`ST_DWithin`, metres on the spheroid, GiST index); the position along the
    route uses `ST_LineLocatePoint` on the route projected to EPSG:5070.
    """
    route_projected = LineString(route_coordinates, srid=WGS84_SRID).transform(
        CONUS_ALBERS_SRID, clone=True
    )
    route_projected = route_projected.simplify(ROUTE_SIMPLIFY_TOLERANCE_METERS)
    route_geographic = route_projected.transform(WGS84_SRID, clone=True)
    location_projected = Transform(
        Cast("location", output_field=GeometryField(srid=WGS84_SRID)), CONUS_ALBERS_SRID
    )

    queryset = (
        FuelStation.objects.filter(location__dwithin=(route_geographic, D(mi=corridor_miles)))
        .annotate(
            route_fraction=LineLocatePoint(route_projected, location_projected),
            distance_from_route=Distance("location", route_geographic),
        )
        .only(
            "opis_id",
            "name",
            "address",
            "city",
            "state",
            "price_per_gallon",
            "location",
            "location_precision",
        )
        .order_by("route_fraction", "price_per_gallon", "opis_id")
    )
    return [
        CorridorStation(
            station=station,
            route_fraction=station.route_fraction,
            distance_from_route_meters=station.distance_from_route.m,
        )
        for station in queryset
    ]
