"""Persisted trip plans, so the map view and GET requests never recompute a plan."""

import uuid

from django.db import models


class TripPlan(models.Model):
    """A computed plan and the exact JSON returned when it was created."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    start_query = models.CharField(max_length=200)
    finish_query = models.CharField(max_length=200)
    starting_fuel_gallons = models.FloatField()
    result = models.JSONField(help_text="Response body, without request-specific URLs.")

    class Meta:
        verbose_name = "trip plan"

    def __str__(self) -> str:
        return f"{self.start_query} -> {self.finish_query}"
