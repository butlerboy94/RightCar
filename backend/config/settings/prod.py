# Production: security headers for the FTC Safeguards Rule (CLAUDE.md
# section 8), real S3-compatible storage, and Sentry always on.
import sentry_sdk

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
}

if SENTRY_DSN:  # noqa: F405
    sentry_sdk.init(dsn=SENTRY_DSN, environment="production", traces_sample_rate=0.1)  # noqa: F405
