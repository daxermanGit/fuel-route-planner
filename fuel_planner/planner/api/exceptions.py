"""Map validation, domain and provider errors to consistent JSON error responses.

Every error body has the shape `{"error": {"code": "...", "message": "...", "details": ...}}`.
"""

import logging
from typing import Any

from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import exception_handler as drf_exception_handler

from fuel_planner.planner.domain.refuelling import NoReachableStationError
from fuel_planner.planner.locations import (
    LocationNotFoundError,
    LocationOutsideServiceAreaError,
    SameLocationError,
)
from fuel_planner.planner.ports import (
    RouteNotFoundError,
    RoutingConfigurationError,
    RoutingQuotaExceededError,
    RoutingUnavailableError,
)

logger = logging.getLogger(__name__)

# Exception type -> (HTTP status, machine-readable code). Order matters: first match wins.
_ERROR_RESPONSES: tuple[tuple[type[Exception], int, str], ...] = (
    (LocationNotFoundError, status.HTTP_400_BAD_REQUEST, "location_not_found"),
    (LocationOutsideServiceAreaError, status.HTTP_400_BAD_REQUEST, "outside_service_area"),
    (SameLocationError, status.HTTP_400_BAD_REQUEST, "same_location"),
    (RouteNotFoundError, status.HTTP_422_UNPROCESSABLE_ENTITY, "route_not_found"),
    (NoReachableStationError, status.HTTP_422_UNPROCESSABLE_ENTITY, "no_reachable_station"),
    (RoutingQuotaExceededError, status.HTTP_503_SERVICE_UNAVAILABLE, "routing_quota_exceeded"),
    (RoutingConfigurationError, status.HTTP_503_SERVICE_UNAVAILABLE, "routing_not_configured"),
    (RoutingUnavailableError, status.HTTP_502_BAD_GATEWAY, "routing_unavailable"),
)


def exception_handler(exc: Exception, context: dict[str, Any]) -> Response | None:
    """DRF exception handler: known domain errors first, then DRF's own errors re-shaped."""
    for exception_type, http_status, code in _ERROR_RESPONSES:
        if isinstance(exc, exception_type):
            return _error(http_status, code, str(exc), _details(exc))

    response = drf_exception_handler(exc, context)
    if response is None:
        logger.exception("Unexpected error while handling %s", context.get("request"))
        return _error(status.HTTP_500_INTERNAL_SERVER_ERROR, "internal_error", "Internal error.")
    if response.status_code == status.HTTP_400_BAD_REQUEST:
        error = _error(response.status_code, "invalid_request", "Invalid request.", response.data)
    else:
        # DRF converts Http404/PermissionDenied first; its ErrorDetail carries the code.
        detail = response.data.get("detail", "") if isinstance(response.data, dict) else ""
        error = _error(response.status_code, getattr(detail, "code", "error"), str(detail))
    for header, value in response.headers.items():  # e.g. Retry-After, WWW-Authenticate
        error.headers.setdefault(header, value)
    return error


def _details(exc: Exception) -> dict[str, Any] | None:
    if isinstance(exc, NoReachableStationError):
        return {"gap_from_mile": round(exc.from_mile, 1), "gap_to_mile": round(exc.to_mile, 1)}
    return None


def _error(http_status: int, code: str, message: str, details: Any = None) -> Response:
    body: dict[str, Any] = {"code": code, "message": message}
    if details is not None:
        body["details"] = details
    return Response({"error": body}, status=http_status)
