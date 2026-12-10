"""Coordinate systems and GEOS helpers shared by the station search and the presenters."""

import struct
from collections.abc import Sequence
from dataclasses import dataclass

from django.contrib.gis.geos import GEOSGeometry, LineString

WGS84_SRID = 4326
# NAD83 / Conus Albers (metres). Its linear scale error stays around 1% or less across the
# contiguous US: accurate enough for positions along a route and much faster than geography
# operations (measurements in ADR 0005).
CONUS_ALBERS_SRID = 5070
COORDINATE_DECIMALS = 5  # ~1 m
_METERS_PER_DEGREE_LATITUDE = 111_320
_WKB_LINESTRING_HEADER = struct.Struct("<BII")  # little-endian flag, geometry type 2, point count


@dataclass(frozen=True)
class SimplifiedRoute:
    """A route polyline reduced to fewer vertices, in EPSG:5070 (metres) and in WGS84."""

    projected: LineString
    geographic: LineString

    def display_coordinates(self) -> list[list[float]]:
        """Return (lon, lat) pairs rounded to ~1 m, ready for GeoJSON."""
        return [
            [round(longitude, COORDINATE_DECIMALS), round(latitude, COORDINATE_DECIMALS)]
            for longitude, latitude in _coordinates_of(self.geographic)
        ]


def simplify_route(
    coordinates: Sequence[tuple[float, float]], tolerance_meters: float
) -> SimplifiedRoute:
    """Simplify a (lon, lat) polyline so no point moves more than ~1.5 x `tolerance_meters`.

    Routes can have 15,000+ vertices, so the line is built from WKB (building it point by point
    through GEOS takes ~90 ms), thinned in degrees with half the tolerance (a degree of longitude
    is never longer than one of latitude), then projected and simplified in metres.
    """
    pre_tolerance_degrees = tolerance_meters / 2 / _METERS_PER_DEGREE_LATITUDE
    thinned = _line_from(coordinates).simplify(pre_tolerance_degrees)
    projected = thinned.transform(CONUS_ALBERS_SRID, clone=True).simplify(tolerance_meters)
    return SimplifiedRoute(projected, projected.transform(WGS84_SRID, clone=True))


def _line_from(coordinates: Sequence[tuple[float, float]]) -> GEOSGeometry:
    flat = [value for point in coordinates for value in point[:2]]
    wkb = _WKB_LINESTRING_HEADER.pack(1, 2, len(coordinates)) + struct.pack(f"<{len(flat)}d", *flat)
    return GEOSGeometry(memoryview(wkb), srid=WGS84_SRID)


def _coordinates_of(line: GEOSGeometry) -> list[tuple[float, float]]:
    wkb = bytes(line.wkb)
    byte_order = "<" if wkb[0] == 1 else ">"
    (count,) = struct.unpack_from(f"{byte_order}I", wkb, 5)
    flat = struct.unpack_from(f"{byte_order}{2 * count}d", wkb, 9)
    return list(zip(flat[0::2], flat[1::2], strict=True))
