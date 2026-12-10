"""Fuel stations with prices, and the US place gazetteer used to resolve "City, ST" input."""

from django.contrib.gis.db import models

from fuel_planner.core.geo import WGS84_SRID

from .normalization import US_STATE_CODES


class LocationPrecision(models.TextChoices):
    """How a station's coordinates were obtained (the source CSV has no coordinates)."""

    CITY_CENTROID = "city_centroid", "City internal point (U.S. Census Gazetteer)"
    CITY_GEOCODED = "city_geocoded", "City geocoded by openrouteservice (Pelias)"


class FuelStation(models.Model):
    """A US truck stop with its fuel price, merged from the provided price list."""

    opis_id = models.PositiveIntegerField(unique=True, help_text="OPIS Truckstop ID.")
    name = models.CharField(max_length=255)
    address = models.CharField(max_length=255)
    city = models.CharField(max_length=100)
    state = models.CharField(max_length=2)
    rack_id = models.PositiveIntegerField()
    price_per_gallon = models.DecimalField(
        max_digits=9, decimal_places=6, help_text="Median retail price of the source rows (USD)."
    )
    price_per_gallon_min = models.DecimalField(
        max_digits=9, decimal_places=6, help_text="Lowest source retail price (USD)."
    )
    price_per_gallon_max = models.DecimalField(
        max_digits=9, decimal_places=6, help_text="Highest source retail price (USD)."
    )
    price_samples = models.PositiveSmallIntegerField(help_text="Source rows merged into this one.")
    # geography=True: distances and ST_DWithin are measured in metres on the spheroid.
    location = models.PointField(geography=True, srid=WGS84_SRID)
    location_precision = models.CharField(max_length=20, choices=LocationPrecision.choices)

    class Meta:
        verbose_name = "fuel station"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(state__in=sorted(US_STATE_CODES)), name="station_state_is_us"
            ),
            models.CheckConstraint(
                condition=models.Q(location_precision__in=LocationPrecision.values),
                name="station_location_precision_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(price_per_gallon__gt=0), name="station_price_positive"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.name} ({self.city}, {self.state})"


class Place(models.Model):
    """A US place used to resolve "City, ST" input without calling an API.

    Coordinates come from the Census Gazetteer, or from a one-off geocoder lookup for cities
    with fuel stations that the Gazetteer does not list.
    """

    state = models.CharField(max_length=2)
    name = models.CharField(max_length=120)
    name_key = models.CharField(max_length=120, help_text="Normalized name, see place_key().")
    latitude = models.FloatField()
    longitude = models.FloatField()

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["state", "name_key"], name="unique_place_per_state")
        ]

    def __str__(self) -> str:
        return f"{self.name}, {self.state}"
