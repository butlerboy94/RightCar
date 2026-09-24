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

EXPOSE 8000

CMD ["gunicorn", "config.wsgi:application", "--bind", "0.0.0.0:8000"]
