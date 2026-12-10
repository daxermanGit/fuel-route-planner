"""Unit conversions. Spatial work happens in metres; the API speaks miles, gallons and dollars."""

METERS_PER_MILE = 1609.344
SECONDS_PER_HOUR = 3600


def meters_to_miles(meters: float) -> float:
    """Convert metres to statute miles."""
    return meters / METERS_PER_MILE


def miles_to_meters(miles: float) -> float:
    """Convert statute miles to metres."""
    return miles * METERS_PER_MILE
