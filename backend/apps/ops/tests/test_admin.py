# The ops screens, rendered for real (admin bugs only show up when the
# page actually renders, docs/BUILD_LOG.md build step 5). Covers: every
# page and filter loads, an action asks for a note before doing anything,
# the "Ops" group can do its job and nothing more, and the outbox and
# webhook recovery buttons.
import pytest
from django.contrib.admin.models import LogEntry
from django.urls import reverse

from apps.deals.states import DealState
from apps.deals.tests.factories import UserFactory
from apps.integrations.models import InboundWebhook, OutboxMessage, OutboxMessageStatus
from apps.integrations.outbox import enqueue
from apps.ops import attention
from apps.payments import ledger
from apps.payments.models import ReconciliationIssue

from .conftest import deal_at

pytestmark = pytest.mark.django_db

QUEUE = reverse("admin:ops_opsdeal_changelist")
ISSUES = reverse("admin:payments_reconciliationissue_changelist")


def change_url(deal):
    return reverse("admin:ops_opsdeal_change", args=[deal.pk])


def run_action(client, url, action, pks, note=None):
    """Posts an admin action the way the changelist does. With a note,
    also confirms it, like pressing the button on the confirmation page."""
    data = {"action": action, "_selected_action": [str(pk) for pk in pks]}
    if note is not None:
        data.update(apply="1", note=note)
    return client.post(url, data, follow=note is not None)


# --- Pages render ---


def test_queue_and_every_filter_render(ops_client):
    deal_at("funded")
    assert ops_client.get(QUEUE).status_code == 200
    for key in ["any", *[key for key, _label, _runbook in attention.QUEUES]]:
        assert ops_client.get(QUEUE, {"attention": key}).status_code == 200, key


def test_deal_page_shows_reasons_and_everything_behind_them(ops_client):
    from apps.deals import services

    deal = services.dispute_deal(deal=deal_at("funded"), reason="Keys missing")
    page = ops_client.get(change_url(deal)).content.decode()
    assert "Disputed: Keys missing" in page
    assert "deal_disputed" in page  # the event log inline
    assert "dispute.md" in page  # pointer to the runbook


# --- Actions ask first ---


def test_an_action_asks_for_a_note_before_doing_anything(ops_client):
    deal = deal_at("funded")
    response = run_action(ops_client, QUEUE, "open_dispute", [deal.pk])
    assert response.status_code == 200
    assert "The money stays in escrow" in response.content.decode()
    deal.refresh_from_db()
    assert deal.state == DealState.FUNDED

    run_action(ops_client, QUEUE, "open_dispute", [deal.pk], note="")
    deal.refresh_from_db()
    assert deal.state == DealState.FUNDED, "an empty note is sent back, not applied"


def test_a_confirmed_action_runs_and_is_logged_twice(ops_client, ops_user):
    deal = deal_at("funded")
    response = run_action(ops_client, QUEUE, "open_dispute", [deal.pk], note="Buyer called support.")
    assert response.status_code == 200
    deal.refresh_from_db()
    assert deal.state == DealState.DISPUTED
    assert deal.events.filter(event_type="deal_disputed", actor=ops_user).exists()
    assert LogEntry.objects.filter(user=ops_user, object_id=str(deal.pk)).exists()


def test_a_refused_action_says_why(ops_client):
    deal = deal_at("handoff_confirmed")
    response = run_action(ops_client, QUEUE, "refund_buyer", [deal.pk], note="Refund.")
    assert "Open a dispute first" in response.content.decode()
    deal.refresh_from_db()
    assert deal.state == DealState.HANDOFF_CONFIRMED


def test_money_actions_take_one_deal_at_a_time(ops_client):
    first, second = deal_at("funded"), deal_at("funded")
    response = run_action(ops_client, QUEUE, "refund_buyer", [first.pk, second.pk], note="Both.")
    assert "Select exactly one" in response.content.decode()
    assert not first.escrow_transactions.exists() and not second.escrow_transactions.exists()


