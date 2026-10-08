# The deal API end to end, the way the frontend uses it: two people, each
# with their own signed-in client, take a deal from created to closed
# through HTTP only, with the mock partners answering through the real
# outbox and webhook pipeline (drain_outbox). Then the edges: who may do
# what, step-up, and idempotency on the money actions.
import uuid

import pyotp
import pytest
import responses
from django.core.management import call_command
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import TOTPDevice
from apps.deals.models import DealRole
from apps.deals.states import DealState
from apps.deals.tests.builders import build_deal_at
from apps.deals.tests.factories import SAMPLE_VIN, UserFactory
from apps.integrations.models import OutboxMessage, OutboxMessageStatus
from apps.integrations.tests.helpers import drain_outbox
from apps.payments.models import EscrowTransaction
from apps.vehicles.adapters.vin_nhtsa import NHTSA_DECODE_URL

pytestmark = pytest.mark.django_db

ANSWERS = {
    "county": "anne_arundel",
    "has_md_insurance": "yes",
    "already_inspected": "no",
    "plates": "new",
    "vehicle_weight": "3500_or_less",
    "fuel_type": "gas_or_hybrid",
    "active_duty_military": "no",
}


class Person:
    """A signed-in client plus an authenticator app for step-up."""

    def __init__(self):
        self.user = UserFactory()
        self.client = APIClient()
        self.client.force_login(self.user)
        secret = pyotp.random_base32()
        TOTPDevice.objects.create(user=self.user, secret=secret, confirmed_at=timezone.now())
        self.totp = pyotp.TOTP(secret)
        self._step = self.totp.timecode(timezone.now())

    def next_code(self) -> str:
        """A fresh code each time, since a used one can't be replayed."""
        self._step += 1
        return self.totp.generate_otp(self._step)

    def post(self, path, data=None, **extra):
        return self.client.post(path, data or {}, format="json", **extra)

    def get(self, path):
        return self.client.get(path)

    def step_up(self, deal_id):
        response = self.post("/api/auth/step-up/verify/", {"deal_id": str(deal_id), "code": self.next_code()})
        assert response.status_code == 200, response.json()


def _deal(person, deal_id):
    response = person.get(f"/api/deals/{deal_id}/")
    assert response.status_code == 200
    return response.json()


def _ok(response, status=200):
    assert response.status_code == status, response.json()
    return response.json()


