from django.apps import AppConfig


class IntegrationsConfig(AppConfig):
    """The transactional outbox and inbound webhook handling. External
    calls never happen inside a request handler or inside transition(),
    they go through OutboxMessage rows a Celery worker sends (CLAUDE.md
    section 5.3 and 5.4)."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.integrations"
