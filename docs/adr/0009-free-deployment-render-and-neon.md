---
status: accepted
date: 2026-12-10
---

# Free demo deployment: Render web service + Neon PostgreSQL/PostGIS

## Context and Problem Statement

The assignment does not require a deployment, but a public URL lets reviewers try the API
without installing Docker. The budget is $0, ideally without a credit card. The app is a Docker
image with GDAL (about 100 MB of RAM in use) and needs PostgreSQL with PostGIS (about 10 MB of
data). Free tiers checked on 2026-12-10:

| Option | Cost / card | Limitation that matters here |
|---|---|---|
| Render free web service | $0, no card | 0.1 CPU, 512 MB; sleeps after 15 min idle (~1 min to wake); no pre-deploy command or shell |
| Render free Postgres | $0 | Deleted 30 days after creation |
| Neon free Postgres (PostGIS) | $0, no card | 1 GB; compute sleeps after 5 min (wakes in ~0.3 s); 100 CU-hours/month |
| Supabase free (PostGIS) | $0 | Paused after 7 idle days; direct connection IPv6-only |
| Railway | $5/month credit | 0.5 GB per service, credit can run out |
| Fly.io, Koyeb, Google Cloud Run, Northflank | Card required | - |
| Hugging Face Spaces (Docker) | Paid plan | - |

## Considered Options

* Render free web service + Neon free PostgreSQL
* Render free web service + Render free PostgreSQL
* Railway (app and database in one project)

## Decision Outcome

Chosen option: "Render + Neon", because both are free without a card, Neon does not expire or
pause for inactivity and supports PostGIS, and Render builds the existing Dockerfile from GitHub
with a `render.yaml` Blueprint.

* The Dockerfile now builds the production image by default (gunicorn, WhiteNoise for the admin
  CSS); `compose.yaml` builds the development variant.
* Render's free plan has no pre-deploy step, so `scripts/start-prod.sh` runs the idempotent setup
  on every start: migrations, cache table, one-time data import, `collectstatic`, then gunicorn
  with one worker and four threads.
* `config/settings/production.py` reads `DATABASE_URL` (Neon's direct connection string with
  `sslmode=require`), forces the PostGIS engine, trusts the platform's HTTPS proxy and adds
  Render's hostname to `ALLOWED_HOSTS`. `/healthz/` serves the platform health check.

Measured locally with the production image limited to 0.1 CPU and 512 MB (the Render free
plan's resources), against an empty database: first start 98 s (60 s of them importing the
58,000 rows); memory ~100 MB; new route 1.7-2.2 s (the CPU limit slows down processing the route
geometry, ~250 ms with a full CPU); repeated route ~160 ms.

### Consequences

* Good, because reviewers get a public URL at no cost, and CI plus Render use the same Dockerfile.
* Bad, because the first request after 15 idle minutes waits about a minute while Render wakes
  the service, and uncached requests take ~2 s on 0.1 CPU.
* Bad, because the free routing quota (2,000 routes/day) is shared by every visitor and the API
  has no authentication or rate limiting.
* Neutral, moving to a paid Render instance or another container host needs no code change.
