"""HTML map of a stored trip plan (Leaflet + OpenStreetMap tiles, no routing calls)."""

from uuid import UUID

from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, render

from .models import TripPlan


def trip_plan_map(request: HttpRequest, plan_id: UUID) -> HttpResponse:
    """Render the stored plan on a Leaflet map."""
    trip = get_object_or_404(TripPlan, pk=plan_id)
    return render(request, "planner/trip_map.html", {"trip": trip, "result": trip.result})
