# How a dispute ends in the seller's favor: the buyer releases after all
# (CLAUDE.md section 6.2, disputed -> funds_released). Only for a dispute
# raised after both confirmed the handoff, before that the car never
# changed hands and a dispute can only end in a refund. Ops can't
# release for the buyer (apps/ops/actions.py), so this is the only path.
import pytest

from apps.deals import services
from apps.deals.api.actions import APPROVE_RELEASE, available_actions
from apps.deals.models import DealRole
from apps.deals.services import DealActionError
from apps.deals.states import DealState
from apps.deals.tests.builders import build_deal_at
from apps.integrations.models import OutboxMessage, OutboxMessageStatus
from apps.integrations.tests.helpers import drain_outbox

pytestmark = pytest.mark.django_db


def disputed_from(state: str):
    deal, _terms = build_deal_at(state)
    # Messages for steps the builder took shortcuts past, see
    # apps/ops/tests/conftest.py.
    OutboxMessage.objects.filter(status=OutboxMessageStatus.PENDING).delete()
    return services.dispute_deal(deal=deal, reason="Something came up.")


def buyer_party(deal):
    return deal.parties.get(role=DealRole.BUYER)


def test_buyer_can_release_a_dispute_raised_after_the_handoff():
    deal = disputed_from("handoff_confirmed")
    assert APPROVE_RELEASE in available_actions(deal, buyer_party(deal))
    assert APPROVE_RELEASE not in available_actions(deal, deal.parties.get(role=DealRole.SELLER))

    services.approve_release(deal=deal, actor=deal.created_by)
    drain_outbox()
    deal.refresh_from_db()
    assert deal.state == DealState.CLOSED


@pytest.mark.parametrize("state", ["funded", "documents_signed"])
def test_a_dispute_before_the_handoff_can_only_be_refunded(state):
    deal = disputed_from(state)
    assert APPROVE_RELEASE not in available_actions(deal, buyer_party(deal))
    with pytest.raises(DealActionError):
        services.approve_release(deal=deal, actor=deal.created_by)
    deal.refresh_from_db()
    assert deal.buyer_approved_release_at is None