@responses.activate
def test_full_deal_over_the_api():
    responses.add(
        responses.GET,
        NHTSA_DECODE_URL.format(vin=SAMPLE_VIN),
        json={"Results": [{"Make": "HONDA", "Model": "Accord", "ModelYear": "2003"}]},
        status=200,
    )
    # The real Maryland rules, exactly what `make seed` loads, for the
    # checklist at the end.
    call_command("loaddata", "maryland_v1", verbosity=0)
    buyer, seller = Person(), Person()

    # The buyer starts the deal and invites the seller.
    deal = _ok(buyer.post("/api/deals/", {"role": "buyer", "vin": SAMPLE_VIN.lower(), "asking_price_cents": 2_500_000}), 201)
    deal_id = deal["id"]
    assert deal["vehicle"]["vin"] == SAMPLE_VIN
    assert "invite" in deal["available_actions"]
    invited = _ok(buyer.post(f"/api/deals/{deal_id}/invite/", {"contact": "seller@example.com"}))
    token = invited["invite_url"].split("/join/")[1]
    assert invited["deal"]["state"] == DealState.INVITED
    # The creator gets back what they typed, to fill in their own texting
    # or mail app (RightCar doesn't send the link itself yet).
    assert invited["deal"]["invite_contact"] == "seller@example.com"

    # The seller can't see the deal until they claim the link.
    assert seller.get(f"/api/deals/{deal_id}/").status_code == 404
    assert _ok(seller.post("/api/invites/claim/", {"token": token}))["deal_id"] == deal_id
    assert _deal(seller, deal_id)["my_role"] == DealRole.SELLER
    assert _deal(buyer, deal_id)["invite_url"] is None
    assert _deal(buyer, deal_id)["invite_contact"] is None
    assert _deal(seller, deal_id)["invite_contact"] is None

    # Both verify identity. The second one also verifies the vehicle.
    _ok(buyer.post(f"/api/deals/{deal_id}/verify-identity/"))
    _ok(seller.post(f"/api/deals/{deal_id}/verify-identity/"))
    drain_outbox()
    deal = _deal(buyer, deal_id)
    assert deal["state"] == DealState.VEHICLE_VERIFIED
    assert deal["vehicle"]["make"] == "HONDA"
    assert deal["title_check"]["passed"] is True

    # Terms: the seller proposes, both accept that exact version.
    deal = _ok(seller.post(f"/api/deals/{deal_id}/propose-terms/", {"price_cents": 2_400_000, "handoff_details": "Saturday 10am"}))
    terms = deal["terms"]
    assert terms["total_due_from_buyer_cents"] == 2_400_000 + terms["buyer_fee_cents"]
    assert terms["seller_proceeds_cents"] == 2_400_000 - terms["seller_fee_cents"]
    _ok(buyer.post(f"/api/deals/{deal_id}/accept-terms/", {"terms_id": terms["id"]}))
    deal = _ok(seller.post(f"/api/deals/{deal_id}/accept-terms/", {"terms_id": terms["id"]}))
    assert deal["state"] == DealState.TERMS_AGREED
    assert _deal(buyer, deal_id)["available_actions"] == ["fund", "cancel"]
    assert "fund" not in deal["available_actions"]  # the seller's view

    # Funding needs a step-up and an idempotency key.
    key = str(uuid.uuid4())
    refused = buyer.post(f"/api/deals/{deal_id}/fund/", HTTP_IDEMPOTENCY_KEY=key)
    assert refused.status_code == 403
    assert refused.json()["code"] == "step_up_required"
    buyer.step_up(deal_id)
    _ok(buyer.post(f"/api/deals/{deal_id}/fund/", HTTP_IDEMPOTENCY_KEY=key))
    drain_outbox()
    deal = _deal(buyer, deal_id)
    assert deal["state"] == DealState.FUNDED
    assert deal["funding"] == {"status": "completed", "amount_cents": terms["total_due_from_buyer_cents"]}

    # Handoff: the seller records the mileage, documents are generated.
    assert "record_odometer" not in deal["available_actions"]  # buyer's view
    _ok(seller.post(f"/api/deals/{deal_id}/record-odometer/", {"reading_miles": 142_000}))
    drain_outbox()
    documents = _deal(seller, deal_id)["documents"]
    assert {d["kind"] for d in documents} == {"bill_of_sale", "odometer_disclosure"}

    # Each document opens through its signed link, for its own user only.
    buyers_link = _deal(buyer, deal_id)["documents"][0]["view_url"]
    pdf = buyer.get(buyers_link)
    assert pdf.status_code == 200
    assert pdf["Content-Type"] == "application/pdf"
    assert seller.get(buyers_link).status_code == 403

    for person in (seller, buyer):
        for document in _deal(person, deal_id)["documents"]:
            _ok(
                person.post(
                    f"/api/deals/{deal_id}/sign-document/",
                    {
                        "document_id": document["id"],
                        "typed_name": person.user.full_name,
                        "viewed_sha256": document["content_sha256"],
                    },
                )
            )
    drain_outbox()
    deal = _deal(buyer, deal_id)
    assert deal["state"] == DealState.DOCUMENTS_SIGNED
    assert all(d["signed_view_url"] for d in deal["documents"])

    _ok(buyer.post(f"/api/deals/{deal_id}/confirm-handoff/"))
    deal = _ok(seller.post(f"/api/deals/{deal_id}/confirm-handoff/"))
    assert deal["state"] == DealState.HANDOFF_CONFIRMED

    # Release, still inside the 5-minute step-up window. Closing is automatic.
    _ok(buyer.post(f"/api/deals/{deal_id}/approve-release/", HTTP_IDEMPOTENCY_KEY=str(uuid.uuid4())))
    drain_outbox()
    deal = _deal(buyer, deal_id)
    assert deal["state"] == DealState.CLOSED
    assert deal["available_actions"] == ["start_checklist"]

    # The buyer's checklist opens. The seller has none.
    page = _ok(buyer.client.put(f"/api/deals/{deal_id}/checklist/", {"answers": ANSWERS}, format="json"))
    assert page["checklist"]["steps"]
    step = page["checklist"]["steps"][0]
    page = _ok(buyer.client.patch(f"/api/deals/{deal_id}/checklist/steps/{step['id']}/", {"completed": True}, format="json"))
    assert page["checklist"]["progress"]["completed"] >= 1 or step["optional"]
    assert seller.get(f"/api/deals/{deal_id}/checklist/").status_code == 404

    # "My deals" lists it for both, and a finished deal is nobody's turn,
    # even though the buyer can still open the checklist (found in the
    # 2026-09-29 phone test: it showed "Your turn").
    buyer_rows = _ok(buyer.get("/api/deals/"))
    assert [row["id"] for row in buyer_rows] == [deal_id]
    assert buyer_rows[0]["needs_my_action"] is False
    assert _ok(seller.get("/api/deals/"))[0]["needs_my_action"] is False


