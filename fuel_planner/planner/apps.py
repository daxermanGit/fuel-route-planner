"""Trip planner app: routing, refuelling optimisation and the public API."""

from django.apps import AppConfig
from django.conf import settings
from django.core import checks


class PlannerAppConfig(AppConfig):
    name = "fuel_planner.planner"
    verbose_name = "Trip planner"

    def ready(self) -> None:
        checks.register(check_routing_api_key)


def check_routing_api_key(app_configs, **kwargs) -> list[checks.CheckMessage]:
    """Warn at startup when trips cannot be routed because ORS_API_KEY is missing."""
    if settings.ORS_API_KEY:
        return []
    return [
        checks.Warning(
            "ORS_API_KEY is not set: trip planning requests will answer 503.",
            hint="Copy .env.example to .env and set ORS_API_KEY (free key at account.heigit.org).",
            id="planner.W001",
        )
    ]
