from django.contrib import admin

from .models import TripPlan


@admin.register(TripPlan)
class TripPlanAdmin(admin.ModelAdmin):
    """Read-only view of stored plans."""

    list_display = ("id", "start_query", "finish_query", "starting_fuel_gallons", "created_at")
    search_fields = ("start_query", "finish_query")
    readonly_fields = (
        "id",
        "created_at",
        "start_query",
        "finish_query",
        "starting_fuel_gallons",
        "result",
    )

    def has_add_permission(self, request) -> bool:
        return False

    def has_change_permission(self, request, obj=None) -> bool:
        return False
