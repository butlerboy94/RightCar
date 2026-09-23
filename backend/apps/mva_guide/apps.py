from django.apps import AppConfig


class MvaGuideConfig(AppConfig):
    """Everything Maryland-specific: the rules engine and the buyer's
    titling and registration checklist. Isolated from deal logic so state
    rules can change without touching the state machine. Every fee and
    requirement needs a source URL and an effective date, no source, no
    rule (CLAUDE.md section 10)."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.mva_guide"
