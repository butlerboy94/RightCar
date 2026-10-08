# python:3.12-slim, not Alpine. WeasyPrint needs OS-level C libraries
# (Pango, Cairo, libffi, GDK-Pixbuf, and HarfBuzz-Subset for font
# subsetting, which newer WeasyPrint versions warn will become required)
# that only resolve cleanly on Debian.
# `pip install weasyprint` succeeds without them and then PDF generation
# fails at runtime, so they are installed before any pip install runs.
# See CLAUDE.md section 4 for the full explanation. Never move this image
# to a platform without apt (Alpine, Lambda).
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    libpango-1.0-0 \
    libpangocairo-1.0-0 \
    libharfbuzz-subset0 \
    libcairo2 \
    libgdk-pixbuf-2.0-0 \
    libffi-dev \
    shared-mime-info \
    fonts-liberation \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# pyproject.toml declares itself as an installable package (see
# tool.setuptools.packages.find) so `pip install .` can find apps/ and
# config/, which means the full source has to be present before install
# runs. Simpler and more reliable than a two-layer copy trick here, at
# the cost of Docker re-running pip install on every code change.
COPY . .
RUN pip install --upgrade pip && pip install ".[dev]"

# The admin's CSS and JS, gathered into staticfiles/ for WhiteNoise to
# serve in production (config/settings/prod.py). Done at build time with
# no secrets in the image: BUILDING_IMAGE tells prod.py to skip its
# "every secret is set" checks for this one command, and the throwaway
# secret key below only exists while it runs. Local dev bind-mounts the
# source over /app and uses runserver, which serves static files itself.
RUN BUILDING_IMAGE=1 DJANGO_SECRET_KEY=collectstatic-only DJANGO_SETTINGS_MODULE=config.settings.prod \
    python manage.py collectstatic --noinput

EXPOSE 8000

# Production start: migrations, the Maryland rules, then gunicorn
# (bin/start-web.sh). docker-compose.yml overrides this with runserver,
# and the Celery services with their own commands.
CMD ["sh", "bin/start-web.sh"]
