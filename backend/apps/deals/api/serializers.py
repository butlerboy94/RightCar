# What the deal API sends and accepts. build_deal_detail() assembles one
# deal as the signed-in person should see it, and the Serializer classes
# describe that shape for the OpenAPI schema, which `make types` turns
# into the frontend's TypeScript types (CLAUDE.md section 5.8).
#
# Every amount is integer cents (CLAUDE.md section 7). Anything the UI
# shows that needs arithmetic (the buyer's total, the seller's proceeds)
# is computed here, never in the frontend (section 11).
from rest_framework import serializers

from apps.core.demo import is_demo_mode
from apps.documents.models import Document
from apps.documents.services import CONSENT_TEXT, current_documents
from apps.documents.storage import Variant, create_view_url
from apps.identity.models import VerificationStatus
from apps.payments.models import EscrowTransactionKind, EscrowTransactionStatus

from ..invites import invite_url
from ..models import Deal, DealParty, DealRole, OdometerStatus
from ..rules import get_identity_max_attempts
from ..services import HANDOFF_PROBLEM_REASONS
from ..states import TERMINAL_STATES, DealState
from .actions import ALL_ACTIONS, available_actions

# --- Output shapes ---


class VehicleSerializer(serializers.Serializer):
    vin = serializers.CharField()
    year = serializers.IntegerField(allow_null=True)
    make = serializers.CharField()
    model = serializers.CharField()
    decoded = serializers.BooleanField()


class TitleCheckSerializer(serializers.Serializer):
    passed = serializers.BooleanField()
    has_lien = serializers.BooleanField()
    maryland_title = serializers.BooleanField()


class PartySerializer(serializers.Serializer):
    role = serializers.ChoiceField(choices=DealRole.choices)
    is_me = serializers.BooleanField()
    joined = serializers.BooleanField()
    # First name only, and only once they've joined. Both people are about
    # to meet in person, but their full legal name only appears on the
    # signed documents.
    first_name = serializers.CharField(allow_null=True)
    # needs_retry and rejected are only ever shown to the person
    # themselves. The other side never learns why a check didn't pass
    # (CLAUDE.md D19), they see not_started.
    identity_status = serializers.ChoiceField(choices=["not_started", "pending", "verified", "needs_retry", "rejected"])
    # How many more identity checks this person gets on this deal. Only
    # for yourself, null for the other person.
    identity_attempts_left = serializers.IntegerField(allow_null=True)


class TermsSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    version = serializers.IntegerField()
    price_cents = serializers.IntegerField()
    buyer_fee_cents = serializers.IntegerField()
    seller_fee_cents = serializers.IntegerField()
    total_due_from_buyer_cents = serializers.IntegerField()
    seller_proceeds_cents = serializers.IntegerField()
    handoff_details = serializers.CharField(allow_blank=True)
    inspection_window_hours = serializers.IntegerField()
    accepted_by_buyer = serializers.BooleanField()
    accepted_by_seller = serializers.BooleanField()
    created_at = serializers.DateTimeField()


class FundingSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=["not_started", "pending", "completed"])
    amount_cents = serializers.IntegerField(allow_null=True)


class DocumentSummarySerializer(serializers.Serializer):
    id = serializers.UUIDField()
    kind = serializers.CharField()
    title = serializers.CharField()
    version = serializers.IntegerField()
    status = serializers.CharField()
    # The fingerprint of the exact PDF behind view_url. Signing sends it
    # back, so nobody signs a version they didn't see.
    content_sha256 = serializers.CharField()
    # Fresh 15-minute, user-bound links (CLAUDE.md D14), new on every
    # fetch. Relative, served through the same origin as the app (D15).
    view_url = serializers.CharField()
    signed_view_url = serializers.CharField(allow_null=True)
    signed_by_me = serializers.BooleanField()
    signed_by_other = serializers.BooleanField()


class OdometerSerializer(serializers.Serializer):
    reading_miles = serializers.IntegerField(allow_null=True)
    status = serializers.ChoiceField(choices=OdometerStatus.choices)


