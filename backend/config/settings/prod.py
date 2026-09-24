# Production: security headers for the FTC Safeguards Rule (CLAUDE.md
# section 8), real S3-compatible storage, and Sentry always on.
import sentry_sdk
from django.core.exceptions import ImproperlyConfigured

from .base import *  # noqa: F403

DEBUG = False

# --- Security headers ---
SECURE_SSL_REDIRECT = True
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SECURE_HSTS_SECONDS = 60 * 60 * 24 * 365
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_HSTS_PRELOAD = True
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "same-origin"
X_FRAME_OPTIONS = "DENY"

STORAGES = {
    "default": {
        "BACKEND": "storages.backends.s3.S3Storage",
        "OPTIONS": {
            "bucket_name": STORAGE_BUCKET,  # noqa: F405
            "endpoint_url": STORAGE_ENDPOINT,  # noqa: F405
            "access_key": STORAGE_ACCESS_KEY,  # noqa: F405
            "secret_key": STORAGE_SECRET_KEY,  # noqa: F405
        },
    },
    "staticfiles": {
        "BACKEND": "django.contrib.staticfiles.storage.ManifestStaticFilesStorage",
    },
    # Handoff documents, already encrypted by apps.core.encryption before
    # they reach here (CLAUDE.md D14). Private: no public ACL, no
    # public URLs, only ever read back through apps/documents/storage.py.
    "documents": {
        "BACKEND": "storages.backends.s3.S3Storage",
        "OPTIONS": {
            "bucket_name": STORAGE_BUCKET,  # noqa: F405
            "endpoint_url": STORAGE_ENDPOINT,  # noqa: F405
            "access_key": STORAGE_ACCESS_KEY,  # noqa: F405
            "secret_key": STORAGE_SECRET_KEY,  # noqa: F405
            "location": "documents",
            "default_acl": None,
            "file_overwrite": False,
        },
    },
}

# Documents and sensitive fields can't be stored without an encryption
# key, fail at startup rather than on the first deal that needs one.
if not FIELD_ENCRYPTION_KEY:  # noqa: F405
    raise ImproperlyConfigured("FIELD_ENCRYPTION_KEY must be set in production.")

if SENTRY_DSN:  # noqa: F405
    sentry_sdk.init(dsn=SENTRY_DSN, environment="production", traces_sample_rate=0.1)  # noqa: F405
