#!/bin/sh
# Development entrypoint: prepare the database, load the bundled datasets once, then serve.
set -e

python manage.py migrate --noinput
python manage.py createcachetable
exec python manage.py runserver 0.0.0.0:8000