class HandoffSerializer(serializers.Serializer):
    buyer_confirmed = serializers.BooleanField()
    seller_confirmed = serializers.BooleanField()


class ReleaseSerializer(serializers.Serializer):
    buyer_approved = serializers.BooleanField()
    escrow_confirmed = serializers.BooleanField()
    # The end of the inspection window (CLAUDE.md D18), null until both
    # confirm the handoff. The UI counts down to it.
    release_due_at = serializers.DateTimeField(allow_null=True)
    # The window ended with no problem reported and escrow was asked to
    # release, nobody tapped anything.
    auto_release_requested = serializers.BooleanField()
    # After a problem reported once the car changed hands: the seller
    # confirmed the car, keys, and title are back, so escrow is returning
    # the buyer's money.
    seller_confirmed_return = serializers.BooleanField()


class DealDetailSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    state = serializers.ChoiceField(choices=DealState.choices)
    my_role = serializers.ChoiceField(choices=DealRole.choices)
    is_creator = serializers.BooleanField()
    is_demo_mode = serializers.BooleanField()
    created_at = serializers.DateTimeField()
    updated_at = serializers.DateTimeField()
    asking_price_cents = serializers.IntegerField()
    vehicle = VehicleSerializer()
    title_check = TitleCheckSerializer(allow_null=True)
    parties = PartySerializer(many=True)
    # Only for the person who created the deal, only until the other
    # person joins.
    invite_url = serializers.CharField(allow_null=True)
    # The email or phone number the creator typed when inviting, same
    # visibility as invite_url. RightCar doesn't send anything to it yet,
    # the frontend uses it to fill in the creator's own Messages or Mail app.
    invite_contact = serializers.CharField(allow_null=True)
    terms = TermsSerializer(allow_null=True)
    funding = FundingSerializer()
    odometer = OdometerSerializer()
    documents = DocumentSummarySerializer(many=True)
    consent_text = serializers.CharField()
    handoff = HandoffSerializer()
    release = ReleaseSerializer()
    available_actions = serializers.ListField(child=serializers.ChoiceField(choices=ALL_ACTIONS))


class DealSummarySerializer(serializers.Serializer):
    """One row in the "my deals" list."""

    id = serializers.UUIDField()
    state = serializers.ChoiceField(choices=DealState.choices)
    my_role = serializers.ChoiceField(choices=DealRole.choices)
    vehicle = VehicleSerializer()
    price_cents = serializers.IntegerField()
    updated_at = serializers.DateTimeField()
    needs_my_action = serializers.BooleanField()


# --- Building the payload ---


def _vehicle(deal: Deal) -> dict:
    vehicle = getattr(deal, "vehicle", None)
    return {
        "vin": deal.vin,
        "year": vehicle.year if vehicle else None,
        "make": vehicle.make if vehicle else "",
        "model": vehicle.model if vehicle else "",
        "decoded": bool(vehicle and vehicle.decoded_at),
    }


def _title_check(deal: Deal) -> dict | None:
    vehicle = getattr(deal, "vehicle", None)
    check = getattr(vehicle, "title_check", None) if vehicle else None
    if check is None:
        return None
    return {"passed": check.passed, "has_lien": check.has_lien, "maryland_title": check.maryland_title}


def _identity_status(party: DealParty, is_me: bool) -> str:
    if party.identity_verified_at is not None:
        return "verified"
    latest = party.verification_requests.order_by("-created_at").first()
    if latest is None:
        return "not_started"
    if latest.status == VerificationStatus.PENDING:
        return "pending"
    # Why someone's check didn't pass is theirs alone (CLAUDE.md D19).
    if is_me and latest.status == VerificationStatus.RETRY:
        return "needs_retry"
    if is_me and latest.status == VerificationStatus.REJECTED:
        return "rejected"
    return "not_started"