# --- Who may do what ---


def _people_on(state):
    """A deal built by the service layer, plus signed-in clients for its
    buyer and seller, each with an authenticator app."""
    deal, terms = build_deal_at(state)
    # Builders leave their own vehicle-verification message queued, it
    # has already been applied directly.
    OutboxMessage.objects.filter(deal=deal).update(status=OutboxMessageStatus.SENT)
    people: dict[str, Person | None] = {DealRole.BUYER: None, DealRole.SELLER: None}
    for party in deal.parties.exclude(user=None):
        role = party.role
        person = Person.__new__(Person)
        person.user = party.user
        person.client = APIClient()
        person.client.force_login(person.user)
        secret = pyotp.random_base32()
        TOTPDevice.objects.create(user=person.user, secret=secret, confirmed_at=timezone.now())
        person.totp = pyotp.TOTP(secret)
        person._step = person.totp.timecode(timezone.now())
        people[role] = person
    return deal, terms, people[DealRole.BUYER], people[DealRole.SELLER]


def test_strangers_get_404_for_everything():
    deal, _terms, _buyer, _seller = _people_on("terms_agreed")
    stranger = Person()
    assert stranger.get(f"/api/deals/{deal.id}/").status_code == 404
    assert stranger.post(f"/api/deals/{deal.id}/cancel/").status_code == 404
    assert stranger.post(f"/api/deals/{deal.id}/fund/", HTTP_IDEMPOTENCY_KEY="k").status_code == 404
    assert _ok(stranger.get("/api/deals/")) == []


def test_signed_out_gets_403():
    deal, *_ = _people_on("created")
    assert APIClient().get(f"/api/deals/{deal.id}/").status_code == 403


def test_a_malformed_deal_id_is_a_404():
    assert Person().get("/api/deals/not-a-uuid/").status_code == 404


def test_only_the_buyer_funds():
    deal, _terms, _buyer, seller = _people_on("terms_agreed")
    seller.step_up(deal.id)
    response = seller.post(f"/api/deals/{deal.id}/fund/", HTTP_IDEMPOTENCY_KEY=str(uuid.uuid4()))
    assert response.status_code == 403


def test_only_the_seller_records_the_odometer():
    deal, _terms, buyer, _seller = _people_on("funded")
    assert buyer.post(f"/api/deals/{deal.id}/record-odometer/", {"reading_miles": 1}).status_code == 403


def test_only_the_creator_invites():
    deal, *_ = _people_on("created")
    assert Person().post(f"/api/deals/{deal.id}/invite/", {"contact": "x@example.com"}).status_code == 404


def test_actions_out_of_turn_are_409_with_a_readable_reason():
    deal, _terms, buyer, _seller = _people_on("vehicle_verified")
    response = buyer.post(f"/api/deals/{deal.id}/confirm-handoff/")
    assert response.status_code == 409
    assert "signed the documents" in response.json()["detail"]


def test_cancel_before_funding_only():
    deal, _terms, buyer, _seller = _people_on("terms_agreed")
    assert _ok(buyer.post(f"/api/deals/{deal.id}/cancel/"))["state"] == DealState.CANCELLED
    row = _ok(buyer.get("/api/deals/"))[0]
    assert row["state"] == DealState.CANCELLED and row["needs_my_action"] is False

    funded, _terms, buyer2, _seller2 = _people_on("funded")
    assert buyer2.post(f"/api/deals/{funded.id}/cancel/").status_code == 409


def test_dispute_after_funding():
    deal, _terms, _buyer, seller = _people_on("funded")
    deal_json = _ok(seller.post(f"/api/deals/{deal.id}/dispute/", {"reason": "The car has a flat tire"}))
    assert deal_json["state"] == DealState.DISPUTED


# --- Money actions: step-up and idempotency ---


def test_money_actions_need_an_idempotency_key():
    deal, _terms, buyer, _seller = _people_on("terms_agreed")
    buyer.step_up(deal.id)
    response = buyer.post(f"/api/deals/{deal.id}/fund/")
    assert response.status_code == 400


def test_a_retried_fund_request_runs_once():
    deal, _terms, buyer, _seller = _people_on("terms_agreed")
    buyer.step_up(deal.id)
    key = str(uuid.uuid4())
    first = buyer.post(f"/api/deals/{deal.id}/fund/", HTTP_IDEMPOTENCY_KEY=key)
    second = buyer.post(f"/api/deals/{deal.id}/fund/", HTTP_IDEMPOTENCY_KEY=key)
    assert first.status_code == second.status_code == 200
    assert first.json() == second.json()
    assert EscrowTransaction.objects.filter(deal=deal).count() == 1


