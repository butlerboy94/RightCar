from django.apps import AppConfig


class DocumentsConfig(AppConfig):
    """Bill of sale and odometer disclosure: WeasyPrint rendering, private
    encrypted storage with short-lived presigned URLs, and the built-in
    e-signature flow with an audit trail (CLAUDE.md section 8)."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.documents"