def _party(party: DealParty, me: DealParty) -> dict:
    is_me = party.pk == me.pk
    return {
        "role": party.role,
        "is_me": is_me,
        "joined": party.user_id is not None,
        "first_name": party.user.get_short_name() if party.user else None,
        "identity_status": _identity_status(party, is_me),
        "identity_attempts_left": (
            max(0, get_identity_max_attempts() - party.verification_requests.count()) if is_me else None
        ),
    }


def _terms(deal: Deal) -> dict | None:
    terms = deal.terms_versions.first()
    if terms is None:
        return None
    return {
        "id": terms.id,
        "version": terms.version,
        "price_cents": terms.price_cents,
        "buyer_fee_cents": terms.buyer_fee_cents,
        "seller_fee_cents": terms.seller_fee_cents,
        "total_due_from_buyer_cents": terms.total_due_from_buyer_cents,
        "seller_proceeds_cents": terms.seller_proceeds_cents,
        "handoff_details": terms.handoff_details,
        "inspection_window_hours": terms.inspection_window_hours,
        "accepted_by_buyer": terms.accepted_by_buyer_at is not None,
        "accepted_by_seller": terms.accepted_by_seller_at is not None,
        "created_at": terms.created_at,
    }


def _funding(deal: Deal) -> dict:
    txn = deal.escrow_transactions.filter(kind=EscrowTransactionKind.FUNDING).order_by("-created_at").first()
    if txn is None:
        return {"status": "not_started", "amount_cents": None}
    status = "completed" if txn.status == EscrowTransactionStatus.COMPLETED else "pending"
    return {"status": status, "amount_cents": txn.amount_cents}


def _document(document: Document, me: DealParty, user) -> dict:
    signer_ids = set(document.signatures.values_list("party_id", flat=True))
    return {
        "id": document.id,
        "kind": document.kind,
        "title": document.get_kind_display(),
        "version": document.version,
        "status": document.status,
        "content_sha256": document.content_sha256,
        "view_url": create_view_url(document=document, user=user, variant=Variant.UNSIGNED),
        "signed_view_url": (
            create_view_url(document=document, user=user, variant=Variant.SIGNED)
            if document.signed_storage_key
            else None
        ),
        "signed_by_me": me.pk in signer_ids,
        "signed_by_other": bool(signer_ids - {me.pk}),
    }


def build_deal_detail(deal: Deal, party: DealParty, user) -> dict:
    """One deal, as `party` (the signed-in user's side of it) sees it."""
    other = next((p for p in deal.parties.all() if p.pk != party.pk), None)
    show_invite = (
        deal.created_by_id == user.pk
        and other is not None
        and other.user_id is None
        and deal.state in (DealState.CREATED, DealState.INVITED)
    )
    return {
        "id": deal.id,
        "state": deal.state,
        "my_role": party.role,
        "is_creator": deal.created_by_id == user.pk,
        "is_demo_mode": is_demo_mode(),
        "created_at": deal.created_at,
        "updated_at": deal.updated_at,
        "asking_price_cents": deal.asking_price_cents,
        "vehicle": _vehicle(deal),
        "title_check": _title_check(deal),
        "parties": [_party(p, party) for p in deal.parties.order_by("role")],
        "invite_url": invite_url(other) if show_invite and other is not None else None,
        "invite_contact": (other.invited_contact or None) if show_invite and other is not None else None,
        "terms": _terms(deal),
        "funding": _funding(deal),
        "odometer": {"reading_miles": deal.odometer_reading_miles, "status": deal.odometer_status},
        "documents": [_document(d, party, user) for d in current_documents(deal)],
        "consent_text": CONSENT_TEXT,
        "handoff": {
            "buyer_confirmed": deal.buyer_confirmed_handoff_at is not None,
            "seller_confirmed": deal.seller_confirmed_handoff_at is not None,
        },
        "release": {
            "buyer_approved": deal.buyer_approved_release_at is not None,
            "escrow_confirmed": deal.escrow_release_confirmed,
            "release_due_at": deal.release_due_at,
            "auto_release_requested": deal.auto_release_requested_at is not None,
            "seller_confirmed_return": deal.seller_confirmed_return_at is not None,
        },
        "available_actions": available_actions(deal, party),
    }


