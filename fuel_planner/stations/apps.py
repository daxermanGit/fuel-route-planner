"""Fuel stations and US places: models, data import commands and spatial queries."""

from django.apps import AppConfig


class StationsAppConfig(AppConfig):
    name = "fuel_planner.stations"
    verbose_name = "Fuel stations"
