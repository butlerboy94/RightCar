# CLAUDE.md section 16 build step 4's definition of done, in one test: a
# full deal runs from created to closed using only mocks and simulated
# webhooks. Every step that CLAUDE.md section 6.3 says is "triggered by"
# a webhook or a background task happens automatically here, through the
# real outbox/webhook pipeline, not by calling the deals-level service
# function directly, only the "who triggers" column's human actions are
# called explicitly (create, invite, submit ID x2, propose/accept terms
# x2, start funding, record odometer, sign each document x2, confirm
# handoff x2, approve release). Closing happens by itself. Document generation and finalization run through the
# outbox like every other background step.
import pytest
import responses

from apps.deals import services
from apps.deals.models import DealRole
from apps.deals.states import DealState
from apps.deals.tests.factories import SAMPLE_VIN, UserFactory
from apps.documents.services import current_documents, sign_document
from apps.identity.services import start_verification
from apps.integrations.tests.helpers import drain_outbox
from apps.vehicles.adapters.vin_nhtsa import NHTSA_DECODE_URL

pytestmark = pytest.mark.django_db


@responses.activate
def test_full_deal_created_to_closed_via_mocks_and_simulated_webhooks():
    responses.add(
        responses.GET,
        NHTSA_DECODE_URL.format(vin=SAMPLE_VIN),
        json={"Results": [{"Make": "HONDA", "Model": "Accord", "ModelYear": "2003"}]},
        status=200,
    )

    buyer = UserFactory()
    seller = UserFactory()

    deal = services.create_deal(
        creator=buyer, role=DealRole.BUYER, vin=SAMPLE_VIN, asking_price_cents=2_500_000
    )
    deal = services.invite_second_party(deal=deal, invited_contact="seller@example.com")
    seller_party = deal.parties.get(role=DealRole.SELLER)
    seller_party.user = seller
    seller_party.save(update_fields=["user"])
    buyer_party = deal.parties.get(role=DealRole.BUYER)

    # Both parties submit their ID. The mock identity adapter, the
    # simulated webhook, and the processing task all run via drain_outbox,
    # the second one also auto-starts (and, via the mock, completes)
    # vehicle verification, per apps.deals.services.verify_party_identity.
    start_verification(party=buyer_party)
    drain_outbox()
    start_verification(party=seller_party)
    drain_outbox()

    deal.refresh_from_db()
    assert deal.state == DealState.VEHICLE_VERIFIED

    terms = services.propose_terms(deal=deal, price_cents=2_500_000)
    services.accept_terms(terms=terms, role=DealRole.BUYER)
    deal = services.accept_terms(terms=terms, role=DealRole.SELLER)
    assert deal.state == DealState.TERMS_AGREED
    # The buyer starts funding (the API checks their step-up first), and
    # the mock escrow's simulated webhook lands via the outbox.
    services.start_funding(deal=deal, actor=buyer)
    drain_outbox()

    deal.refresh_from_db()
    assert deal.state == DealState.FUNDED

    # Recording the odometer queues both handoff documents, then each
    # party signs each one, and the last signature queues finalization.
    services.record_odometer(deal=deal, odometer_reading_miles=42_000)
    drain_outbox()
    documents = current_documents(deal)
    assert len(documents) == 2
    for document in documents:
        for user in (seller, buyer):
            sign_document(
                document=document,
                user=user,
                typed_name=user.get_username(),
                viewed_sha256=document.content_sha256,
            )
    drain_outbox()
    deal.refresh_from_db()
    assert deal.state == DealState.DOCUMENTS_SIGNED

    deal = services.confirm_handoff(deal=deal, role=DealRole.BUYER)
    deal = services.confirm_handoff(deal=deal, role=DealRole.SELLER)
    assert deal.state == DealState.HANDOFF_CONFIRMED

    # approve_release auto-triggers apps.payments.services.request_release,
    # and the escrow webhook's move to funds_released queues the close.
    services.approve_release(deal=deal, actor=buyer)
    drain_outbox()

    deal.refresh_from_db()
    assert deal.state == DealState.CLOSED
    assert deal.events.filter(to_state=DealState.FUNDS_RELEASED).exists()
