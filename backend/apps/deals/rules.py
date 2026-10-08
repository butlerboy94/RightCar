# The deal rules the owner sets in settings, read in one place so no
# other file types a number (CLAUDE.md section 17 rule 9, the same way
# apps/payments/fees.py reads the fees).
from django.conf import settings


def get_inspection_window_hours() -> int:
    """How long the buyer has, after both confirm the handoff, to report
    a problem before the money releases to the seller on its own
    (CLAUDE.md D18). Callers lock it into DealTerms, never read it for a
    deal that already has agreed terms."""
    return int(settings.INSPECTION_WINDOW_HOURS)


def get_identity_max_attempts() -> int:
    """How many identity checks one person gets on one deal (CLAUDE.md
    D19)."""
    return int(settings.IDENTITY_MAX_ATTEMPTS)