def test_a_reused_key_with_a_different_body_is_422():
    deal, _terms, buyer, _seller = _people_on("terms_agreed")
    buyer.step_up(deal.id)
    key = str(uuid.uuid4())
    _ok(buyer.post(f"/api/deals/{deal.id}/fund/", HTTP_IDEMPOTENCY_KEY=key))
    response = buyer.post(f"/api/deals/{deal.id}/fund/", {"something": "else"}, HTTP_IDEMPOTENCY_KEY=key)
    assert response.status_code == 422


def test_a_new_key_after_success_is_refused_by_the_state_machine():
    """The idempotency key is the second layer. A double tap that somehow
    got two different keys still can't fund twice (CLAUDE.md 5.5)."""
    deal, _terms, buyer, _seller = _people_on("terms_agreed")
    buyer.step_up(deal.id)
    _ok(buyer.post(f"/api/deals/{deal.id}/fund/", HTTP_IDEMPOTENCY_KEY=str(uuid.uuid4())))
    again = buyer.post(f"/api/deals/{deal.id}/fund/", HTTP_IDEMPOTENCY_KEY=str(uuid.uuid4()))
    assert again.status_code == 409
    assert EscrowTransaction.objects.filter(deal=deal).count() == 1


def test_a_step_up_on_one_deal_does_not_unlock_another():
    deal_a, _t, buyer_a, _s = _people_on("terms_agreed")
    deal_b, _t2, buyer_b, _s2 = _people_on("terms_agreed")
    # Make buyer_a also the buyer on deal_b, then step up only for deal_a.
    party = deal_b.parties.get(role=DealRole.BUYER)
    party.user = buyer_a.user
    party.save(update_fields=["user"])
    buyer_a.step_up(deal_a.id)
    response = buyer_a.post(f"/api/deals/{deal_b.id}/fund/", HTTP_IDEMPOTENCY_KEY=str(uuid.uuid4()))
    assert response.status_code == 403
    assert response.json()["code"] == "step_up_required"


def test_release_needs_a_step_up():
    deal, _terms, buyer, _seller = _people_on("handoff_confirmed")
    response = buyer.post(f"/api/deals/{deal.id}/approve-release/", HTTP_IDEMPOTENCY_KEY=str(uuid.uuid4()))
    assert response.status_code == 403
    buyer.step_up(deal.id)
    _ok(buyer.post(f"/api/deals/{deal.id}/approve-release/", HTTP_IDEMPOTENCY_KEY=str(uuid.uuid4())))


# --- Invites ---


def test_invite_link_works_once():
    deal, *_ = _people_on("created")
    creator = Person.__new__(Person)
    creator.user = deal.created_by
    creator.client = APIClient()
    creator.client.force_login(deal.created_by)
    invited = _ok(creator.post(f"/api/deals/{deal.id}/invite/", {"contact": "someone@example.com"}))
    token = invited["invite_url"].split("/join/")[1]

    # The creator opening their own link can't become the other side.
    assert creator.post("/api/invites/claim/", {"token": token}).status_code == 409

    first, second = Person(), Person()
    _ok(first.post("/api/invites/claim/", {"token": token}))
    # Opening it again is harmless for the person who claimed it...
    _ok(first.post("/api/invites/claim/", {"token": token}))
    # ...and useless to anyone else.
    assert second.post("/api/invites/claim/", {"token": token}).status_code == 409
    assert deal.events.filter(event_type="party_joined").count() == 1


def test_a_tampered_invite_link_is_refused():
    response = Person().post("/api/invites/claim/", {"token": "not-a-real-token"})
    assert response.status_code == 409
    assert "isn't valid" in response.json()["detail"]


def test_inviting_twice_is_refused():
    deal, *_ = _people_on("invited")
    creator = APIClient()
    creator.force_login(deal.created_by)
    response = creator.post(f"/api/deals/{deal.id}/invite/", {"contact": "x@example.com"}, format="json")
    assert response.status_code == 409


def test_create_deal_validates_the_vin():
    response = Person().post("/api/deals/", {"role": "buyer", "vin": "IOQ12345678901234", "asking_price_cents": 100})
    assert response.status_code == 400
    assert "vin" in response.json()


def test_identity_check_cannot_be_started_twice():
    deal, _terms, buyer, _seller = _people_on("invited")
    _ok(buyer.post(f"/api/deals/{deal.id}/verify-identity/"))
    again = buyer.post(f"/api/deals/{deal.id}/verify-identity/")
    assert again.status_code == 409
    assert "in progress" in again.json()["detail"]
    assert _deal(buyer, deal.id)["parties"][0]["identity_status"] == "pending"


