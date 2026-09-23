from django.apps import AppConfig


class OpsConfig(AppConfig):
    """Internal tools for stuck, flagged, and disputed deals. Admin views
    only, every action still goes through transition(), never sets
    deal.state directly (CLAUDE.md section 5.1)."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.ops"
