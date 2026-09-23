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

# Scheduled jobs for celery beat. Empty for now, build step 2 adds the
# deal expiration sweep here (apps/deals/tasks.py), and step 4 adds the
# outbox sender and reconciliation task.
app.conf.beat_schedule = {}
