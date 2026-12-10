"""openrouteservice (HeiGIT) adapter implementing the `RouteProvider` and `Geocoder` ports.

Uses the host introduced in November 2026 (`api.heigit.org`); the former
`api.openrouteservice.org` now answers 410 Gone. Authentication is the raw key in the
`Authorization` header (no "Bearer" prefix).
"""

import functools
import logging
from types import TracebackType
from typing import Any, Self

import httpx
from django.conf import settings

from .domain.geo import Coordinate, Route
from .ports import (
    GeocodedPlace,
    RouteNotFoundError,
    RoutingConfigurationError,
    RoutingError,
    RoutingQuotaExceededError,
    RoutingUnavailableError,
)

logger = logging.getLogger(__name__)

DIRECTIONS_PATH = "/openrouteservice/v2/directions/driving-hgv/geojson"
GEOCODE_PATH = "/pelias/v1/search"
_CITY_LAYERS = "locality,localadmin,borough,neighbourhood"

# ORS error codes meaning "no route can be built for these inputs" (2004: distance limit,
# 2009: route not found, 2010: point not found near a road).
_ROUTE_NOT_FOUND_CODES = frozenset({2004, 2009, 2010})
_MALFORMED_PAYLOAD_ERRORS = (KeyError, IndexError, TypeError, ValueError)


class OpenRouteServiceClient:
    """Thin HTTP client: each `route`/`geocode` call is exactly one request."""

    def __init__(
        self,
        api_key: str,
        base_url: str,
        timeout_seconds: float,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        if not api_key:
            raise RoutingConfigurationError("ORS_API_KEY is not configured.")
        self._client = httpx.Client(
            base_url=base_url,
            timeout=timeout_seconds,
            headers={"Authorization": api_key, "Accept": "application/json, application/geo+json"},
            transport=transport,
        )

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        self.close()

    def close(self) -> None:
        """Release the underlying connection pool."""
        self._client.close()

    def route(self, start: Coordinate, finish: Coordinate) -> Route:
        """Return the truck (`driving-hgv`) route between two points."""
        body = {
            "coordinates": [start.as_lon_lat(), finish.as_lon_lat()],
            "instructions": False,
            "elevation": False,
            "geometry_simplify": True,
            "units": "m",
            "radiuses": [-1, -1],  # snap to the nearest road within the provider's maximum
            "options": {"vehicle_type": "hgv"},
        }
        payload = self._request("POST", DIRECTIONS_PATH, json=body)
        try:
            feature = payload["features"][0]
            summary = feature["properties"].get("summary", {})
            coordinates = tuple(
                (float(point[0]), float(point[1])) for point in feature["geometry"]["coordinates"]
            )
            if len(coordinates) < 2:
                raise ValueError("a route needs at least two coordinates")
            return Route(
                coordinates=coordinates,
                distance_meters=float(summary.get("distance", 0.0)),
                duration_seconds=float(summary.get("duration", 0.0)),
            )
        except _MALFORMED_PAYLOAD_ERRORS as error:
            raise RoutingUnavailableError("Unexpected directions response format.") from error

    def geocode(self, text: str) -> GeocodedPlace | None:
        """Return the best US match for an address or place name."""
        return self._search({"text": text})

    def geocode_city(self, text: str) -> GeocodedPlace | None:
        """Return the best US match among settlements only (cities, towns, villages)."""
        return self._search({"text": text, "layers": _CITY_LAYERS})

    def _search(self, params: dict[str, str]) -> GeocodedPlace | None:
        payload = self._request(
            "GET", GEOCODE_PATH, params={**params, "size": "1", "boundary.country": "USA"}
        )
        try:
            features = payload.get("features") or []
            if not features:
                return None
            longitude, latitude = features[0]["geometry"]["coordinates"][:2]
            properties = features[0].get("properties", {})
            return GeocodedPlace(
                coordinate=Coordinate(latitude=float(latitude), longitude=float(longitude)),
                label=str(properties.get("label", params["text"])),
                country_code=str(properties.get("country_a", "")),
                region_code=str(properties.get("region_a", "")),
            )
        except _MALFORMED_PAYLOAD_ERRORS as error:
            raise RoutingUnavailableError("Unexpected geocoding response format.") from error

    def _request(self, method: str, path: str, **kwargs: Any) -> dict[str, Any]:
        try:
            response = self._client.request(method, path, **kwargs)
        except httpx.TimeoutException as error:
            raise RoutingUnavailableError("openrouteservice timed out.") from error
        except httpx.HTTPError as error:
            raise RoutingUnavailableError("openrouteservice is unreachable.") from error

        if not response.is_success:
            raise _error_for(response)
        try:
            payload = response.json()
        except ValueError as error:
            raise RoutingUnavailableError("openrouteservice returned invalid JSON.") from error
        if not isinstance(payload, dict):
            raise RoutingUnavailableError("openrouteservice returned an unexpected payload.")
        return payload


def _error_for(response: httpx.Response) -> RoutingError:
    """Translate an unsuccessful provider response into a domain-level routing error."""
    code, message = _parse_error_body(response)
    logger.warning(
        "openrouteservice error: status=%s code=%s %s", response.status_code, code, message
    )
    status = response.status_code
    # An invalid key answers 403 "Access to this API has been disallowed"; an exhausted daily
    # quota answers 403 "Quota exceeded"; the per-minute limit answers 429 (checked 2026-12-10).
    quota_exhausted = status == httpx.codes.FORBIDDEN and "quota" in message.lower()
    if status == httpx.codes.TOO_MANY_REQUESTS or quota_exhausted:
        return RoutingQuotaExceededError("openrouteservice quota exceeded; try again later.")
    if status in (httpx.codes.UNAUTHORIZED, httpx.codes.FORBIDDEN):
        return RoutingConfigurationError("openrouteservice rejected the API key.")
    if code in _ROUTE_NOT_FOUND_CODES:
        return RouteNotFoundError(message or "No truck route found between these locations.")
    return RoutingUnavailableError(f"openrouteservice error (HTTP {status}).")


def _parse_error_body(response: httpx.Response) -> tuple[int | None, str]:
    """Extract (code, message) from `{"error": {"code": ..., "message": ...}}` if present."""
    try:
        body = response.json()
    except ValueError:
        return None, ""
    error = body.get("error") if isinstance(body, dict) else None
    if isinstance(error, dict):
        code = error.get("code")
        return (code if isinstance(code, int) else None), str(error.get("message", ""))
    return None, str(error or "")


def build_client() -> OpenRouteServiceClient:
    """Create a new client from Django settings; the caller owns it and should close it."""
    return OpenRouteServiceClient(
        api_key=settings.ORS_API_KEY,
        base_url=settings.ORS_BASE_URL,
        timeout_seconds=settings.ORS_TIMEOUT_SECONDS,
    )


@functools.cache
def shared_client() -> OpenRouteServiceClient:
    """Process-wide client reused by API requests, so connections (TLS) are kept alive."""
    return build_client()
