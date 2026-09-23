from django.apps import AppConfig


class CoreConfig(AppConfig):
    """Shared building blocks used by every other app: money helpers,
    field-level encryption, idempotency keys, and the base model. See
    CLAUDE.md section 12."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.core"
