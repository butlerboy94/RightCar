#!/bin/sh
# Starts the Django web service in production (render.yaml, CLAUDE.md D20).
#
# Migrations and the Maryland rules load here, before gunicorn starts,
# because Render's free web services can't run a separate pre-deploy
# command. Both are safe to run on every start: migrate skips what's
# applied, and the rules fixture uses fixed ids, so loading it again
# only refreshes the same rows (CLAUDE.md section 10).
set -e

python manage.py migrate --noinput
python manage.py loaddata maryland_v1

# Render tells the service which port to listen on in PORT. Two workers
# fit the free instance's memory. PDFs are made by the Celery worker,
# not here, so the web workers stay small.
exec gunicorn config.wsgi:application \
    --bind "0.0.0.0:${PORT:-8000}" \
    --workers "${WEB_CONCURRENCY:-2}" \
    --access-logfile -
