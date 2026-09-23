# The full outbox -> mock adapter -> simulated webhook -> processing
# pipeline for identity verification, and proof that a duplicate webhook
# delivery has no effect (CLAUDE.md section 16 build step 4's definition
# of done).
import pytest

from apps.deals.models import Deal, DealParty, DealRole
from apps.deals.states import DealState
from apps.deals.tests.factories import SAMPLE_VIN, UserFactory
from apps.identity.models import VerificationRequest, VerificationStatus
from apps.identity.services import handle_identity_webhook, start_verification
from apps.integrations.tests.helpers import drain_outbox

pytestmark = pytest.mark.django_db


def make_deal_with_two_parties():
    buyer = UserFactory()
    seller = UserFactory()
    deal = Deal.objects.create(created_by=buyer, vin=SAMPLE_VIN, asking_price_cents=2_500_000)
    buyer_party = DealParty.objects.create(deal=deal, role=DealRole.BUYER, user=buyer)
    seller_party = DealParty.objects.create(deal=deal, role=DealRole.SELLER, user=seller)
    return deal, buyer_party, seller_party


def test_start_verification_approves_via_the_full_pipeline():
    _deal, buyer_party, _seller_party = make_deal_with_two_parties()

    request = start_verification(party=buyer_party)
    assert request.status == VerificationStatus.PENDING

    drain_outbox()

    request.refresh_from_db()
    assert request.status == VerificationStatus.APPROVED
    assert request.provider_reference.startswith("mock-identity-")


def test_second_party_verifying_advances_the_deal_and_starts_vehicle_verification():
    deal, buyer_party, seller_party = make_deal_with_two_parties()
    # Move to invited first, matching what a real deal would already
    # have gone through, guard_parties_verified doesn't check this, but
    # keeping the fixture realistic.
    deal.state = DealState.INVITED
    deal.save(update_fields=["state"])

    start_verification(party=buyer_party)
    drain_outbox()
    deal.refresh_from_db()
    assert deal.state == DealState.INVITED, "one party verifying should not advance the deal yet"

    start_verification(party=seller_party)
    drain_outbox()
    deal.refresh_from_db()
    assert deal.state == DealState.VEHICLE_VERIFIED, (
        "the second verification should reach parties_verified and immediately "
        "kick off (and, via the mock adapters, complete) vehicle verification too"
    )


def test_duplicate_webhook_delivery_has_no_effect():
    _deal, buyer_party, _seller_party = make_deal_with_two_parties()
    request = start_verification(party=buyer_party)
    drain_outbox()
    request.refresh_from_db()
    resolved_at_first = request.resolved_at
    assert request.status == VerificationStatus.APPROVED

    # A second, identical delivery of the same result.
    handle_identity_webhook(
        {
            "event_id": "evt_retry",
            "event_type": "verification.approved",
            "verification_request_id": str(request.id),
            "provider_reference": "mock-identity-should-be-ignored",
        }
    )

    request.refresh_from_db()
    assert request.resolved_at == resolved_at_first
    assert request.provider_reference != "mock-identity-should-be-ignored"


def test_identity_verification_never_stores_more_than_the_reference_and_result():
    # CLAUDE.md section 8: never store ID images, SSNs, or other raw
    # identity documents, VerificationRequest's fields are the whole
    # story, there is nowhere else for that data to end up.
    field_names = {field.name for field in VerificationRequest._meta.fields}
    assert field_names == {
        "id",
        "created_at",
        "updated_at",
        "party",
        "provider",
        "provider_reference",
        "status",
        "resolved_at",
    }
