# Makes the Celery app available as `config.celery_app` so Celery finds it
# with `celery -A config`, and so shared_task-decorated functions can import
# it without a circular import back into settings.
from .celery import app as celery_app

__all__ = ("celery_app",)
