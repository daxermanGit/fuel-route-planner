"""Production settings (Render web service + managed PostgreSQL/PostGIS such as Neon)."""

import os

from .base import *  # noqa: F403
from .base import MIDDLEWARE, env

DEBUG = False
SECRET_KEY = env("DJANGO_SECRET_KEY")

ALLOWED_HOSTS = env.list("DJANGO_ALLOWED_HOSTS", default=[])
if render_host := os.environ.get("RENDER_EXTERNAL_HOSTNAME"):  # set automatically by Render
    ALLOWED_HOSTS.append(render_host)
if not ALLOWED_HOSTS:
    raise RuntimeError("Set DJANGO_ALLOWED_HOSTS (or deploy on Render).")

# Fail loudly instead of inheriting development defaults. Managed providers give a
# postgres:// URL (e.g. with ?sslmode=require); GeoDjango needs the PostGIS engine.
DATABASES = {"default": env.db("DATABASE_URL")}
DATABASES["default"].update(
    ENGINE="django.contrib.gis.db.backends.postgis", CONN_MAX_AGE=60, CONN_HEALTH_CHECKS=True
)
ORS_API_KEY = env("ORS_API_KEY")

# Static files (admin CSS) served by WhiteNoise, compressed and cache-busted.
MIDDLEWARE = [
    MIDDLEWARE[0],  # SecurityMiddleware first
    "whitenoise.middleware.WhiteNoiseMiddleware",
    *MIDDLEWARE[1:],
]
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"},
}

# HTTPS terminates at the platform's proxy.
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_SSL_REDIRECT = env.bool("DJANGO_SECURE_SSL_REDIRECT", default=True)
SECURE_REDIRECT_EXEMPT = [r"^healthz/$"]  # platform health checks use plain HTTP
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SECURE_HSTS_SECONDS = 3600
SECURE_CONTENT_TYPE_NOSNIFF = True
# includeSubDomains/preload only make sense for a domain we own; the demo runs on a platform
# subdomain (*.onrender.com).
SILENCED_SYSTEM_CHECKS = ["security.W005", "security.W021"]
