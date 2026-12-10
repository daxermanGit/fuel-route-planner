"""Admin for stored trip plans (read-only)."""

from django.contrib import admin
from django.http import HttpRequest

from .models import TripPlan


@admin.register(TripPlan)
class TripPlanAdmin(admin.ModelAdmin):
    """Read-only view of stored plans."""

    list_display = ("id", "start_query", "finish_query", "starting_fuel_gallons", "created_at")
    search_fields = ("start_query", "finish_query")
    ordering = ("-created_at",)
    readonly_fields = (
        "id", "created_at", "start_query", "finish_query", "starting_fuel_gallons", "result",
    )  # fmt: skip

    def has_add_permission(self, request: HttpRequest) -> bool:
        return False

    def has_change_permission(self, request: HttpRequest, obj: TripPlan | None = None) -> bool:
        return False
