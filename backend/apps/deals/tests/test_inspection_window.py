# The inspection window after the handoff (CLAUDE.md D18). Once both
# confirm the handoff, the buyer has the hours locked into the terms to
# release or report a problem. If they do neither, the money releases on
# its own. A problem reported after the handoff ends with the buyer
# releasing after all, or with the car going back and the buyer being
# refunded only once the seller confirms it, never with the buyer keeping
# both the car and the money.
import datetime

import pytest
from django.test import override_settings
from django.utils import timezone

from apps.deals import services
from apps.deals.api.actions import APPROVE_RELEASE, CONFIRM_RETURN, DISPUTE, available_actions
from apps.deals.guards import GuardError
from apps.deals.models import DealRole
from apps.deals.services import DealActionError
from apps.deals.states import DealState
from apps.deals.tasks import release_due_deals
from apps.deals.tests import builders
from apps.deals.tests.builders import build_deal_at
from apps.deals.transitions import transition
from apps.integrations.models import OutboxMessage, OutboxMessageStatus
from apps.integrations.tests.helpers import drain_outbox
from apps.payments import ledger
from apps.payments.models import EscrowTransactionKind

pytestmark = pytest.mark.django_db


def handed_over():
    deal, _terms = build_deal_at("handoff_confirmed")
    # Messages for steps the builder took shortcuts past, see
    # apps/ops/tests/conftest.py.
    OutboxMessage.objects.filter(status=OutboxMessageStatus.PENDING).delete()
    deal.refresh_from_db()
    return deal


def party(deal, role):
    return deal.parties.get(role=role)


def window_ended(deal):
    """Moves the deadline into the past, as if the hours went by."""
    deal.release_due_at = timezone.now() - datetime.timedelta(minutes=1)
    deal.save(update_fields=["release_due_at"])
    return deal


def returned_after_problem():
    deal = handed_over()
    return services.report_problem(
        deal=deal, party=party(deal, DealRole.BUYER), reason="Title says salvage.", reason_code="title_problem"
    )


# --- The window itself ---


@override_settings(INSPECTION_WINDOW_HOURS=72)
def test_the_window_is_locked_into_the_terms_when_proposed():
    deal, terms = build_deal_at("terms_agreed")
    assert terms is not None
    assert terms.inspection_window_hours == 72


def test_confirming_the_handoff_starts_the_window_from_the_terms():
    deal = handed_over()
    terms = deal.terms_versions.first()
    expected = deal.seller_confirmed_handoff_at + datetime.timedelta(hours=terms.inspection_window_hours)
    assert deal.release_due_at == expected
    event = deal.events.get(event_type="handoff_confirmed")
    assert event.data["inspection_window_hours"] == terms.inspection_window_hours


def test_changing_the_setting_never_changes_an_agreed_deal():
    deal, terms = build_deal_at("terms_agreed")  # proposed under the default 48
    with override_settings(INSPECTION_WINDOW_HOURS=1):
        deal = builders.to_handoff_confirmed(builders.to_documents_signed(builders.to_funded(deal, terms)))
    assert deal.release_due_at - deal.seller_confirmed_handoff_at == datetime.timedelta(hours=48)


# --- Releasing on its own ---


def test_nothing_releases_before_the_window_ends():
    deal = handed_over()
    assert release_due_deals() == 0
    assert services.auto_release(deal=deal) is None
    deal.refresh_from_db()
    assert deal.auto_release_requested_at is None


def test_the_window_ending_releases_and_closes_the_deal():
    deal = window_ended(handed_over())
    assert release_due_deals() == 1
    drain_outbox()
    deal.refresh_from_db()
    assert deal.state == DealState.CLOSED
    assert deal.buyer_approved_release_at is None, "nobody tapped anything"
    assert deal.auto_release_requested_at is not None
    assert deal.events.filter(event_type="release_auto_requested", actor=None).exists()
    assert ledger.fee_revenue_recognized_for_deal(deal)


def test_the_sweep_asks_escrow_only_once():
    deal = window_ended(handed_over())
    release_due_deals()
    assert release_due_deals() == 0
    assert services.auto_release(deal=deal) is None
    assert deal.escrow_transactions.filter(kind=EscrowTransactionKind.RELEASE).count() == 1


def test_a_reported_problem_stops_the_release():
    deal = returned_after_problem()
    window_ended(deal)
    assert release_due_deals() == 0
    deal.refresh_from_db()
    assert deal.state == DealState.DISPUTED


def test_the_buyer_releasing_first_leaves_nothing_for_the_sweep():
    deal = handed_over()
    services.approve_release(deal=deal)
    window_ended(deal)
    assert release_due_deals() == 0
    assert deal.escrow_transactions.filter(kind=EscrowTransactionKind.RELEASE).count() == 1


def test_the_buyer_cannot_release_after_the_automatic_release():
    deal = window_ended(handed_over())
    release_due_deals()
    deal.refresh_from_db()
    assert APPROVE_RELEASE not in available_actions(deal, party(deal, DealRole.BUYER))
    with pytest.raises(DealActionError, match="inspection window ended"):
        services.approve_release(deal=deal)


