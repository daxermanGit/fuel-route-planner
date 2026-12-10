"""Settings shared by every environment. Environment-specific modules import from here."""

from pathlib import Path

import environ

BASE_DIR = Path(__file__).resolve().parent.parent.parent

env = environ.Env()

# --- Core -----------------------------------------------------------------------------------

# SECRET_KEY is defined per environment: required in production, defaulted for local/test.
DEBUG = env.bool("DJANGO_DEBUG", default=False)
ALLOWED_HOSTS = env.list("DJANGO_ALLOWED_HOSTS", default=[])

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.gis",
    "rest_framework",
    "fuel_planner.stations",
    "fuel_planner.planner",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

# --- Database and cache ---------------------------------------------------------------------

DATABASES = {"default": env.db("DATABASE_URL", default="postgis://fuel:fuel@db:5432/fuel")}
# Reuse connections between requests instead of reconnecting every time.
DATABASES["default"]["CONN_MAX_AGE"] = 60
DATABASES["default"]["CONN_HEALTH_CHECKS"] = True

# Shared by every worker and survives restarts; avoids adding Redis (docs/adr/0003).
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.db.DatabaseCache",
        "LOCATION": "django_cache",
        # A cross-country route is ~100-200 KB pickled; 500 entries keep the table under ~100 MB.
        "OPTIONS": {"MAX_ENTRIES": 500},
    }
}

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# --- I18N / static --------------------------------------------------------------------------

LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"

# --- Django REST Framework ------------------------------------------------------------------

REST_FRAMEWORK = {
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_PARSER_CLASSES": ["rest_framework.parsers.JSONParser"],
    "DEFAULT_AUTHENTICATION_CLASSES": [],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.AllowAny"],
    "UNAUTHENTICATED_USER": None,
    "EXCEPTION_HANDLER": "fuel_planner.planner.api.exceptions.exception_handler",
}

# --- External services ----------------------------------------------------------------------

ORS_API_KEY = env("ORS_API_KEY", default="")
ORS_BASE_URL = env("ORS_BASE_URL", default="https://api.heigit.org")
ORS_TIMEOUT_SECONDS = env.float("ORS_TIMEOUT_SECONDS", default=20.0)

# --- Domain configuration -------------------------------------------------------------------

FUEL_PLANNER = {
    "VEHICLE_RANGE_MILES": 500.0,
    "VEHICLE_MILES_PER_GALLON": 10.0,
    # Stations are placed at city centroids; the corridor absorbs that position error.
    "CORRIDOR_MILES": 10.0,
    # Stations closer than this along the route count as one stop (cheapest one).
    "MERGE_STATIONS_WITHIN_MILES": 1.0,
    # A stop must save at least this many dollars to be kept (0 = exact cost minimum).
    "MIN_SAVING_PER_STOP_DOLLARS": 5.0,
    "ROUTE_CACHE_SECONDS": 60 * 60 * 24,
    # Route simplification for the station query and the returned geometry (~1.5x max deviation).
    "ROUTE_SIMPLIFY_METERS": 100.0,
}

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {"simple": {"format": "%(levelname)s %(name)s %(message)s"}},
    "handlers": {"console": {"class": "logging.StreamHandler", "formatter": "simple"}},
    "root": {"handlers": ["console"], "level": "INFO"},
    # httpx logs every request URL at INFO; keep it quiet unless something goes wrong.
    "loggers": {"httpx": {"level": "WARNING"}},
}
