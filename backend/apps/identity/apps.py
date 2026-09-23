from django.apps import AppConfig


class IdentityConfig(AppConfig):
    """Identity verification for both parties, behind an adapter (mock or
    Persona). Stores only the provider's reference ID and result, never
    ID images (CLAUDE.md section 8, D10)."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.identity"
