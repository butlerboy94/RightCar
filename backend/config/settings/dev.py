# Local development: debug on, mocks on by default (real adapter names
# only get set in a real environment's env vars), permissive hosts.
import sentry_sdk

from .base import *  # noqa: F403

DEBUG = True
ALLOWED_HOSTS = ["*"]

# Real S3-compatible storage even in dev (Cloudflare R2 for the portfolio
# build, CLAUDE.md section 4), documents are never stored on local disk.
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
        "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage",
    },
}

if SENTRY_DSN:  # noqa: F405
    sentry_sdk.init(dsn=SENTRY_DSN, environment="development", traces_sample_rate=0.0)  # noqa: F405
