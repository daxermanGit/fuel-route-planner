"""Routes: JSON API under /api/v1/ and the HTML map."""

from django.urls import path

from . import views
from .api import views as api_views

app_name = "planner"

urlpatterns = [
    path("api/v1/plans/", api_views.TripPlanCreateView.as_view(), name="api-plan-create"),
    path(
        "api/v1/plans/<uuid:plan_id>/",
        api_views.TripPlanDetailView.as_view(),
        name="api-plan-detail",
    ),
    path("plans/<uuid:plan_id>/map/", views.trip_plan_map, name="plan-map"),
]
