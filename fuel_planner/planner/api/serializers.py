"""Request validation for the trip planning API."""

from rest_framework import serializers

_MAX_LOCATION_LENGTH = 200
_MAX_MIN_SAVING_PER_STOP_DOLLARS = 1000


class TripPlanRequestSerializer(serializers.Serializer):
    """Input of `POST /api/v1/plans/`. Expects the vehicle in `context["vehicle"]`."""

    start = serializers.CharField(max_length=_MAX_LOCATION_LENGTH)
    finish = serializers.CharField(max_length=_MAX_LOCATION_LENGTH)
    starting_fuel_gallons = serializers.FloatField(
        required=False,
        allow_null=True,
        default=None,
        min_value=0,
        help_text="Fuel in the tank at departure. Defaults to a full tank.",
    )
    min_saving_per_stop = serializers.FloatField(
        required=False,
        allow_null=True,
        default=None,
        min_value=0,
        max_value=_MAX_MIN_SAVING_PER_STOP_DOLLARS,
        help_text="Dollars a stop must save to be kept; 0 returns the exact cost minimum.",
    )

    def validate_starting_fuel_gallons(self, value: float | None) -> float | None:
        """Reject more fuel than the tank holds."""
        tank_gallons = self.context["vehicle"].tank_gallons
        if value is not None and value > tank_gallons:
            raise serializers.ValidationError(f"Must not exceed the {tank_gallons:g}-gallon tank.")
        return value
