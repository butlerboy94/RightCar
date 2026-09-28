# Service-layer behavior that isn't already covered by the full happy
# path in test_transitions.py: terms versioning, role validation, and the
# "wrong time or wrong person" checks every action does before touching
# anything (DealActionError).
import pytest

from apps.deals import services
from apps.deals.models import DealRole
from apps.deals.services import DealActionError
from apps.deals.states import DealState
from apps.deals.tests.builders import build_deal_at
from apps.integrations.models import OutboxMessage, OutboxMessageStatus
from apps.integrations.tests.helpers import drain_outbox
from apps.payments.models import EscrowTransaction, EscrowTransactionKind

pytestmark = pytest.mark.django_db


def _party_user(deal, role):
    return deal.parties.get(role=role).user


# --- Terms ---


def test_propose_terms_increments_version_per_deal():
    deal, _ = build_deal_at("vehicle_verified")

    first = services.propose_terms(deal=deal, price_cents=100)
    second = services.propose_terms(deal=deal, price_cents=150)

    assert first.version == 1
    assert second.version == 2


def test_propose_terms_reads_fees_from_settings_not_a_literal(settings):
    settings.BUYER_FEE_CENTS = 12_345
    settings.SELLER_FEE_CENTS = 6_789
    deal, _ = build_deal_at("vehicle_verified")

    terms = services.propose_terms(deal=deal, price_cents=100)

    assert terms.buyer_fee_cents == 12_345
    assert terms.seller_fee_cents == 6_789


def test_propose_terms_only_once_everything_is_verified():
    deal, _ = build_deal_at("invited")
    with pytest.raises(DealActionError):
        services.propose_terms(deal=deal, price_cents=100)


def test_propose_terms_refuses_a_zero_price():
    deal, _ = build_deal_at("vehicle_verified")
    with pytest.raises(DealActionError):
        services.propose_terms(deal=deal, price_cents=0)


def test_accept_terms_rejects_unknown_role():
    deal, _ = build_deal_at("vehicle_verified")
    terms = services.propose_terms(deal=deal, price_cents=100)

    with pytest.raises(ValueError):
        services.accept_terms(terms=terms, role="not-a-role")


def test_accept_terms_refuses_a_replaced_version():
    """Accepting v1 after v2 exists would agree to a price nobody is
    still offering."""
    deal, _ = build_deal_at("vehicle_verified")
    old = services.propose_terms(deal=deal, price_cents=100)
    services.propose_terms(deal=deal, price_cents=150)

    with pytest.raises(DealActionError):
        services.accept_terms(terms=old, role=DealRole.BUYER)


def test_accepting_terms_no_longer_starts_funding_by_itself():
    """CLAUDE.md section 6.3: the buyer initiates funding, with step-up."""
    deal, _ = build_deal_at("terms_agreed")
    assert deal.state == DealState.TERMS_AGREED
    assert not EscrowTransaction.objects.filter(deal=deal).exists()


# --- Funding ---


def test_start_funding_asks_escrow_for_the_agreed_total():
    deal, terms = build_deal_at("terms_agreed")
    assert terms is not None
    buyer = _party_user(deal, DealRole.BUYER)
    # The builders verify the vehicle directly, leaving the real
    # "vehicles.verify" message queued. Mark it done so the drain below
    # only delivers what start_funding queued.
    OutboxMessage.objects.filter(deal=deal).update(status=OutboxMessageStatus.SENT)

    services.start_funding(deal=deal, actor=buyer)

    txn = EscrowTransaction.objects.get(deal=deal)
    assert txn.kind == EscrowTransactionKind.FUNDING
    assert txn.amount_cents == terms.total_due_from_buyer_cents
    assert deal.events.filter(event_type="funding_initiated", actor=buyer).exists()

    drain_outbox()
    deal.refresh_from_db()
    assert deal.state == DealState.FUNDED


def test_only_the_buyer_can_start_funding():
    deal, _ = build_deal_at("terms_agreed")
    with pytest.raises(DealActionError):
        services.start_funding(deal=deal, actor=_party_user(deal, DealRole.SELLER))


def test_funding_can_only_start_once():
    deal, _ = build_deal_at("terms_agreed")
    buyer = _party_user(deal, DealRole.BUYER)
    services.start_funding(deal=deal, actor=buyer)
    with pytest.raises(DealActionError):
        services.start_funding(deal=deal, actor=buyer)
    assert EscrowTransaction.objects.filter(deal=deal).count() == 1


def test_funding_only_after_terms_are_agreed():
    deal, _ = build_deal_at("vehicle_verified")
    with pytest.raises(DealActionError):
        services.start_funding(deal=deal, actor=_party_user(deal, DealRole.BUYER))


# --- Handoff and release ---


def test_confirm_handoff_rejects_unknown_role():
    deal, _ = build_deal_at("documents_signed")

    with pytest.raises(ValueError):
        services.confirm_handoff(deal=deal, role="not-a-role")


def test_confirm_handoff_only_after_signing():
    deal, _ = build_deal_at("funded")
    with pytest.raises(DealActionError):
        services.confirm_handoff(deal=deal, role=DealRole.BUYER)


def test_release_only_after_the_handoff():
    deal, _ = build_deal_at("documents_signed")
    with pytest.raises(DealActionError):
        services.approve_release(deal=deal)


def test_release_can_only_be_approved_once():
    deal, _ = build_deal_at("handoff_confirmed")
    buyer = _party_user(deal, DealRole.BUYER)
    services.approve_release(deal=deal, actor=buyer)
    with pytest.raises(DealActionError):
        services.approve_release(deal=deal, actor=buyer)
    assert EscrowTransaction.objects.filter(deal=deal, kind=EscrowTransactionKind.RELEASE).count() == 1


def test_funds_released_queues_the_close_and_the_close_is_idempotent():
    deal, _ = build_deal_at("handoff_confirmed")
    services.approve_release(deal=deal)
    deal = services.confirm_escrow_release(deal=deal)
    assert deal.state == DealState.FUNDS_RELEASED
    message = OutboxMessage.objects.get(deal=deal, kind="deals.close")

    services.handle_outbox_close_deal(message)
    deal.refresh_from_db()
    assert deal.state == DealState.CLOSED
    # Delivered twice (a worker crashed after closing, before marking the
    # message sent): nothing happens the second time.
    services.handle_outbox_close_deal(message)
    assert deal.events.filter(to_state=DealState.CLOSED).count() == 1
