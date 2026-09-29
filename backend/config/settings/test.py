# Test runs: mocks on (inherited from base's defaults), fast password
# hashing, and Celery tasks run synchronously so a test can call a service
# function and immediately assert on what the outbox/task did, without a
# real worker running. No Sentry here, ever (CLAUDE.md section 4).
import tempfile

from .base import *  # noqa: F403

DEBUG = False

PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.MD5PasswordHasher",
]

CELERY_TASK_ALWAYS_EAGER = True
CELERY_TASK_EAGER_PROPAGATES = True

# Every test run writes its (encrypted) documents to a fresh throwaway
# directory, never to the dev media/ folder.
STORAGES["documents"]["OPTIONS"]["location"] = tempfile.mkdtemp(prefix="rightcar-test-documents-")  # noqa: F405

# A fixed key if the environment doesn't provide one, so tests never
# depend on a developer's .env.
FIELD_ENCRYPTION_KEY = FIELD_ENCRYPTION_KEY or "test-only-field-encryption-key"  # noqa: F405

# The real sign-in throttle (base.py) would trip across a test run, since
# every test signs someone in. Tests get a rate nobody reaches, and
# apps/accounts/tests/test_throttling.py checks the throttle itself.
REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"]["auth"] = "10000/min"  # noqa: F405
REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"]["assistant"] = "10000/min"  # noqa: F405

# Tests always use the mock assistant, even when a developer's .env has
# a real API key in it, so a test run never spends money or needs a
# network.
AI_ADAPTER = "mock"
ANTHROPIC_API_KEY = ""

# Fixed origins, so tests pass the same way whatever a developer's .env
# says (for example while it points at an HTTPS tunnel for phone testing,
# docs/runbooks/phone-testing.md).
FRONTEND_ORIGIN = "http://localhost:3000"
CORS_ALLOWED_ORIGINS = [FRONTEND_ORIGIN]
CSRF_TRUSTED_ORIGINS = [FRONTEND_ORIGIN]
WEBAUTHN_RP_ID = "localhost"
