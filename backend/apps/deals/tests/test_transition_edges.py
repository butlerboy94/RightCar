# Every edge in states.ALLOWED_TRANSITIONS that isn't already exercised
# by test_transitions.py's single happy path: cancel and expire from each
# pre-funding checkpoint, dispute from each post-funding checkpoint, and
# both of dispute's own outgoing edges. Together with the happy path,
# this covers every allowed transition in the graph at least once
# (CLAUDE.md section 16 build step 2's definition of done).
import pytest

from apps.deals import services
from apps.deals.states import DealState
from apps.deals.tests.builders import build_deal_at
from apps.payments import ledger

pytestmark = pytest.mark.django_db

PRE_FUNDING_CHECKPOINTS = [
    "created",
    "invited",
    "parties_verified",
    "vehicle_verified",
    "terms_agreed",
]


@pytest.mark.parametrize("checkpoint", PRE_FUNDING_CHECKPOINTS)
def test_cancel_from_each_pre_funding_state(checkpoint):
    deal, _terms = build_deal_at(checkpoint)
    deal = services.cancel_deal(deal=deal)
    assert deal.state == DealState.CANCELLED


@pytest.mark.parametrize("checkpoint", PRE_FUNDING_CHECKPOINTS)
def test_expire_from_each_pre_funding_state(checkpoint):
    deal, _terms = build_deal_at(checkpoint)
    deal = services.expire_deal(deal=deal)
    assert deal.state == DealState.EXPIRED


@pytest.mark.parametrize("checkpoint", ["funded", "documents_signed", "handoff_confirmed"])
def test_dispute_from_each_post_funding_state(checkpoint):
    deal, _terms = build_deal_at(checkpoint)
    deal = services.dispute_deal(deal=deal, reason="buyer says the car has a problem")
    assert deal.state == DealState.DISPUTED


def test_refund_from_funded():
    deal, _terms = build_deal_at("funded")
    deal = services.refund_deal(deal=deal)
    assert deal.state == DealState.REFUNDED
    # Money left escrow, but no fee was ever earned (CLAUDE.md section 2:
    # no fee on cancel/expire/refund).
    assert ledger.get_balance_cents(ledger.escrow_held_account_code(deal)) == 0
    assert ledger.fee_revenue_recognized_for_deal(deal) is False


def test_refund_from_disputed():
    deal, _terms = build_deal_at("funded")
    deal = services.dispute_deal(deal=deal, reason="seller went unresponsive")
    assert deal.state == DealState.DISPUTED
    deal = services.refund_deal(deal=deal)
    assert deal.state == DealState.REFUNDED
    assert ledger.fee_revenue_recognized_for_deal(deal) is False


def test_funds_released_from_disputed_once_resolved():
    deal, _terms = build_deal_at("handoff_confirmed")
    deal = services.dispute_deal(deal=deal, reason="minor disagreement, since resolved")
    assert deal.state == DealState.DISPUTED

    services.approve_release(deal=deal)
    deal = services.confirm_escrow_release(deal=deal)
    assert deal.state == DealState.FUNDS_RELEASED
