from django.apps import AppConfig


class AccountsConfig(AppConfig):
    """Users, roles, and authentication: passkeys first, TOTP fallback,
    SMS last resort (CLAUDE.md D8), plus step-up auth for money actions."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.accounts"
