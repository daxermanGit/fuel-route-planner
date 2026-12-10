FROM python:3.14-slim-trixie

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# GeoDjango needs GDAL, GEOS and PROJ (Debian trixie: GDAL 3.10, GEOS 3.13, PROJ 9.6).
RUN apt-get update \
    && apt-get install -y --no-install-recommends binutils libproj-dev gdal-bin \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Production by default (Render builds this file as is); compose.yaml passes
# requirements/local.txt and runs scripts/start-dev.sh for development.
ARG REQUIREMENTS=requirements/production.txt
COPY requirements/ requirements/
RUN pip install -r ${REQUIREMENTS}

RUN useradd --create-home --uid 1000 app \
    && mkdir -p /app/staticfiles \
    && chown app:app /app /app/staticfiles
COPY --chown=app:app . .
USER app

EXPOSE 8000
CMD ["sh", "scripts/start-prod.sh"]
