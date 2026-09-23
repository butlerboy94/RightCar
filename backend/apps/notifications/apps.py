from django.apps import AppConfig


class NotificationsConfig(AppConfig):
    """SMS, email, and in-app messages, behind adapters (console mock
    until Twilio and a transactional email provider are chosen, CLAUDE.md
    section 4)."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.notifications"
