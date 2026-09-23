from django.apps import AppConfig


class AssistantConfig(AppConfig):
    """The AI explanation layer. Only ever explains structured data our
    own code produced, never reads contracts or invents a fee, law, or
    amount (CLAUDE.md section 9, D11)."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.assistant"
