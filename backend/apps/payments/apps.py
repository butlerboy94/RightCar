from django.apps import AppConfig


class PaymentsConfig(AppConfig):
    """Escrow (behind an adapter) and the double-entry ledger. Every money
    movement is a balanced LedgerTransaction, integer cents only, never a
    float (CLAUDE.md section 7)."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.payments"
