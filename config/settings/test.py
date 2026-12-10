"""Test settings: same PostGIS engine as development, no external calls, isolated cache."""

from .base import *  # noqa: F403

SECRET_KEY = "test-only-secret-key"
DEBUG = False
ALLOWED_HOSTS = ["testserver", "localhost"]

# Per-process cache so tests do not share state through the database cache table.
CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}

# Tests must never reach the real routing API; they inject fakes instead.
ORS_API_KEY = "test-key"
ORS_BASE_URL = "http://ors.invalid"

PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
