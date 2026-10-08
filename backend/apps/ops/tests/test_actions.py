# apps.ops.actions: each ops action works where it should, is refused
# where it shouldn't, needs a note, and leaves the note and the ops
# person on the deal's event log. Refunds run the whole way through the
# mock escrow partner, so "refunded" means escrow actually confirmed.
import pytest

from apps.deals.states import DealState
from apps.deals.tests.factories import UserFactory
from apps.integrations.tests.helpers import drain_outbox
from apps.ops import actions
from apps.payments import ledger
from apps.payments.models import EscrowTransaction, EscrowTransactionKind, EscrowTransactionStatus

from .conftest import deal_at

pytestmark = pytest.mark.django_db


@pytest.fixture
def staff():
    return UserFactory(is_staff=True)


def last_event(deal):
    return deal.events.order_by("-created_at").first()


# --- Notes are required ---


@pytest.mark.parametrize("call", [actions.add_note, actions.open_dispute, actions.cancel, actions.expire, actions.refund_buyer])
def test_every_action_needs_a_note(call, staff):
    deal = deal_at("funded")
    with pytest.raises(actions.OpsActionError, match="note"):
        call(deal=deal, actor=staff, note="   ")
    deal.refresh_from_db()
    assert deal.state == DealState.FUNDED


def test_a_note_goes_on_the_event_log_and_changes_nothing_else(staff):
    deal = deal_at("terms_agreed")
    actions.add_note(deal=deal, actor=staff, note="Seller called, will fund Monday.")
    event = last_event(deal)
    assert (event.event_type, event.actor, event.data["note"]) == ("ops_note", staff, "Seller called, will fund Monday.")
    assert event.from_state == event.to_state == DealState.TERMS_AGREED


# --- Disputes ---


@pytest.mark.parametrize("state", ["funded", "documents_signed", "handoff_confirmed"])
def test_dispute_holds_a_funded_deal(state, staff):
    deal = actions.open_dispute(deal=deal_at(state), actor=staff, note="Buyer says the car won't start.")
    assert deal.state == DealState.DISPUTED
    event = last_event(deal)
    assert (event.actor, event.data["reason"]) == (staff, "Buyer says the car won't start.")


@pytest.mark.parametrize("state", ["terms_agreed", "closed"])
def test_dispute_is_refused_when_no_money_is_held(state, staff):
    with pytest.raises(actions.OpsActionError):
        actions.open_dispute(deal=deal_at(state), actor=staff, note="Something's off.")


# --- Refunds ---


@pytest.mark.parametrize("state", ["funded", "disputed"])
def test_refund_returns_the_money_through_escrow(state, staff):
    deal = deal_at("funded")
    if state == "disputed":
        deal = actions.open_dispute(deal=deal, actor=staff, note="Seller no-show.")
    actions.refund_buyer(deal=deal, actor=staff, note="Seller never showed up.")

    # Nothing moves until escrow confirms.
    deal.refresh_from_db()
    assert deal.state == state
    assert deal.events.filter(event_type="refund_requested", actor=staff).exists()

    drain_outbox()
    deal.refresh_from_db()
    assert deal.state == DealState.REFUNDED
    refund = EscrowTransaction.objects.get(deal=deal, kind=EscrowTransactionKind.REFUND)
    assert refund.status == EscrowTransactionStatus.COMPLETED
    assert ledger.get_balance_cents(ledger.escrow_held_account_code(deal)) == 0
    assert not ledger.fee_revenue_recognized_for_deal(deal), "a refund never earns a fee"


@pytest.mark.parametrize("state", ["documents_signed", "handoff_confirmed"])
def test_refund_after_signing_needs_a_dispute_first(state, staff):
    with pytest.raises(actions.OpsActionError, match="dispute first"):
        actions.refund_buyer(deal=deal_at(state), actor=staff, note="Refund please.")


@pytest.mark.parametrize("state", ["terms_agreed", "closed"])
def test_refund_is_refused_when_no_money_is_held(state, staff):
    with pytest.raises(actions.OpsActionError, match="no money held"):
        actions.refund_buyer(deal=deal_at(state), actor=staff, note="Refund please.")


def test_refund_is_only_requested_once(staff):
    deal = deal_at("funded")
    actions.refund_buyer(deal=deal, actor=staff, note="First.")
    with pytest.raises(actions.OpsActionError, match="already been requested"):
        actions.refund_buyer(deal=deal, actor=staff, note="Second.")
    assert EscrowTransaction.objects.filter(deal=deal, kind=EscrowTransactionKind.REFUND).count() == 1


def test_no_dispute_or_refund_once_the_buyer_asked_for_release(staff):
    from apps.deals import services as deal_services

    deal = deal_at("handoff_confirmed")
    deal_services.approve_release(deal=deal, actor=deal.created_by)
    # The money is already on its way to the seller, so there is nothing
    # left to hold or to send back.
    with pytest.raises(actions.OpsActionError, match="released"):
        actions.open_dispute(deal=deal, actor=staff, note="Seller says the check bounced.")
    with pytest.raises(actions.OpsActionError):
        actions.refund_buyer(deal=deal, actor=staff, note="Refund.")


# --- Cancel and expire ---


@pytest.mark.parametrize(
    ("call", "to_state"), [(actions.cancel, DealState.CANCELLED), (actions.expire, DealState.EXPIRED)]
)
def test_cancel_and_expire_before_funding_keep_the_reason(call, to_state, staff):
    deal = call(deal=deal_at("terms_agreed"), actor=staff, note="Both parties asked us to.")
    assert deal.state == to_state
    event = last_event(deal)
    assert (event.actor, event.data["reason"]) == (staff, "Both parties asked us to.")


@pytest.mark.parametrize("call", [actions.cancel, actions.expire])
def test_cancel_and_expire_are_refused_once_funded(call, staff):
    with pytest.raises(actions.OpsActionError):
        call(deal=deal_at("funded"), actor=staff, note="Please end it.")


def test_ops_can_never_release_for_the_buyer():
    # The guiding principle (CLAUDE.md section 1, the customer is in
    # control): there is no ops action that pays the seller.
    # Releasing stays the buyer's own tap, see
    # apps/deals/tests/test_dispute_release.py.
    assert not any("release" in name for name in dir(actions) if not name.startswith("_"))


def test_no_refund_by_ops_once_the_car_changed_hands(staff):
    """D18: after the handoff, the buyer is refunded only when the seller
    confirms the car is back, never by ops on its own."""
    deal = actions.open_dispute(deal=deal_at("handoff_confirmed"), actor=staff, note="Buyer called about the title.")
    with pytest.raises(actions.OpsActionError, match="seller confirms"):
        actions.refund_buyer(deal=deal, actor=staff, note="Refund.")
