#!/bin/sh
# Starts Celery in production (render.yaml, CLAUDE.md D20): the worker
# and the beat scheduler in one process, so the portfolio deploy pays for
# one background worker instead of two.
#
# Beat sends the outbox sweep, the automatic release when an inspection
# window ends (D18), and the daily reconciliation (config/celery.py).
# Running it inside the worker (-B) is meant for exactly ONE worker
# instance, or every scheduled task is sent once per instance. The tasks
# lock their rows, so nothing happens twice, but it's wasted work. Before
# scaling the worker past one instance, split beat into its own service.
set -e

# The schedule file lives in /tmp: the container's disk is wiped on every
# deploy anyway, and beat rebuilds it from config/celery.py on start.
exec celery -A config worker -B \
    --loglevel info \
    --concurrency "${CELERY_CONCURRENCY:-2}" \
    --schedule /tmp/celerybeat-schedule
