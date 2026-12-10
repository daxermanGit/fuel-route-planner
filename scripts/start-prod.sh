#!/bin/sh
# Production entrypoint. Free hosting plans (Render free) have no pre-deploy step, so the
# idempotent setup runs here: migrations, cache table, one-time data import, static files.
set -e

python manage.py migrate --noinput
python manage.py createcachetable
python manage.py import_data --if-empty
python manage.py collectstatic --noinput --verbosity 0

# One worker with threads fits 512 MB; requests mostly wait on the routing API and PostGIS.
exec gunicorn config.wsgi \
    --bind "0.0.0.0:${PORT:-8000}" \
    --workers "${GUNICORN_WORKERS:-1}" \
    --threads "${GUNICORN_THREADS:-4}" \
    --timeout 60 \
    --access-logfile -
