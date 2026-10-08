# Why a deal needs a person to look at it. One place decides this, so the
# ops queue's filters (admin.py) and the reasons it shows on each deal
# always agree. Each reason has a runbook in docs/runbooks/.
#
# Nothing here changes a deal. It only reads.
import datetime

from django.db.models import Exists, Max, OuterRef, Q, QuerySet
from django.db.models.functions import Coalesce
from django.utils import timezone

from apps.deals.models import Deal
from apps.deals.states import TERMINAL_STATES, DealState
from apps.integrations.models import OutboxMessage, OutboxMessageStatus
from apps.payments.models import EscrowTransaction, EscrowTransactionStatus, ReconciliationIssue
from apps.payments.reconciliation import CONFIRMATION_DEADLINE

# A deal nobody has touched in this long gets a look. This is not the
# expiry timeout (CLAUDE.md section 18, still undecided), a stale deal
# is only shown to ops, never changed automatically.
STALE_AFTER = datetime.timedelta(days=3)

DISPUTED = "disputed"
VEHICLE_FLAGGED = "vehicle_flagged"
INTEGRATION_FAILED = "integration_failed"
ESCROW_WAITING = "escrow_waiting"
MONEY_MISMATCH = "money_mismatch"
RELEASE_OVERDUE = "release_overdue"
STALE = "stale"

# The inspection window ended this long ago and escrow still hasn't been
# asked to release (CLAUDE.md D18). The sweep runs every 5 minutes
# (config/celery.py), so an hour means it is failing on this deal.
RELEASE_OVERDUE_AFTER = datetime.timedelta(hours=1)

# (key, filter label, runbook), in the order ops should work through them.
QUEUES = [
    (MONEY_MISMATCH, "Money doesn't reconcile", "reconciliation.md"),
    (DISPUTED, "Disputed", "dispute.md"),
    (RELEASE_OVERDUE, "Automatic release overdue", "failed-integration.md"),
    (ESCROW_WAITING, "Waiting on escrow too long", "failed-integration.md"),
    (INTEGRATION_FAILED, "A background step failed", "failed-integration.md"),
    (VEHICLE_FLAGGED, "Vehicle check failed", "flagged-vehicle.md"),
    (STALE, f"No progress in {STALE_AFTER.days}+ days", "stuck-deal.md"),
]


def with_last_activity(queryset: QuerySet[Deal]) -> QuerySet[Deal]:
    """Adds last_activity: the newest event on the deal, or when it was
    created if it has none yet (create_deal() writes no event)."""
    return queryset.annotate(last_activity=Coalesce(Max("events__created_at"), "created_at"))


def _vehicle_flagged() -> Q:
    # The vehicle check ran (vin_decoded_at is set) but the deal couldn't
    # move on: guard_vehicle_verified refused it.
    return Q(state=DealState.PARTIES_VERIFIED, vin_decoded_at__isnull=False) & (
        Q(title_check_passed=False) | Q(has_lien=True) | Q(maryland_title=False) | Q(seller_name_matches_identity=False)
    )


def _release_overdue(now: datetime.datetime) -> Q:
    return Q(
        state=DealState.HANDOFF_CONFIRMED,
        release_due_at__lt=now - RELEASE_OVERDUE_AFTER,
        buyer_approved_release_at__isnull=True,
        auto_release_requested_at__isnull=True,
    )


def queue_filter(key: str, now: datetime.datetime | None = None) -> Q:
    """The condition for one queue. The stale queue needs the
    queryset to have gone through with_last_activity() first."""
    now = now or timezone.now()
    if key == DISPUTED:
        return Q(state=DealState.DISPUTED)
    if key == VEHICLE_FLAGGED:
        return _vehicle_flagged()
    if key == INTEGRATION_FAILED:
        return Q(Exists(OutboxMessage.objects.filter(deal=OuterRef("pk"), status=OutboxMessageStatus.FAILED)))
    if key == ESCROW_WAITING:
        return Q(
            Exists(
                EscrowTransaction.objects.filter(
                    deal=OuterRef("pk"),
                    status=EscrowTransactionStatus.PENDING,
                    created_at__lt=now - CONFIRMATION_DEADLINE,
                )
            )
        )
    if key == RELEASE_OVERDUE:
        return _release_overdue(now)
    if key == MONEY_MISMATCH:
        return Q(Exists(ReconciliationIssue.objects.filter(deal=OuterRef("pk"), resolved_at__isnull=True)))
    if key == STALE:
        return Q(last_activity__lt=now - STALE_AFTER) & ~Q(state__in=TERMINAL_STATES)
    raise ValueError(f"Unknown queue {key!r}")


def needs_attention_filter(now: datetime.datetime | None = None) -> Q:
    """Every queue at once. Needs with_last_activity() too."""
    condition = Q(pk__in=[])
    for key, _label, _runbook in QUEUES:
        condition |= queue_filter(key, now)
    return condition


def reasons(deal: Deal, now: datetime.datetime | None = None) -> list[str]:
    """Plain-words reasons this deal is in the queue, empty if it isn't."""
    now = now or timezone.now()
    found = []

    issues = deal.reconciliation_issues.filter(resolved_at__isnull=True).count()
    if issues:
        found.append(f"{issues} open reconciliation issue(s)")

    if deal.state == DealState.DISPUTED:
        event = deal.events.filter(event_type="deal_disputed").order_by("-created_at").first()
        reason = (event.data.get("reason") if event else "") or "no reason given"
        found.append(f"Disputed: {reason}")

    if Deal.objects.filter(_release_overdue(now), pk=deal.pk).exists():
        assert deal.release_due_at is not None, "the filter above requires it"
        found.append(f"The inspection window ended {deal.release_due_at:%Y-%m-%d %H:%M} and nothing was released")

    waiting = deal.escrow_transactions.filter(
        status=EscrowTransactionStatus.PENDING, created_at__lt=now - CONFIRMATION_DEADLINE
    )
    for txn in waiting:
        found.append(f"Escrow hasn't confirmed the {txn.get_kind_display().lower()} since {txn.created_at:%Y-%m-%d %H:%M}")

    for message in deal.outbox_messages.filter(status=OutboxMessageStatus.FAILED):
        found.append(f"Failed: {message.kind} ({message.last_error or 'no error recorded'})")

    if Deal.objects.filter(_vehicle_flagged(), pk=deal.pk).exists():
        problems = []
        if not deal.title_check_passed:
            problems.append("title check didn't pass")
        if deal.has_lien:
            problems.append("has a lien")
        if not deal.maryland_title:
            problems.append("not a Maryland title")
        if not deal.seller_name_matches_identity:
            problems.append("seller's name doesn't match their ID")
        found.append("Vehicle check failed: " + ", ".join(problems))

    if deal.state not in TERMINAL_STATES:
        last = deal.events.aggregate(last=Max("created_at"))["last"] or deal.created_at
        if last < now - STALE_AFTER:
            found.append(f"No progress in {(now - last).days} days")
    return found