def build_deal_summary(deal: Deal, party: DealParty) -> dict:
    terms = deal.terms_versions.first()
    # Cancel and dispute are always on offer, they aren't "your turn". A
    # finished deal is never "your turn" either: the buyer's titling
    # checklist on a closed deal is follow-up work, not a step in the deal.
    actions = [a for a in available_actions(deal, party) if a not in ("cancel", "dispute")]
    if deal.state in TERMINAL_STATES:
        actions = []
    return {
        "id": deal.id,
        "state": deal.state,
        "my_role": party.role,
        "vehicle": _vehicle(deal),
        "price_cents": terms.price_cents if terms else deal.asking_price_cents,
        "updated_at": deal.updated_at,
        "needs_my_action": bool(actions),
    }


# --- Inputs ---


class CreateDealSerializer(serializers.Serializer):
    role = serializers.ChoiceField(choices=DealRole.choices, help_text="Which side of the sale you're on.")
    vin = serializers.RegexField(r"^[A-HJ-NPR-Za-hj-npr-z0-9]{17}$", help_text="17 characters, no I, O, or Q.")
    asking_price_cents = serializers.IntegerField(min_value=1)

    def validate_vin(self, value: str) -> str:
        return value.upper()


class InviteSerializer(serializers.Serializer):
    contact = serializers.CharField(max_length=255, help_text="The other person's email or phone number.")


class InviteResultSerializer(serializers.Serializer):
    deal = DealDetailSerializer()
    invite_url = serializers.CharField()


class ClaimInviteSerializer(serializers.Serializer):
    token = serializers.CharField()


class InvitePreviewDetailsSerializer(serializers.Serializer):
    vin = serializers.CharField()
    asking_price_cents = serializers.IntegerField()
    invited_by_first_name = serializers.CharField()
    your_role = serializers.ChoiceField(choices=DealRole.choices)


class InvitePreviewSerializer(serializers.Serializer):
    """GET /api/invites/preview/. status: "open" (anyone can join),
    "joined" (you already did), "own_link" (you sent it), "taken"
    (someone else joined), "closed" (the deal ended). details only for
    the first three, see apps/deals/invites.py."""

    status = serializers.ChoiceField(choices=["open", "joined", "own_link", "taken", "closed"])
    deal_id = serializers.UUIDField(allow_null=True)
    details = InvitePreviewDetailsSerializer(allow_null=True)


class ClaimInviteResultSerializer(serializers.Serializer):
    deal_id = serializers.UUIDField()


class ProposeTermsSerializer(serializers.Serializer):
    price_cents = serializers.IntegerField(min_value=1)
    handoff_details = serializers.CharField(max_length=2000, required=False, allow_blank=True, default="")


class AcceptTermsSerializer(serializers.Serializer):
    terms_id = serializers.UUIDField(help_text="The exact terms version you reviewed.")


class RecordOdometerSerializer(serializers.Serializer):
    reading_miles = serializers.IntegerField(min_value=0, max_value=2_000_000)
    status = serializers.ChoiceField(choices=OdometerStatus.choices, default=OdometerStatus.ACTUAL)


class SignDocumentSerializer(serializers.Serializer):
    document_id = serializers.UUIDField()
    typed_name = serializers.CharField(max_length=200)
    viewed_sha256 = serializers.CharField(max_length=64)


class DisputeSerializer(serializers.Serializer):
    reason = serializers.CharField(max_length=2000)
    # Required once both confirmed the handoff, and only then (CLAUDE.md
    # D18): the sale is as-is, so the buyer picks what doesn't match.
    reason_code = serializers.ChoiceField(
        choices=list(HANDOFF_PROBLEM_REASONS.items()), required=False, allow_blank=True, default=""
    )
