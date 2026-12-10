"""HTTP endpoints. Thin: validate input, call the use case, return the stored result."""

from typing import Any
from uuid import UUID

from django.shortcuts import get_object_or_404
from django.urls import reverse
from rest_framework import status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from fuel_planner.planner.config import PlannerConfig
from fuel_planner.planner.models import TripPlan
from fuel_planner.planner.ors import shared_client
from fuel_planner.planner.ports import RoutingClient
from fuel_planner.planner.services import plan_trip

from .serializers import TripPlanRequestSerializer


def get_routing_client() -> RoutingClient:
    """Composition root for the routing/geocoding adapter; tests replace it with fakes."""
    return shared_client()


class TripPlanCreateView(APIView):
    """`POST /api/v1/plans/`: plan a trip."""

    def post(self, request: Request) -> Response:
        config = PlannerConfig.from_settings()
        serializer = TripPlanRequestSerializer(
            data=request.data, context={"vehicle": config.vehicle}
        )
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        client = get_routing_client()
        trip = plan_trip(
            start_text=data["start"],
            finish_text=data["finish"],
            starting_fuel_gallons=data["starting_fuel_gallons"],
            min_saving_per_stop=data["min_saving_per_stop"],
            route_provider=client,
            geocoder=client,
            config=config,
        )
        location = request.build_absolute_uri(reverse("planner:api-plan-detail", args=[trip.pk]))
        return Response(
            trip_response_body(trip, request),
            status=status.HTTP_201_CREATED,
            headers={"Location": location},
        )


class TripPlanDetailView(APIView):
    """`GET /api/v1/plans/<id>/`: return a stored plan without recomputing it.

    `meta` (external calls, timings) describes the request that created the plan.
    """

    def get(self, request: Request, plan_id: UUID) -> Response:
        return Response(trip_response_body(get_object_or_404(TripPlan, pk=plan_id), request))


def trip_response_body(trip: TripPlan, request: Request) -> dict[str, Any]:
    """Return the stored result plus the request-specific links."""
    return {
        "id": str(trip.pk),
        "created_at": trip.created_at.isoformat(),
        "map_url": request.build_absolute_uri(reverse("planner:plan-map", args=[trip.pk])),
        **trip.result,
    }
