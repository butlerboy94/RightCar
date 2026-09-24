# transition() itself: the state graph is enforced, guards are consulted,
# a DealEvent is written for every successful move, and a full deal can
# walk every allowed edge from 'created' to 'closed' through services.py.
import pytest

from apps.deals import services
from apps.deals.guards import GuardError
from apps.deals.models import Deal, DealEvent, DealParty, DealRole
from apps.deals.states import DealState
from apps.deals.tests.factories import SAMPLE_VIN, UserFactory
from apps.deals.transitions import TransitionError, transition
from apps.documents.tests.helpers import generate_and_sign_all
from apps.payments import ledger

pytestmark = pytest.mark.django_db


def test_disallowed_move_is_rejected_and_writes_no_event():
    buyer = UserFactory()
    deal = Deal.objects.create(created_by=buyer, vin=SAMPLE_VIN, asking_price_cents=2_500_000)

    with pytest.raises(TransitionError):
        transition(deal_id=deal.id, to_state=DealState.FUNDED, event_type="test")

    deal.refresh_from_db()
    assert deal.state == DealState.CREATED
    assert DealEvent.objects.filter(deal=deal).count() == 0


def test_allowed_move_with_failing_guard_is_rejected():
    buyer = UserFactory()
    deal = Deal.objects.create(created_by=buyer, vin="", asking_price_cents=2_500_000)
    DealParty.objects.create(deal=deal, role=DealRole.BUYER, user=buyer)
    DealParty.objects.create(deal=deal, role=DealRole.SELLER, invited_contact="s@example.com")

    with pytest.raises(GuardError):
        transition(deal_id=deal.id, to_state=DealState.INVITED, event_type="test")

    deal.refresh_from_db()
    assert deal.state == DealState.CREATED
    assert DealEvent.objects.filter(deal=deal).count() == 0


def test_successful_move_writes_one_event_with_before_and_after_state():
    buyer = UserFactory()
    deal = Deal.objects.create(created_by=buyer, vin=SAMPLE_VIN, asking_price_cents=2_500_000)
    DealParty.objects.create(deal=deal, role=DealRole.BUYER, user=buyer)
    DealParty.objects.create(deal=deal, role=DealRole.SELLER, invited_contact="s@example.com")

    transition(deal_id=deal.id, to_state=DealState.INVITED, event_type="party_invited")

    deal.refresh_from_db()
    assert deal.state == DealState.INVITED
    event = DealEvent.objects.get(deal=deal)
    assert event.from_state == DealState.CREATED
    assert event.to_state == DealState.INVITED
    assert event.event_type == "party_invited"


def test_deal_event_cannot_be_updated_or_deleted():
    buyer = UserFactory()
    deal = Deal.objects.create(created_by=buyer, vin=SAMPLE_VIN, asking_price_cents=2_500_000)
    event = DealEvent.objects.create(deal=deal, event_type="test", from_state="", to_state=DealState.CREATED)

    event.event_type = "tampered"
    with pytest.raises(NotImplementedError):
        event.save()

    with pytest.raises(NotImplementedError):
        event.delete()


def test_full_happy_path_reaches_closed():
    """Walks every allowed edge from created to closed through the real
    service layer, CLAUDE.md section 16 build step 2's definition of
    done: every allowed transition is tested that it works."""
    buyer = UserFactory()
    seller = UserFactory()

    deal = services.create_deal(
        creator=buyer, role=DealRole.BUYER, vin=SAMPLE_VIN, asking_price_cents=2_500_000
    )
    assert deal.state == DealState.CREATED

    deal = services.invite_second_party(deal=deal, invited_contact="seller@example.com")
    assert deal.state == DealState.INVITED

    seller_party = deal.parties.get(role=DealRole.SELLER)
    seller_party.user = seller
    seller_party.save(update_fields=["user"])
    buyer_party = deal.parties.get(role=DealRole.BUYER)

    deal = services.verify_party_identity(party=buyer_party)
    assert deal.state == DealState.INVITED, "one party verifying should not advance the deal yet"
    deal = services.verify_party_identity(party=seller_party)
    assert deal.state == DealState.PARTIES_VERIFIED

    deal = services.verify_vehicle(
        deal=deal,
        title_check_passed=True,
        has_lien=False,
        maryland_title=True,
        seller_name_matches_identity=True,
    )
    assert deal.state == DealState.VEHICLE_VERIFIED

    terms = services.propose_terms(deal=deal, price_cents=2_500_000)
    deal = services.accept_terms(terms=terms, role=DealRole.BUYER)
    assert deal.state == DealState.VEHICLE_VERIFIED, "one party accepting should not advance the deal yet"
    deal = services.accept_terms(terms=terms, role=DealRole.SELLER)
    assert deal.state == DealState.TERMS_AGREED

    deal = services.fund_deal(deal=deal, funded_amount_cents=terms.total_due_from_buyer_cents)
    assert deal.state == DealState.FUNDED

    services.record_odometer(deal=deal, odometer_reading_miles=42_000)
    deal = generate_and_sign_all(deal)
    assert deal.state == DealState.DOCUMENTS_SIGNED

    deal = services.confirm_handoff(deal=deal, role=DealRole.BUYER)
    assert deal.state == DealState.DOCUMENTS_SIGNED, "one confirmation should not advance the deal yet"
    deal = services.confirm_handoff(deal=deal, role=DealRole.SELLER)
    assert deal.state == DealState.HANDOFF_CONFIRMED

    services.approve_release(deal=deal)
    deal = services.confirm_escrow_release(deal=deal)
    assert deal.state == DealState.FUNDS_RELEASED

    deal = services.close_deal(deal=deal)
    assert deal.state == DealState.CLOSED

    # One event per state change: invited, parties_verified (on the
    # second verification only), vehicle_verified, terms_agreed (on the
    # second acceptance only), funded, documents_signed,
    # handoff_confirmed (on the second confirmation only), funds_released,
    # closed = 9 transitions. Document events (2 generated, 4 signed)
    # are logged too but aren't state changes, their from_state and
    # to_state are the same.
    state_changes = [e for e in DealEvent.objects.filter(deal=deal) if e.from_state != e.to_state]
    assert len(state_changes) == 9
    assert DealEvent.objects.filter(deal=deal, event_type="document_generated").count() == 2
    assert DealEvent.objects.filter(deal=deal, event_type="document_signed").count() == 4

    # The ledger settled: nothing left in escrow, the seller's payable
    # cleared, and the platform recognized exactly buyer_fee + seller_fee
    # in revenue for this deal (CLAUDE.md section 7).
    assert ledger.get_balance_cents(ledger.escrow_held_account_code(deal)) == 0
    assert ledger.get_balance_cents(ledger.seller_payable_account_code(deal)) == 0
    assert ledger.fee_revenue_recognized_for_deal(deal) is True


def test_cancel_allowed_before_funding_but_not_after():
    buyer = UserFactory()
    deal = services.create_deal(creator=buyer, role=DealRole.BUYER, vin=SAMPLE_VIN, asking_price_cents=100)
    deal = services.cancel_deal(deal=deal)
    assert deal.state == DealState.CANCELLED

    deal2 = services.create_deal(creator=buyer, role=DealRole.BUYER, vin=SAMPLE_VIN, asking_price_cents=100)
    deal2.state = DealState.FUNDED
    deal2.save(update_fields=["state"])
    with pytest.raises(TransitionError):
        services.cancel_deal(deal=deal2)