# --- Permissions ---


def test_ops_group_reads_but_never_edits(ops_client):
    deal = deal_at("funded")
    assert ops_client.get(reverse("admin:deals_deal_change", args=[deal.pk])).status_code == 200
    assert ops_client.get(reverse("admin:payments_ledgertransaction_changelist")).status_code == 200
    ops_client.post(reverse("admin:deals_deal_change", args=[deal.pk]), {"state": DealState.CLOSED})
    deal.refresh_from_db()
    assert deal.state == DealState.FUNDED
    # Accounts are not ops' business.
    assert ops_client.get(reverse("admin:accounts_user_changelist")).status_code == 403


def test_staff_outside_the_ops_group_cant_see_the_queue_or_act(client):
    client.force_login(UserFactory(is_staff=True))
    assert client.get(QUEUE).status_code == 403
    deal = deal_at("funded")
    client.post(QUEUE, {"action": "refund_buyer", "_selected_action": [str(deal.pk)], "apply": "1", "note": "x"})
    assert not deal.escrow_transactions.exists()


# --- Reconciliation ---


def test_run_reconciliation_then_resolve_with_a_note(ops_client, ops_user):
    deal = deal_at("funded")
    ledger.post_transaction(
        deal=deal, description="test", entries=[(ledger.escrow_held_account_code(deal), -100), ("misc", 100)]
    )
    assert ops_client.get(reverse("admin:payments_reconciliationissue_run")).status_code == 302, "GET never runs it"
    assert not ReconciliationIssue.objects.exists()

    response = ops_client.post(reverse("admin:payments_reconciliationissue_run"), follow=True)
    assert "1 issue(s) found" in response.content.decode()
    issue = ReconciliationIssue.objects.get()
    assert ops_client.get(reverse("admin:payments_reconciliationissue_change", args=[issue.pk])).status_code == 200
    assert deal.pk in {d.pk for d in attention.with_last_activity(type(deal).objects.all()).filter(attention.queue_filter(attention.MONEY_MISMATCH))}

    run_action(ops_client, ISSUES, "mark_resolved", [issue.pk], note="Test posting, reversed.")
    issue.refresh_from_db()
    assert (issue.resolved_by, issue.resolution_note) == (ops_user, "Test posting, reversed.")
    assert deal.events.filter(event_type="ops_note").exists()


# --- Outbox and webhook recovery ---


def test_retry_a_failed_outbox_message(ops_client, ops_user):
    message = enqueue(deal=deal_at("terms_agreed"), kind="no.such.kind", payload={})
    OutboxMessage.objects.filter(pk=message.pk).update(status=OutboxMessageStatus.FAILED, last_error="boom")
    run_action(ops_client, reverse("admin:integrations_outboxmessage_changelist"), "retry_failed", [message.pk])
    message.refresh_from_db()
    # Retried for real: the sweep ran it again, and it failed again for
    # the same reason (there's no handler for that kind).
    assert message.attempts == 1 and "No handler" in message.last_error
    assert LogEntry.objects.filter(user=ops_user, object_id=str(message.pk)).exists()


def test_reprocess_a_webhook_that_failed(ops_client):
    webhook = InboundWebhook.objects.create(
        provider="no_such_provider", event_id="evt_1", payload={}, processing_error="was broken"
    )
    url = reverse("admin:integrations_inboundwebhook_changelist")
    assert ops_client.get(url, {"status": "failed"}).status_code == 200
    response = run_action(ops_client, url, "reprocess", [webhook.pk])
    assert response.status_code == 302
    webhook.refresh_from_db()
    assert "No handler registered" in webhook.processing_error


def test_documents_open_for_ops_but_not_for_other_staff(ops_user):
    from apps.documents.storage import user_can_view_deal_documents

    deal = deal_at("funded")
    assert user_can_view_deal_documents(ops_user, deal)
    assert not user_can_view_deal_documents(UserFactory(is_staff=True), deal)
