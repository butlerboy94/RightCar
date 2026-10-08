# Celery app for the transactional outbox, webhook processing, PDF
# generation, and scheduled work like deal expiration (CLAUDE.md section
# 5.3). Started with `celery -A config worker` and `celery -A config beat`.
import os

from celery import Celery
from celery.schedules import crontab

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.dev")

app = Celery("rightcar")
# Reads every CELERY_* setting from the active Django settings module,
# so broker/backend config lives in one place (config/settings/base.py).
app.config_from_object("django.conf:settings", namespace="CELERY")
# Finds tasks.py in every installed app automatically.
app.autodiscover_tasks()

# Scheduled jobs for celery beat. outbox.enqueue() also triggers an
# immediate sweep via transaction.on_commit for low latency, this
# periodic run is the safety net that picks back up anything a crashed
# worker left pending (CLAUDE.md section 5.3). The deal expiration sweep
# lands here too once per-state timeouts are decided (CLAUDE.md section
# 18).
app.conf.beat_schedule = {
    "sweep-outbox": {
        "task": "apps.integrations.tasks.sweep_outbox",
        "schedule": 10.0,  # seconds
    },
    # CLAUDE.md section 7 rule 7, docs/runbooks/reconciliation.md. Early
    # morning (CELERY_TIMEZONE), so ops starts the day with the results.
    # CLAUDE.md D18: releases deals whose inspection window ended. Every
    # 5 minutes, so a release is never more than a few minutes late.
    "release-due-deals": {
        "task": "apps.deals.tasks.release_due_deals",
        "schedule": 300.0,  # seconds
    },
    "reconcile-escrow": {
        "task": "apps.payments.tasks.reconcile_escrow",
        "schedule": crontab(hour=6, minute=0),
    },
}
