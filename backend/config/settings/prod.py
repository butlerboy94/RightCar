# Production: security headers for the FTC Safeguards Rule (CLAUDE.md
# section 8), S3-compatible storage (Cloudflare R2 for the portfolio
# deploy, D20), static files served by WhiteNoise, and Sentry whenever a
# DSN is set.
#
# Partners come from the adapter settings in base.py like everywhere
# else. The portfolio deploy runs on mocks on purpose (D20), which keeps
# is_demo_mode() true and the demo banner on every screen (section 17
# rule 14). Nothing here forces a real adapter.
import sentry_sdk
from django.core.exceptions import ImproperlyConfigured

from .base import *  # noqa: F403
from .base import ALLOWED_HOSTS as _BASE_ALLOWED_HOSTS

DEBUG = False

# Render puts its own hostname in RENDER_EXTERNAL_HOSTNAME. Adding it means
# the backend's own onrender.com address (health checks, /admin/) always
# works, on top of whatever ALLOWED_HOSTS lists.
_render_host = env("RENDER_EXTERNAL_HOSTNAME", default="")  # noqa: F405
ALLOWED_HOSTS = [*_BASE_ALLOWED_HOSTS, *([_render_host] if _render_host else [])]

# --- Security headers ---
SECURE_SSL_REDIRECT = True
# Render (and most hosts) end HTTPS at their own proxy and pass the
# request on as plain HTTP with X-Forwarded-Proto set. Without this,
# Django thinks every request is HTTP and SECURE_SSL_REDIRECT loops.
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
# The host's health check may call over plain HTTP. It's unauthenticated
# and returns no data (config/urls.py), so it doesn't need the redirect.
SECURE_REDIRECT_EXEMPT = [r"^healthz/$"]
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SECURE_HSTS_SECONDS = 60 * 60 * 24 * 365
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_HSTS_PRELOAD = True
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "same-origin"
X_FRAME_OPTIONS = "DENY"

# --- Static files (the admin's CSS and JS, the ops tools) ---
# WhiteNoise serves them straight from gunicorn, so no separate file
# server or bucket is needed. Right after SecurityMiddleware, as its docs
# say. collectstatic runs at image build time (backend/Dockerfile).
MIDDLEWARE = [  # noqa: F405
    MIDDLEWARE[0],  # noqa: F405
    "whitenoise.middleware.WhiteNoiseMiddleware",
    *MIDDLEWARE[1:],  # noqa: F405
]

# Cloudflare R2 (D20) speaks the S3 API. Its region is always "auto".
_s3_options = {
    "bucket_name": STORAGE_BUCKET,  # noqa: F405
    "endpoint_url": STORAGE_ENDPOINT,  # noqa: F405
    "access_key": STORAGE_ACCESS_KEY,  # noqa: F405
    "secret_key": STORAGE_SECRET_KEY,  # noqa: F405
    "region_name": "auto",
}

STORAGES = {
    "default": {
        "BACKEND": "storages.backends.s3.S3Storage",
        "OPTIONS": _s3_options,
    },
    "staticfiles": {
        # Compressed, with hashed file names so browsers can cache them
        # forever and still get a new file after every deploy.
        "BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage",
    },
    # Handoff documents, already encrypted by apps.core.encryption before
    # they reach here (CLAUDE.md D14). Private: no public ACL, no
    # public URLs, only ever read back through apps/documents/storage.py.
    "documents": {
        "BACKEND": "storages.backends.s3.S3Storage",
        "OPTIONS": {
            **_s3_options,
            "location": "documents",
            "default_acl": None,
            "file_overwrite": False,
        },
    },
}

# Fail at startup, not on the first deal that needs them. Skipped while
# the Docker image is being built: collectstatic loads these settings
# with no secrets available, on purpose (they must never be baked into
# an image, see backend/Dockerfile).
if not env.bool("BUILDING_IMAGE", default=False):  # noqa: F405
    if not FIELD_ENCRYPTION_KEY:  # noqa: F405
        raise ImproperlyConfigured("FIELD_ENCRYPTION_KEY must be set in production.")
    if SECRET_KEY == "insecure-dev-key-change-me":  # noqa: F405
        raise ImproperlyConfigured("DJANGO_SECRET_KEY must be set in production.")
    # The webhook endpoints are public, and base.py's fallback for this
    # secret is written in the (public) repo. Anyone who knows it could
    # sign a fake "funds held" or "identity approved" webhook, so a
    # deployed environment must always have its own (render.yaml
    # generates one).
    if MOCK_WEBHOOK_SECRET == "mock-webhook-secret-for-local-dev":  # noqa: F405
        raise ImproperlyConfigured("MOCK_WEBHOOK_SECRET must be set in production.")
    if not FRONTEND_ORIGIN.startswith("https://"):  # noqa: F405
        raise ImproperlyConfigured("FRONTEND_ORIGIN must be the app's https:// address in production.")
    if not (STORAGE_BUCKET and STORAGE_ENDPOINT and STORAGE_ACCESS_KEY and STORAGE_SECRET_KEY):  # noqa: F405
        raise ImproperlyConfigured("The STORAGE_* settings (Cloudflare R2) must be set in production.")

if SENTRY_DSN:  # noqa: F405
    sentry_sdk.init(dsn=SENTRY_DSN, environment="production", traces_sample_rate=0.1)  # noqa: F405
