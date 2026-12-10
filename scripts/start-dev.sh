#!/bin/sh
# Development entrypoint: prepare the database, load the bundled datasets once, then serve.
# `import_data --if-empty` never refreshes data that is already loaded; run
# `python manage.py import_data` manually after changing the CSV files.
set -e

python manage.py migrate --noinput
python manage.py createcachetable
python manage.py import_data --if-empty
exec python manage.py runserver 0.0.0.0:8000
