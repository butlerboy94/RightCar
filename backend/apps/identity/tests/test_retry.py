# A failed identity check (CLAUDE.md D19): a check the provider wants
# retried can be run again, up to IDENTITY_MAX_ATTEMPTS per person per
# deal. A decline, or running out of tries, cancels the deal. The other
# person is told the deal was cancelled, never why.
import pytest
from django.test import override_settings

from apps.deals.api.actions import VERIFY_IDENTITY, available_actions
from apps.deals.api.serializers import build_deal_detail
from apps.deals.services import DealActionError
from apps.deals.states import DealState
from apps.deals.tests.factories import UserFactory
from apps.identity.models import VerificationStatus
from apps.identity.services import handle_identity_webhook, start_verification
from apps.integrations.tests.helpers import drain_outbox

from .test_pipeline import make_deal_with_two_parties

pytestmark = pytest.mark.django_db


def resolve(request, event_type):
    handle_identity_webhook(
        {
            "event_id": f"evt_{request.id}",
            "event_type": event_type,
            "verification_request_id": str(request.id),
            "provider_reference": "ref",
        }
    )
    request.refresh_from_db()
    return request


def deal_after(event_types):
    """A deal where the buyer's checks came back with these results, in order."""
    deal, buyer, seller = make_deal_with_two_parties()
    for event_type in event_types:
        resolve(start_verification(party=buyer), event_type)
    deal.refresh_from_db()
    return deal, buyer, seller


def test_a_retry_lets_them_try_again():
    deal, buyer, _seller = deal_after(["verification.retry"])
    assert deal.state == DealState.CREATED
    assert VERIFY_IDENTITY in available_actions(deal, buyer)
    detail = build_deal_detail(deal, buyer, buyer.user)
    me = next(p for p in detail["parties"] if p["is_me"])
    assert me["identity_status"] == "needs_retry"
    assert me["identity_attempts_left"] == 2


def test_passing_on_a_later_try_carries_on():
    deal, buyer, _seller = deal_after(["verification.retry", "verification.approved"])
    assert deal.state == DealState.CREATED
    buyer.refresh_from_db()
    assert buyer.identity_verified_at is not None


def test_the_third_failed_try_cancels_the_deal():
    deal, buyer, _seller = deal_after(["verification.retry"] * 3)
    assert deal.state == DealState.CANCELLED
    event = deal.events.get(event_type="deal_cancelled")
    assert "buyer's identity check" in event.data["reason"]
    with pytest.raises(DealActionError):
        start_verification(party=buyer)


@override_settings(IDENTITY_MAX_ATTEMPTS=5)
def test_the_number_of_tries_comes_from_settings():
    deal, _buyer, _seller = deal_after(["verification.retry"] * 4)
    assert deal.state == DealState.CREATED


def test_a_decline_cancels_right_away():
    deal, buyer, _seller = deal_after(["verification.declined"])
    assert deal.state == DealState.CANCELLED
    assert buyer.verification_requests.get().status == VerificationStatus.REJECTED
    with pytest.raises(DealActionError):
        start_verification(party=buyer)


def test_the_other_person_never_learns_why():
    for event_types, status in ((["verification.retry"], "needs_retry"), (["verification.declined"], "rejected")):
        deal, buyer, seller = deal_after(event_types)
        mine = next(p for p in build_deal_detail(deal, buyer, buyer.user)["parties"] if p["is_me"])
        theirs = next(p for p in build_deal_detail(deal, seller, seller.user)["parties"] if not p["is_me"])
        assert mine["identity_status"] == status
        assert theirs["identity_status"] == "not_started"
        assert theirs["identity_attempts_left"] is None


def test_an_unknown_result_never_cancels_a_deal():
    deal, buyer, _seller = make_deal_with_two_parties()
    request = start_verification(party=buyer)
    with pytest.raises(ValueError):
        resolve(request, "verification.something_new")
    request.refresh_from_db()
    deal.refresh_from_db()
    assert request.status == VerificationStatus.PENDING
    assert deal.state == DealState.CREATED


@pytest.mark.parametrize(
    ("email", "status"),
    [
        ("pat+idretry@example.com", VerificationStatus.RETRY),
        ("pat+iddecline@example.com", VerificationStatus.REJECTED),
        ("pat@example.com", VerificationStatus.APPROVED),
    ],
)
def test_the_mock_picks_its_result_from_the_email(email, status):
    """How the demo shows the other outcomes, through the full outbox and
    webhook pipeline."""
    deal, buyer, _seller = make_deal_with_two_parties()
    buyer.user = UserFactory(email=email)
    buyer.save(update_fields=["user"])
    request = start_verification(party=buyer)
    drain_outbox()
    request.refresh_from_db()
    assert request.status == status
