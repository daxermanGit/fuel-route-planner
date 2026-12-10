"""HTTP endpoints. Thin: validate input, call the use case, present the stored result."""

from dataclasses import replace
from typing import Any

from django.shortcuts import get_object_or_404
from django.urls import reverse
from rest_framework import status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from fuel_planner.planner.models import TripPlan
from fuel_planner.planner.ors import shared_client
from fuel_planner.planner.services import PlannerConfig, plan_trip

from .serializers import TripPlanRequestSerializer


def get_routing_client():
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
        if serializer.validated_data["min_saving_per_stop"] is not None:
            config = replace(
                config, min_saving_per_stop=serializer.validated_data["min_saving_per_stop"]
            )
        client = get_routing_client()
        trip = plan_trip(
            start_text=serializer.validated_data["start"],
            finish_text=serializer.validated_data["finish"],
            starting_fuel_gallons=serializer.validated_data["starting_fuel_gallons"],
            route_provider=client,
            geocoder=client,
            config=config,
        )
        location = request.build_absolute_uri(reverse("planner:api-plan-detail", args=[trip.pk]))
        return Response(
            present(trip, request), status=status.HTTP_201_CREATED, headers={"Location": location}
        )


class TripPlanDetailView(APIView):
    """`GET /api/v1/plans/<id>/`: return a stored plan without recomputing it."""

    def get(self, request: Request, plan_id: str) -> Response:
        return Response(present(get_object_or_404(TripPlan, pk=plan_id), request))


def present(trip: TripPlan, request: Request) -> dict[str, Any]:
    """Stored result plus the request-specific links."""
    return {
        "id": str(trip.pk),
        "created_at": trip.created_at.isoformat(),
        "map_url": request.build_absolute_uri(reverse("planner:plan-map", args=[trip.pk])),
        **trip.result,
    }
