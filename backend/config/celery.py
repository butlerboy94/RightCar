# Celery app for the transactional outbox, webhook processing, PDF
# generation, and scheduled work like deal expiration (CLAUDE.md section
# 5.3). Started with `celery -A config worker` and `celery -A config beat`.
import os

from celery import Celery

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
# 18), and step 3's reconciliation task once a real escrow partner exists.
app.conf.beat_schedule = {
    "sweep-outbox": {
        "task": "apps.integrations.tasks.sweep_outbox",
        "schedule": 10.0,  # seconds
    },
}
