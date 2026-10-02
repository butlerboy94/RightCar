# Scheduled money checks. Celery beat runs reconcile_escrow once a day
# (config/celery.py), ops can also run it on demand from the admin.
import logging

from celery import shared_task

from .reconciliation import reconcile

logger = logging.getLogger(__name__)


@shared_task
def reconcile_escrow() -> int:
    """Runs reconciliation and returns how many issues it found. Each one
    is logged as a warning too, so it reaches Sentry in production."""
    issues = reconcile()
    for issue in issues:
        logger.warning(
            "Reconciliation issue",
            extra={"issue_id": str(issue.id), "kind": issue.kind, "deal_id": str(issue.deal_id) if issue.deal_id else None},
        )
    return len(issues)
