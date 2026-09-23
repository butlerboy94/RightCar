# Test runs: mocks on (inherited from base's defaults), fast password
# hashing, and Celery tasks run synchronously so a test can call a service
# function and immediately assert on what the outbox/task did, without a
# real worker running. No Sentry here, ever (CLAUDE.md section 4).
from .base import *  # noqa: F403

DEBUG = False

PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.MD5PasswordHasher",
]

CELERY_TASK_ALWAYS_EAGER = True
CELERY_TASK_EAGER_PROPAGATES = True