def test_release_needs_an_approval_or_the_window():
    """The guard itself, not just the services: no approval and no
    automatic request means no release, even if escrow said so."""
    deal = handed_over()
    deal.escrow_release_confirmed = True
    deal.save(update_fields=["escrow_release_confirmed"])
    with pytest.raises(GuardError):
        transition(deal_id=deal.id, to_state=DealState.FUNDS_RELEASED, event_type="test")


# --- Reporting a problem after the handoff ---


def test_only_the_buyer_reports_a_problem_after_the_handoff():
    deal = handed_over()
    assert DISPUTE in available_actions(deal, party(deal, DealRole.BUYER))
    assert DISPUTE not in available_actions(deal, party(deal, DealRole.SELLER))
    with pytest.raises(DealActionError):
        services.report_problem(
            deal=deal, party=party(deal, DealRole.SELLER), reason="x", reason_code="title_problem"
        )


def test_a_problem_after_the_handoff_needs_a_reason_from_the_list():
    deal = handed_over()
    buyer = party(deal, DealRole.BUYER)
    with pytest.raises(DealActionError, match="Pick what's wrong"):
        services.report_problem(deal=deal, party=buyer, reason="Changed my mind.")
    deal = services.report_problem(deal=deal, party=buyer, reason="Odometer reads 90k.", reason_code="mileage_mismatch")
    assert deal.state == DealState.DISPUTED
    assert deal.events.get(event_type="deal_disputed").data["reason_code"] == "mileage_mismatch"


def test_no_problem_can_be_reported_once_the_window_ends():
    deal = window_ended(handed_over())
    buyer = party(deal, DealRole.BUYER)
    assert DISPUTE not in available_actions(deal, buyer)
    with pytest.raises(DealActionError, match="inspection window has ended"):
        services.report_problem(deal=deal, party=buyer, reason="x", reason_code="vin_mismatch")


def test_before_the_handoff_either_person_reports_in_their_own_words():
    deal, _terms = build_deal_at("funded")
    seller = party(deal, DealRole.SELLER)
    assert DISPUTE in available_actions(deal, seller)
    with pytest.raises(DealActionError):
        services.report_problem(deal=deal, party=seller, reason="x", reason_code="title_problem")
    deal = services.report_problem(deal=deal, party=seller, reason="The buyer never showed up.")
    assert deal.state == DealState.DISPUTED


# --- How a problem after the handoff ends ---


def test_the_seller_confirming_the_return_refunds_the_buyer():
    deal = returned_after_problem()
    seller = party(deal, DealRole.SELLER)
    assert CONFIRM_RETURN in available_actions(deal, seller)
    assert CONFIRM_RETURN not in available_actions(deal, party(deal, DealRole.BUYER))

    services.confirm_return(deal=deal, actor=seller.user)
    drain_outbox()
    deal.refresh_from_db()
    assert deal.state == DealState.REFUNDED
    assert deal.events.filter(event_type="return_confirmed", actor=seller.user).exists()
    assert not ledger.fee_revenue_recognized_for_deal(deal), "a refund never earns a fee"


def test_the_buyer_cannot_release_once_the_car_is_back():
    deal = returned_after_problem()
    services.confirm_return(deal=deal)
    deal.refresh_from_db()
    assert APPROVE_RELEASE not in available_actions(deal, party(deal, DealRole.BUYER))
    with pytest.raises(DealActionError):
        services.approve_release(deal=deal)


def test_the_return_cannot_be_confirmed_after_the_buyer_released():
    deal = returned_after_problem()
    services.approve_release(deal=deal)
    deal.refresh_from_db()
    assert CONFIRM_RETURN not in available_actions(deal, party(deal, DealRole.SELLER))
    with pytest.raises(DealActionError, match="already released"):
        services.confirm_return(deal=deal)


def test_the_return_is_confirmed_once():
    deal = returned_after_problem()
    services.confirm_return(deal=deal)
    with pytest.raises(DealActionError):
        services.confirm_return(deal=deal)


def test_no_return_step_for_a_problem_before_the_handoff():
    deal, _terms = build_deal_at("documents_signed")
    deal = services.dispute_deal(deal=deal, reason="Seller left.")
    assert CONFIRM_RETURN not in available_actions(deal, party(deal, DealRole.SELLER))
    with pytest.raises(DealActionError):
        services.confirm_return(deal=deal)


def test_the_buyer_is_never_refunded_while_keeping_the_car():
    """The guard itself: escrow confirming a refund isn't enough once the
    car changed hands, the seller has to have it back."""
    deal = returned_after_problem()
    deal.escrow_refund_confirmed = True
    deal.save(update_fields=["escrow_refund_confirmed"])
    with pytest.raises(GuardError, match="car, keys, and title are back"):
        transition(deal_id=deal.id, to_state=DealState.REFUNDED, event_type="test")
