# apps.ops.attention: each reason a deal lands in the ops queue, and that
# the queue filter and the reasons shown always agree.
import datetime

import pytest
from django.utils import timezone

from apps.deals import services
from apps.deals.guards import GuardError
from apps.deals.models import Deal
from apps.deals.tests.builders import start_deal
from apps.integrations.models import OutboxMessage, OutboxMessageStatus
from apps.integrations.outbox import enqueue
from apps.ops import attention
from apps.payments.models import (
    EscrowTransaction,
    EscrowTransactionKind,
    ReconciliationIssue,
    ReconciliationIssueKind,
)

from .conftest import deal_at

pytestmark = pytest.mark.django_db


def queues_for(deal: Deal, now=None) -> set[str]:
    """Which queues the deal shows up in."""
    base = attention.with_last_activity(Deal.objects.filter(pk=deal.pk))
    return {key for key, _label, _runbook in attention.QUEUES if base.filter(attention.queue_filter(key, now)).exists()}


def in_any_queue(deal: Deal, now=None) -> bool:
    base = attention.with_last_activity(Deal.objects.filter(pk=deal.pk))
    return base.filter(attention.needs_attention_filter(now)).exists()


def test_a_deal_moving_along_needs_nothing():
    deal = deal_at("funded")
    assert attention.reasons(deal) == []
    assert queues_for(deal) == set()
    assert not in_any_queue(deal)


def test_disputed_shows_the_reason():
    deal = services.dispute_deal(deal=deal_at("funded"), reason="Car won't start")
    assert queues_for(deal) == {attention.DISPUTED}
    assert "Disputed: Car won't start" in attention.reasons(deal)
    assert in_any_queue(deal)


def test_failed_vehicle_check_says_what_failed():
    deal = deal_at("parties_verified")
    with pytest.raises(GuardError):
        services.verify_vehicle(
            deal=deal, title_check_passed=True, has_lien=True, maryland_title=True, seller_name_matches_identity=False
        )
    deal.refresh_from_db()
    assert queues_for(deal) == {attention.VEHICLE_FLAGGED}
    reason = next(r for r in attention.reasons(deal) if r.startswith("Vehicle check failed"))
    assert "has a lien" in reason and "doesn't match" in reason and "title check" not in reason


def test_a_failed_outbox_message_is_flagged_with_its_error():
    deal = deal_at("terms_agreed")
    message = enqueue(deal=deal, kind="escrow.create_funding_transaction", payload={})
    OutboxMessage.objects.filter(pk=message.pk).update(status=OutboxMessageStatus.FAILED, last_error="timeout")
    assert queues_for(deal) == {attention.INTEGRATION_FAILED}
    assert "Failed: escrow.create_funding_transaction (timeout)" in attention.reasons(deal)


def test_escrow_waiting_only_after_the_deadline():
    deal = deal_at("terms_agreed")
    EscrowTransaction.objects.create(deal=deal, kind=EscrowTransactionKind.FUNDING, amount_cents=100)
    assert attention.ESCROW_WAITING not in queues_for(deal)

    later = timezone.now() + datetime.timedelta(hours=2)
    assert attention.ESCROW_WAITING in queues_for(deal, now=later)
    assert any(r.startswith("Escrow hasn't confirmed the funding") for r in attention.reasons(deal, now=later))


def test_open_reconciliation_issue_puts_the_deal_in_the_queue_until_resolved():
    deal = deal_at("funded")
    issue = ReconciliationIssue.objects.create(
        deal=deal, kind=ReconciliationIssueKind.ESCROW_BALANCE_MISMATCH, summary="x", last_seen_at=timezone.now()
    )
    assert queues_for(deal) == {attention.MONEY_MISMATCH}
    issue.resolved_at = timezone.now()
    issue.save()
    assert queues_for(deal) == set()


def test_stale_after_three_days_without_progress():
    deal = deal_at("terms_agreed")
    assert attention.STALE not in queues_for(deal)
    later = timezone.now() + attention.STALE_AFTER + datetime.timedelta(hours=1)
    assert queues_for(deal, now=later) == {attention.STALE}
    assert "No progress in 3 days" in attention.reasons(deal, now=later)


def test_a_new_deal_with_no_events_can_go_stale_too():
    deal = start_deal()
    assert not deal.events.exists()
    later = timezone.now() + attention.STALE_AFTER + datetime.timedelta(hours=1)
    assert attention.STALE in queues_for(deal, now=later)


def test_finished_deals_never_go_stale():
    deal = deal_at("closed")
    later = timezone.now() + datetime.timedelta(days=365)
    assert attention.STALE not in queues_for(deal, now=later)
    assert not any(r.startswith("No progress") for r in attention.reasons(deal, now=later))


def test_release_overdue_once_the_window_is_an_hour_past():
    deal = deal_at("handoff_confirmed")
    assert deal.release_due_at is not None
    assert attention.RELEASE_OVERDUE not in queues_for(deal)
    later = deal.release_due_at + attention.RELEASE_OVERDUE_AFTER + datetime.timedelta(minutes=1)
    assert attention.RELEASE_OVERDUE in queues_for(deal, now=later)
    assert any("inspection window ended" in reason for reason in attention.reasons(deal, now=later))
