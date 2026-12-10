"""Admin for stations (with a map widget) and places."""

from django.contrib import admin
from django.contrib.gis.admin import GISModelAdmin

from .models import FuelStation, Place


@admin.register(FuelStation)
class FuelStationAdmin(GISModelAdmin):
    list_display = ("opis_id", "name", "city", "state", "price_per_gallon", "location_precision")
    list_filter = ("state", "location_precision")
    search_fields = ("name", "city", "address", "=opis_id")
    ordering = ("state", "city")


@admin.register(Place)
class PlaceAdmin(admin.ModelAdmin):
    list_display = ("name", "state", "latitude", "longitude")
    list_filter = ("state",)
    search_fields = ("name", "name_key")