# --- Invite preview (CLAUDE.md D17: looking never needs an account) ---


def _invite_token(deal):
    creator = APIClient()
    creator.force_login(deal.created_by)
    url = creator.post(f"/api/deals/{deal.id}/invite/", {"contact": "x@example.com"}, format="json").json()["invite_url"]
    return url.split("/join/")[1]


def test_invite_preview_works_signed_out():
    deal, *_ = _people_on("created")
    token = _invite_token(deal)
    preview = _ok(APIClient().get(f"/api/invites/preview/?token={token}"))
    assert preview["status"] == "open"
    assert preview["deal_id"] is None  # nothing to open until they join
    assert preview["details"] == {
        "vin": deal.vin,
        "asking_price_cents": deal.asking_price_cents,
        "invited_by_first_name": deal.created_by.get_short_name(),
        "your_role": DealRole.SELLER,
    }


def test_invite_preview_after_joining():
    deal, *_ = _people_on("created")
    token = _invite_token(deal)
    joiner, stranger = Person(), Person()
    _ok(joiner.post("/api/invites/claim/", {"token": token}))

    mine = _ok(joiner.get(f"/api/invites/preview/?token={token}"))
    assert mine["status"] == "joined"
    assert mine["deal_id"] == str(deal.id)

    # A forwarded link shows nothing about the deal to anyone else.
    for client in (stranger.client, APIClient()):
        theirs = _ok(client.get(f"/api/invites/preview/?token={token}"))
        assert theirs == {"status": "taken", "deal_id": None, "details": None}


def test_invite_preview_for_the_sender():
    deal, *_ = _people_on("created")
    token = _invite_token(deal)
    creator = APIClient()
    creator.force_login(deal.created_by)
    preview = _ok(creator.get(f"/api/invites/preview/?token={token}"))
    assert preview["status"] == "own_link"
    assert preview["deal_id"] == str(deal.id)


def test_invite_preview_for_a_cancelled_deal():
    deal, *_ = _people_on("created")
    token = _invite_token(deal)
    from apps.deals import services

    services.cancel_deal(deal=deal)
    assert _ok(APIClient().get(f"/api/invites/preview/?token={token}")) == {
        "status": "closed",
        "deal_id": None,
        "details": None,
    }


def test_invite_preview_rejects_a_bad_link():
    assert APIClient().get("/api/invites/preview/?token=nope").status_code == 409
    assert APIClient().get("/api/invites/preview/").status_code == 400


# --- The inspection window over HTTP (CLAUDE.md D18) ---


def test_after_the_handoff_the_buyer_reports_with_a_reason_from_the_list():
    deal, _terms, buyer, _seller = _people_on("handoff_confirmed")
    shown = _deal(buyer, deal.id)
    assert shown["release"]["release_due_at"] is not None
    assert shown["terms"]["inspection_window_hours"] == 48

    refused = buyer.post(f"/api/deals/{deal.id}/dispute/", {"reason": "Changed my mind"})
    assert refused.status_code == 409
    deal_json = _ok(
        buyer.post(f"/api/deals/{deal.id}/dispute/", {"reason": "Title is salvage", "reason_code": "title_problem"})
    )
    assert deal_json["state"] == DealState.DISPUTED


def test_the_seller_confirms_the_return_with_a_step_up():
    deal, _terms, buyer, seller = _people_on("handoff_confirmed")
    _ok(buyer.post(f"/api/deals/{deal.id}/dispute/", {"reason": "VIN plate differs", "reason_code": "vin_mismatch"}))
    assert "confirm_return" in _deal(seller, deal.id)["available_actions"]

    buyer.step_up(deal.id)
    not_seller = buyer.post(f"/api/deals/{deal.id}/confirm-return/", HTTP_IDEMPOTENCY_KEY=str(uuid.uuid4()))
    assert not_seller.status_code == 403

    key = str(uuid.uuid4())
    refused = seller.post(f"/api/deals/{deal.id}/confirm-return/", HTTP_IDEMPOTENCY_KEY=key)
    assert refused.json()["code"] == "step_up_required"
    seller.step_up(deal.id)
    deal_json = _ok(seller.post(f"/api/deals/{deal.id}/confirm-return/", HTTP_IDEMPOTENCY_KEY=key))
    assert deal_json["release"]["seller_confirmed_return"] is True
    drain_outbox()
    assert _deal(buyer, deal.id)["state"] == DealState.REFUNDED
