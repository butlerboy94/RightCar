# The full outbox -> mock escrow adapter -> simulated webhook ->
# apps.deals.services pipeline for funding, release, and refund, plus
# proof a duplicate webhook delivery has no effect (CLAUDE.md section 16
# build step 4's definition of done).
import pytest

from apps.deals.models import Deal, DealTerms
from apps.deals.states import DealState
from apps.deals.tests.factories import SAMPLE_VIN, UserFactory
from apps.integrations.tests.helpers import drain_outbox
from apps.payments.models import EscrowTransaction, EscrowTransactionKind, EscrowTransactionStatus
from apps.payments.services import (
    handle_escrow_webhook,
    initiate_funding,
    request_refund,
    request_release,
)

pytestmark = pytest.mark.django_db


def make_funded_deal():
    buyer = UserFactory()
    deal = Deal.objects.create(created_by=buyer, vin=SAMPLE_VIN, asking_price_cents=2_500_000)
    terms = DealTerms.objects.create(
        deal=deal,
        version=1,
        price_cents=2_500_000,
        buyer_fee_cents=9_900,
        seller_fee_cents=9_900,
        inspection_window_hours=48,
        # guard_funded requires both, skipping either reproduces a real
        # bug this fixture hit once: the deal silently never advances
        # and the only trace is InboundWebhook.processing_error.
        accepted_by_buyer_at="2026-01-01T00:00:00Z",
        accepted_by_seller_at="2026-01-01T00:00:00Z",
    )
    deal.state = DealState.TERMS_AGREED
    deal.save(update_fields=["state"])
    initiate_funding(deal=deal, terms=terms)
    drain_outbox()
    deal.refresh_from_db()
    return deal, terms


def test_initiate_funding_reaches_funded():
    deal, terms = make_funded_deal()
    assert deal.state == DealState.FUNDED
    assert deal.funded_amount_cents == terms.total_due_from_buyer_cents

    txn = EscrowTransaction.objects.get(deal=deal, kind=EscrowTransactionKind.FUNDING)
    assert txn.status == EscrowTransactionStatus.COMPLETED
    assert txn.provider_reference.startswith("mock-escrow-funding-")


def test_request_release_reaches_funds_released_then_closes_itself():
    deal, _terms = make_funded_deal()
    deal.state = DealState.HANDOFF_CONFIRMED
    # guard_funds_released checks both confirmed the handoff (D18).
    deal.buyer_confirmed_handoff_at = "2026-01-01T00:00:00Z"
    deal.seller_confirmed_handoff_at = "2026-01-01T00:00:00Z"
    deal.buyer_approved_release_at = "2026-01-01T00:00:00Z"
    deal.save(
        update_fields=["state", "buyer_confirmed_handoff_at", "seller_confirmed_handoff_at", "buyer_approved_release_at"]
    )

    request_release(deal=deal)
    drain_outbox()

    # funds_released queues "deals.close" (CLAUDE.md section 6.3: closing
    # is a system task), which the same drain delivers.
    deal.refresh_from_db()
    assert deal.state == DealState.CLOSED
    assert deal.events.filter(to_state=DealState.FUNDS_RELEASED).exists()


def test_request_refund_reaches_refunded():
    deal, _terms = make_funded_deal()

    request_refund(deal=deal)
    drain_outbox()

    deal.refresh_from_db()
    assert deal.state == DealState.REFUNDED


def test_duplicate_escrow_webhook_has_no_effect():
    deal, _terms = make_funded_deal()
    txn = EscrowTransaction.objects.get(deal=deal, kind=EscrowTransactionKind.FUNDING)
    completed_at_first = txn.completed_at

    handle_escrow_webhook(
        {
            "event_id": "evt_retry",
            "event_type": "funding.completed",
            "escrow_transaction_id": str(txn.id),
            "provider_reference": "should-be-ignored",
        }
    )

    txn.refresh_from_db()
    assert txn.completed_at == completed_at_first
    assert txn.provider_reference != "should-be-ignored"
