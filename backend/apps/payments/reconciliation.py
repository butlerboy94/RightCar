# Daily reconciliation (CLAUDE.md section 7 rule 7): checks that our
# money records agree with each other, and flags anything that doesn't
# as a ReconciliationIssue for ops (docs/runbooks/reconciliation.md).
# It never fixes anything itself. A money difference always needs a
# person to work out why before anything changes.
#
# What it checks today, all from our own records:
# - the ledger as a whole sums to zero,
# - each deal's escrow_held and seller_payable balances match its state
#   (money is held from funded until close or refund, and nothing before
#   or after),
# - every request to the escrow partner was confirmed within an hour,
# - every confirmation the escrow partner sent actually moved the deal.
#
# TODO(verify, CLAUDE.md section 18): the comparison with the escrow
# partner's own records waits on a real partner. The escrow adapter has
# no way to list what the partner holds yet, and the mock would only
# echo our own rows back. Add that check here when the adapter can.
import datetime

from django.db.models import Q, Sum
from django.utils import timezone

from apps.core.money import format_cents
from apps.deals.models import Deal
from apps.deals.states import DealState

from . import ledger
from .models import (
    EscrowTransactionKind,
    EscrowTransactionStatus,
    LedgerEntry,
    ReconciliationIssue,
    ReconciliationIssueKind,
)

# States in which the buyer's money sits in escrow, per the postings in
# ledger.py: post_funding at funded, settle_escrow at closed or refunded.
# funds_released is included because the ledger settles at close, a
# moment later (the deals.close outbox message).
HELD_STATES = frozenset(
    {
        DealState.FUNDED,
        DealState.DOCUMENTS_SIGNED,
        DealState.HANDOFF_CONFIRMED,
        DealState.DISPUTED,
        DealState.FUNDS_RELEASED,
    }
)

# How long the escrow partner gets to confirm a request before ops hears
# about it. The mock confirms in seconds. A real wire can take a business
# day, so revisit this with the real partner.
CONFIRMATION_DEADLINE = datetime.timedelta(hours=1)
# How long after a confirmation the deal should have moved. Processing
# takes seconds, this only avoids flagging one that's mid-flight.
APPLY_DEADLINE = datetime.timedelta(minutes=10)

# Where a deal should have moved once each kind of confirmation arrived.
# A deal still in one of these states afterwards didn't move.
_NOT_YET_APPLIED: dict[str, set[str]] = {
    EscrowTransactionKind.FUNDING: {DealState.TERMS_AGREED},
    EscrowTransactionKind.RELEASE: {DealState.HANDOFF_CONFIRMED, DealState.DISPUTED},
    EscrowTransactionKind.REFUND: {DealState.FUNDED, DealState.DISPUTED},
}


def _flag(*, kind: str, summary: str, details: dict, now: datetime.datetime, deal: Deal | None = None) -> ReconciliationIssue:
    """Records an issue, or refreshes the open one for the same deal and
    kind, so a problem that lasts a week is one row seen seven times."""
    issue = ReconciliationIssue.objects.filter(deal=deal, kind=kind, resolved_at__isnull=True).first()
    if issue is None:
        return ReconciliationIssue.objects.create(
            deal=deal, kind=kind, summary=summary, details=details, last_seen_at=now
        )
    issue.summary = summary
    issue.details = details
    issue.last_seen_at = now
    issue.save(update_fields=["summary", "details", "last_seen_at", "updated_at"])
    return issue


def _check_ledger_total(now: datetime.datetime) -> list[ReconciliationIssue]:
    total = LedgerEntry.objects.aggregate(total=Sum("amount_cents"))["total"] or 0
    if total == 0:
        return []
    return [
        _flag(
            kind=ReconciliationIssueKind.LEDGER_UNBALANCED,
            summary=f"All ledger entries together add up to {total} cents instead of zero.",
            details={"total_cents": total},
            now=now,
        )
    ]


def _check_deal_balances(deal: Deal, now: datetime.datetime) -> list[ReconciliationIssue]:
    terms = deal.terms_versions.first()
    expected_escrow, expected_payable = 0, 0
    if deal.state in HELD_STATES and terms is not None:
        expected_escrow = terms.total_due_from_buyer_cents
        expected_payable = -(terms.price_cents - terms.seller_fee_cents)
    actual_escrow = ledger.get_balance_cents(ledger.escrow_held_account_code(deal))
    actual_payable = ledger.get_balance_cents(ledger.seller_payable_account_code(deal))
    if (actual_escrow, actual_payable) == (expected_escrow, expected_payable):
        return []
    return [
        _flag(
            deal=deal,
            kind=ReconciliationIssueKind.ESCROW_BALANCE_MISMATCH,
            summary=(
                f"In state '{deal.state}', escrow should hold {format_cents(expected_escrow)} but the ledger "
                f"shows {format_cents(actual_escrow)}."
            ),
            details={
                "state": deal.state,
                "expected_escrow_held_cents": expected_escrow,
                "actual_escrow_held_cents": actual_escrow,
                "expected_seller_payable_cents": expected_payable,
                "actual_seller_payable_cents": actual_payable,
            },
            now=now,
        )
    ]


def _check_escrow_transactions(deal: Deal, now: datetime.datetime) -> list[ReconciliationIssue]:
    found = []
    for txn in deal.escrow_transactions.all():
        if txn.status == EscrowTransactionStatus.PENDING and txn.created_at < now - CONFIRMATION_DEADLINE:
            found.append(
                _flag(
                    deal=deal,
                    kind=ReconciliationIssueKind.ESCROW_CONFIRMATION_OVERDUE,
                    summary=(
                        f"The {txn.get_kind_display().lower()} request sent {txn.created_at:%Y-%m-%d %H:%M} UTC "
                        "hasn't been confirmed by the escrow partner."
                    ),
                    details={"escrow_transaction_id": str(txn.id), "kind": txn.kind},
                    now=now,
                )
            )
        elif (
            txn.status == EscrowTransactionStatus.COMPLETED
            and txn.completed_at is not None
            and txn.completed_at < now - APPLY_DEADLINE
            and deal.state in _NOT_YET_APPLIED[txn.kind]
        ):
            found.append(
                _flag(
                    deal=deal,
                    kind=ReconciliationIssueKind.ESCROW_CONFIRMED_NOT_APPLIED,
                    summary=(
                        f"The escrow partner confirmed the {txn.get_kind_display().lower()}, but the deal is "
                        f"still '{deal.state}'."
                    ),
                    details={"escrow_transaction_id": str(txn.id), "kind": txn.kind, "state": deal.state},
                    now=now,
                )
            )
    return found


def reconcile(now: datetime.datetime | None = None) -> list[ReconciliationIssue]:
    """Runs every check and returns the issues found this time (new or
    already open). Deals with no money activity are skipped: nothing
    can be wrong with money that never moved."""
    now = now or timezone.now()
    found = _check_ledger_total(now)
    deals = Deal.objects.filter(
        Q(state__in=HELD_STATES) | Q(escrow_transactions__isnull=False) | Q(ledger_transactions__isnull=False)
    ).distinct()
    for deal in deals:
        found += _check_deal_balances(deal, now)
        found += _check_escrow_transactions(deal, now)
    return found
