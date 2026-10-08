# Settings shared by every environment: installed apps, middleware,
# database and cache wiring, and every value listed in CLAUDE.md section
# 14 (environment variables). dev.py / test.py / prod.py import this and
# override only what actually differs per environment.
from pathlib import Path
from typing import Any

import environ

BASE_DIR = Path(__file__).resolve().parent.parent.parent

env = environ.Env()
# Local, non-Docker development can keep secrets in backend/.env. Docker
# Compose and CI inject real environment variables directly, so a missing
# file here is fine, not an error.
env_file = BASE_DIR / ".env"
if env_file.exists():
    environ.Env.read_env(str(env_file))

SECRET_KEY = env("DJANGO_SECRET_KEY", default="insecure-dev-key-change-me")
ALLOWED_HOSTS = env.list("ALLOWED_HOSTS", default=["localhost", "127.0.0.1"])

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    # Third party
    "rest_framework",
    "drf_spectacular",
    "corsheaders",
    "storages",
    # RightCar apps. Every app lives under apps/ (CLAUDE.md section 12).
    # Registered up front so later build steps only need to add files
    # inside these packages, not touch this list.
    "apps.core",
    "apps.accounts",
    "apps.identity",
    "apps.vehicles",
    "apps.deals",
    "apps.payments",
    "apps.documents",
    "apps.mva_guide",
    "apps.integrations",
    "apps.notifications",
    "apps.assistant",
    "apps.ops",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        # APP_DIRS finds each app's templates/ directory, which is where
        # apps/documents/templates/documents/ (bill of sale, odometer
        # disclosure) will live once build step 5 adds them.
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

DATABASES = {
    "default": env.db(
        "DATABASE_URL", default="postgres://rightcar:rightcar@localhost:5432/rightcar"
    ),
}

# Our own user model (apps/accounts/models.py): email login, no
# usernames, passwordless for customers (CLAUDE.md D8, D16).
AUTH_USER_MODEL = "accounts.User"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# Maryland only in v1 (CLAUDE.md section 2), so Eastern time everywhere.
LANGUAGE_CODE = "en-us"
TIME_ZONE = "America/New_York"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# --- Redis: Celery broker and result backend (CLAUDE.md section 4) ---
REDIS_URL = env("REDIS_URL", default="redis://localhost:6379/0")
CELERY_BROKER_URL = REDIS_URL
CELERY_RESULT_BACKEND = REDIS_URL
CELERY_ACCEPT_CONTENT = ["json"]
CELERY_TASK_SERIALIZER = "json"
CELERY_RESULT_SERIALIZER = "json"
CELERY_TIMEZONE = TIME_ZONE

# --- Django REST Framework ---
REST_FRAMEWORK: dict[str, Any] = {
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework.authentication.SessionAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.IsAuthenticated",
    ],
    # Turns service-layer errors (a guard refusing a transition, a
    # document that can't be signed yet) into plain-language 4xx
    # responses instead of 500s, see apps/core/api.py.
    "EXCEPTION_HANDLER": "apps.core.api.exception_handler",
    # Scoped throttles on every endpoint that checks a code or a passkey
    # assertion, so nobody can brute-force a 6-digit code. Endpoints opt
    # in with throttle_scope = "auth".
    "DEFAULT_THROTTLE_CLASSES": [
        "rest_framework.throttling.ScopedRateThrottle",
    ],
    "DEFAULT_THROTTLE_RATES": {
        "auth": env("AUTH_THROTTLE_RATE", default="20/min"),
        # The AI assistant (apps/assistant), where every question costs
        # money once the real client is on.
        "assistant": env("AI_THROTTLE_RATE", default="10/min"),
    },
}

# Feeds openapi-typescript -> frontend/lib/api/schema.d.ts via `make types`
# (CLAUDE.md section 5.8). Never hand-write frontend API types.
SPECTACULAR_SETTINGS = {
    "TITLE": "RightCar API",
    "DESCRIPTION": "Internal API for the RightCar deal workflow.",
    "VERSION": "0.1.0",
    "SERVE_INCLUDE_SCHEMA": False,
    # The schema itself has no user data in it, and `make types` needs to
    # fetch it unauthenticated. Every other endpoint keeps the default
    # IsAuthenticated from REST_FRAMEWORK above.
    "SERVE_PERMISSIONS": ["rest_framework.permissions.AllowAny"],
    # One stable TypeScript name per choice set, instead of names the
    # generator derives from whichever field it met first.
    "ENUM_NAME_OVERRIDES": {
        "DealRoleEnum": "apps.deals.models.DealRole",
        "DealStateEnum": "apps.deals.states.DealState",
        "OdometerStatusEnum": "apps.deals.models.OdometerStatus",
        "FundingStatusEnum": ["not_started", "pending", "completed"],
    },
}

# --- CORS / passkeys: the frontend origin is the one source of truth for
# both (CLAUDE.md section 14) ---
FRONTEND_ORIGIN = env("FRONTEND_ORIGIN", default="http://localhost:3000")
CORS_ALLOWED_ORIGINS = [FRONTEND_ORIGIN]
CORS_ALLOW_CREDENTIALS = True
# The browser only ever talks to the frontend origin, which proxies /api
# and /documents to Django (CLAUDE.md D15), so a CSRF-checked request's
# Origin header is the frontend's, not Django's own host.
CSRF_TRUSTED_ORIGINS = [FRONTEND_ORIGIN]
# Behind the Next.js proxy, the Host Django sees would be the internal
# one (backend:8000). The proxy forwards the real one in X-Forwarded-Host.
USE_X_FORWARDED_HOST = True

