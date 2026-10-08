# Scheduled work on deals (CLAUDE.md section 12). Celery beat runs these
# (config/celery.py).
#
# TODO(verify, CLAUDE.md section 18): no per-state timeout durations are
# defined anywhere yet, that is a product decision, not a code one. Once
# they're decided, add a sweep_expired_deals() task here that finds deals
# past their current state's timeout and calls services.expire_deal() for
# each, then register it in config/celery.py's beat_schedule.
import logging

from celery import shared_task
from django.utils import timezone

from . import services
from .models import Deal
from .states import DealState

logger = logging.getLogger(__name__)


@shared_task
def release_due_deals() -> int:
    """Asks escrow to release every deal whose inspection window ended
    with no release and no problem reported (CLAUDE.md D18). Returns how
    many it released. services.auto_release() re-checks each deal under
    its row lock, so this is safe to run as often as beat likes, and one
    deal failing never stops the others."""
    due = Deal.objects.filter(
        state=DealState.HANDOFF_CONFIRMED,
        release_due_at__lte=timezone.now(),
        buyer_approved_release_at__isnull=True,
        auto_release_requested_at__isnull=True,
    ).values_list("pk", flat=True)
    released = 0
    for deal_id in due:
        try:
            if services.auto_release(deal=Deal.objects.get(pk=deal_id)) is not None:
                released += 1
        except Exception:  # noqa: BLE001 - one bad deal must never stop the sweep
            # Shows in Sentry, and the ops queue lists the deal as
            # "release overdue" (apps/ops/attention.py).
            logger.exception("Automatic release failed", extra={"deal_id": str(deal_id)})
    return released