# WebAuthn relying party. WEBAUTHN_RP_ID must be the bare domain (no
# scheme, no port), see apps/accounts/passkeys.py once it exists.
WEBAUTHN_RP_ID = env("WEBAUTHN_RP_ID", default="localhost")
WEBAUTHN_RP_NAME = "RightCar"

# --- Field-level encryption for sensitive fields we do keep (CLAUDE.md
# section 8), used by apps/core/encryption.py ---
FIELD_ENCRYPTION_KEY = env("FIELD_ENCRYPTION_KEY", default="")

# --- Fees. Never hardcode these anywhere else (CLAUDE.md section 7) ---
BUYER_FEE_CENTS = env.int("BUYER_FEE_CENTS", default=9900)
SELLER_FEE_CENTS = env.int("SELLER_FEE_CENTS", default=9900)

# --- Deal rules the owner set (CLAUDE.md D18, D19). Read only through
# apps/deals/rules.py, like the fees above. ---
# After both confirm the handoff, the buyer has this long to report a
# problem. If they don't, escrow releases the money to the seller on its
# own. Locked into each DealTerms version when it's proposed, so changing
# it never changes a deal someone already agreed to.
INSPECTION_WINDOW_HOURS = env.int("INSPECTION_WINDOW_HOURS", default=48)
# How many identity checks a person gets on one deal when the provider
# asks for another try (a blurry photo, say). Running out cancels the deal.
IDENTITY_MAX_ATTEMPTS = env.int("IDENTITY_MAX_ATTEMPTS", default=3)

# Signs the simulated webhooks the mock identity and escrow partners send
# (apps/integrations/webhooks/ingest.py). A real secret in any deployed
# environment, since the webhook endpoints are public (CLAUDE.md section
# 8: webhook signatures are always verified, secrets live in env vars).
MOCK_WEBHOOK_SECRET = env("MOCK_WEBHOOK_SECRET", default="mock-webhook-secret-for-local-dev")

# --- Adapter selection (CLAUDE.md section 4 and D10). Business logic
# never imports a provider directly, it asks a factory function for
# whichever adapter is selected here. ---
IDENTITY_ADAPTER = env("IDENTITY_ADAPTER", default="mock")
TITLE_ADAPTER = env("TITLE_ADAPTER", default="mock")
ESCROW_ADAPTER = env("ESCROW_ADAPTER", default="mock")
ESIGN_ADAPTER = env("ESIGN_ADAPTER", default="builtin")
SMS_ADAPTER = env("SMS_ADAPTER", default="console")
EMAIL_ADAPTER = env("EMAIL_ADAPTER", default="console")
AI_ADAPTER = env("AI_ADAPTER", default="mock")
ANTHROPIC_API_KEY = env("ANTHROPIC_API_KEY", default="")
# The Claude model the real assistant client uses (apps/assistant/client.py).
# Sonnet 5.5 matched Opus 5.5 on every test question for about a third of
# the cost, in about a third of the time, see docs/BUILD_LOG.md (2026-10-02).
AI_MODEL = env("AI_MODEL", default="claude-sonnet-5-5")
# How much the model thinks before answering: "low", "medium", "high",
# "xhigh", or "max". More effort follows the rules more carefully and
# costs more per question.
AI_EFFORT = env("AI_EFFORT", default="medium")

# --- S3-compatible object storage (Cloudflare R2 for portfolio, AWS S3 at
# launch), used for encrypted document storage (CLAUDE.md section 8) ---
STORAGE_BUCKET = env("STORAGE_BUCKET", default="")
STORAGE_ENDPOINT = env("STORAGE_ENDPOINT", default="")
STORAGE_ACCESS_KEY = env("STORAGE_ACCESS_KEY", default="")
STORAGE_SECRET_KEY = env("STORAGE_SECRET_KEY", default="")

# Where signed and unsigned handoff documents are written, read only
# through apps/documents/storage.py. Every file is encrypted by
# apps.core.encryption before it is written, so the backend only ever
# holds ciphertext (CLAUDE.md D14). Local disk by default (dev, tests),
# prod.py points it at S3-compatible object storage.
DOCUMENT_STORAGE_ROOT = BASE_DIR / "media" / "documents"
STORAGES: dict[str, dict[str, Any]] = {
    "default": {
        "BACKEND": "django.core.files.storage.FileSystemStorage",
    },
    "staticfiles": {
        "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage",
    },
    "documents": {
        "BACKEND": "django.core.files.storage.FileSystemStorage",
        "OPTIONS": {"location": DOCUMENT_STORAGE_ROOT},
    },
}

# --- Sentry. DSN is read here, but sentry_sdk.init() only runs in dev.py
# and prod.py, never in test.py (CLAUDE.md section 4: "every environment
# except test") ---
SENTRY_DSN = env("SENTRY_DSN", default="")
