# /api/deals/: the deal workflow over HTTP. Every endpoint is a thin
# wrapper around a service function (apps/deals/services.py and friends),
# which is where the rules live. The views only do HTTP things: find the
# caller's side of the deal, check their role for money actions, require
# step-up and an idempotency key where CLAUDE.md sections 5.5 and 8 say
# so, and return the refreshed deal.
#
# A deal someone isn't a party to is a 404, not a 403, so the API never
# confirms that a deal id exists to someone who shouldn't know.
import json

from django.db.models import Prefetch
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from apps.accounts.step_up import require_step_up
from apps.core.api import client_ip
from apps.core.idempotency import run_idempotent
from apps.documents.models import Document
from apps.documents.services import sign_document
from apps.identity.services import start_verification

from .. import invites, services
from ..models import Deal, DealParty, DealRole
from . import serializers as s

IDEMPOTENCY_HEADER = OpenApiParameter(
    name="Idempotency-Key",
    location=OpenApiParameter.HEADER,
    required=True,
    description="A UUID made when the money drawer opened, reused on every retry (CLAUDE.md section 5.5).",
)


def _idempotency_key(request) -> str:
    key = request.headers.get("Idempotency-Key", "").strip()
    if not key or len(key) > 64:
        raise ValidationError({"detail": "Money actions need an Idempotency-Key header (a UUID)."})
    return key


def _as_json(data) -> dict:
    """A serializer's output as plain JSON types, so it can be stored as
    an idempotent response and replayed byte for byte."""
    return json.loads(json.dumps(data))


class DealViewSet(viewsets.ViewSet):
    """Deals the signed-in person is a buyer or seller on."""

    # Deal ids are UUIDs (apps.core.models.BaseModel), which also tells
    # the OpenAPI schema the path parameter's type.
    lookup_value_converter = "uuid"

    def _deal_and_party(self, pk) -> tuple[Deal, DealParty]:
        deal = get_object_or_404(
            Deal.objects.prefetch_related(Prefetch("parties", queryset=DealParty.objects.select_related("user"))),
            pk=pk,
            parties__user=self.request.user,
        )
        party = next(p for p in deal.parties.all() if p.user_id == self.request.user.pk)
        return deal, party

    def _detail(self, pk) -> dict:
        """The deal re-read from the database after an action, so the
        response always reflects what the action actually did."""
        deal, party = self._deal_and_party(pk)
        return _as_json(s.DealDetailSerializer(s.build_deal_detail(deal, party, self.request.user)).data)

    def _require_buyer(self, party: DealParty, message: str) -> None:
        if party.role != DealRole.BUYER:
            raise PermissionDenied(message)

    # --- Reading ---

    @extend_schema(responses=s.DealSummarySerializer(many=True))
    def list(self, request):
        parties = DealParty.objects.filter(user=request.user).select_related("deal").order_by("-deal__updated_at")
        rows = [s.build_deal_summary(p.deal, p) for p in parties]
        return Response(s.DealSummarySerializer(rows, many=True).data)

    @extend_schema(responses=s.DealDetailSerializer)
    def retrieve(self, request, pk=None):
        return Response(self._detail(pk))

    @extend_schema(request=s.CreateDealSerializer, responses={201: s.DealDetailSerializer})
    def create(self, request):
        data = s.CreateDealSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        deal = services.create_deal(
            creator=request.user,
            role=data.validated_data["role"],
            vin=data.validated_data["vin"],
            asking_price_cents=data.validated_data["asking_price_cents"],
        )
        return Response(self._detail(deal.pk), status=status.HTTP_201_CREATED)

    # --- Getting both people on the deal ---

    @extend_schema(request=s.InviteSerializer, responses=s.InviteResultSerializer)
    @action(detail=True, methods=["post"])
    def invite(self, request, pk=None):
        deal, party = self._deal_and_party(pk)
        if deal.created_by_id != request.user.pk:
            raise PermissionDenied("Only the person who started the deal can invite the other side.")
        data = s.InviteSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        services.invite_second_party(deal=deal, invited_contact=data.validated_data["contact"], actor=request.user)
        invited = deal.parties.exclude(pk=party.pk).get()
        return Response({"deal": self._detail(pk), "invite_url": invites.invite_url(invited)})

    @extend_schema(request=None, responses=s.DealDetailSerializer)
    @action(detail=True, methods=["post"], url_path="verify-identity")
    def verify_identity(self, request, pk=None):
        """Starts the (mock, in demo mode) identity check for the caller."""
        _deal, party = self._deal_and_party(pk)
        start_verification(party=party)
        return Response(self._detail(pk))

    # --- Terms ---

    @extend_schema(request=s.ProposeTermsSerializer, responses=s.DealDetailSerializer)
    @action(detail=True, methods=["post"], url_path="propose-terms")
    def propose_terms(self, request, pk=None):
        deal, _party = self._deal_and_party(pk)
        data = s.ProposeTermsSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        services.propose_terms(
            deal=deal,
            price_cents=data.validated_data["price_cents"],
            handoff_details=data.validated_data["handoff_details"],
        )
        return Response(self._detail(pk))

    @extend_schema(request=s.AcceptTermsSerializer, responses=s.DealDetailSerializer)
    @action(detail=True, methods=["post"], url_path="accept-terms")
    def accept_terms(self, request, pk=None):
        deal, party = self._deal_and_party(pk)
        data = s.AcceptTermsSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        terms = get_object_or_404(deal.terms_versions, pk=data.validated_data["terms_id"])
        services.accept_terms(terms=terms, role=party.role, actor=request.user, ip_address=client_ip(request))
        return Response(self._detail(pk))

    # --- Money: step-up plus an idempotency key (CLAUDE.md 5.5, 8) ---

    @extend_schema(request=None, responses=s.DealDetailSerializer, parameters=[IDEMPOTENCY_HEADER])
    @action(detail=True, methods=["post"])
    def fund(self, request, pk=None):
        deal, party = self._deal_and_party(pk)
        self._require_buyer(party, "Only the buyer funds escrow.")
        key = _idempotency_key(request)

        def compute():
            require_step_up(session=request.session, deal_id=deal.id)
            services.start_funding(deal=deal, actor=request.user, ip_address=client_ip(request))
            return self._detail(pk)

        return Response(
            run_idempotent(
                user=request.user, action=f"deals.fund:{deal.id}", key=key, request_data=request.data, compute=compute
            )
        )

    @extend_schema(request=None, responses=s.DealDetailSerializer, parameters=[IDEMPOTENCY_HEADER])
    @action(detail=True, methods=["post"], url_path="approve-release")
    def approve_release(self, request, pk=None):
        deal, party = self._deal_and_party(pk)
        self._require_buyer(party, "Only the buyer releases the funds.")
        key = _idempotency_key(request)

        def compute():
            require_step_up(session=request.session, deal_id=deal.id)
            services.approve_release(deal=deal, actor=request.user, ip_address=client_ip(request))
            return self._detail(pk)

        return Response(
            run_idempotent(
                user=request.user,
                action=f"deals.approve_release:{deal.id}",
                key=key,
                request_data=request.data,
                compute=compute,
            )
        )

    # --- Handoff ---

    @extend_schema(request=s.RecordOdometerSerializer, responses=s.DealDetailSerializer)
    @action(detail=True, methods=["post"], url_path="record-odometer")
    def record_odometer(self, request, pk=None):
        deal, party = self._deal_and_party(pk)
        if party.role != DealRole.SELLER:
            raise PermissionDenied("The seller records the odometer reading.")
        data = s.RecordOdometerSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        services.record_odometer(
            deal=deal,
            odometer_reading_miles=data.validated_data["reading_miles"],
            odometer_status=data.validated_data["status"],
            actor=request.user,
        )
        return Response(self._detail(pk))

    @extend_schema(request=s.SignDocumentSerializer, responses=s.DealDetailSerializer)
    @action(detail=True, methods=["post"], url_path="sign-document")
    def sign_document(self, request, pk=None):
        deal, _party = self._deal_and_party(pk)
        data = s.SignDocumentSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        document = get_object_or_404(Document, pk=data.validated_data["document_id"], deal=deal)
        sign_document(
            document=document,
            user=request.user,
            typed_name=data.validated_data["typed_name"],
            viewed_sha256=data.validated_data["viewed_sha256"],
            ip_address=client_ip(request),
            user_agent=request.headers.get("User-Agent", ""),
        )
        return Response(self._detail(pk))

    @extend_schema(request=None, responses=s.DealDetailSerializer)
    @action(detail=True, methods=["post"], url_path="confirm-handoff")
    def confirm_handoff(self, request, pk=None):
        deal, party = self._deal_and_party(pk)
        services.confirm_handoff(deal=deal, role=party.role, actor=request.user)
        return Response(self._detail(pk))

    # --- Stopping a deal ---

    @extend_schema(request=None, responses=s.DealDetailSerializer)
    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        deal, _party = self._deal_and_party(pk)
        services.cancel_deal(deal=deal, actor=request.user)
        return Response(self._detail(pk))

    @extend_schema(request=s.DisputeSerializer, responses=s.DealDetailSerializer)
    @action(detail=True, methods=["post"])
    def dispute(self, request, pk=None):
        deal, party = self._deal_and_party(pk)
        data = s.DisputeSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        services.report_problem(
            deal=deal,
            party=party,
            reason=data.validated_data["reason"],
            reason_code=data.validated_data["reason_code"],
            actor=request.user,
        )
        return Response(self._detail(pk))

    @extend_schema(request=None, responses=s.DealDetailSerializer, parameters=[IDEMPOTENCY_HEADER])
    @action(detail=True, methods=["post"], url_path="confirm-return")
    def confirm_return(self, request, pk=None):
        """The seller confirms the car, keys, and title are back, which
        asks escrow to return the buyer's money (CLAUDE.md D18). A money
        action, so step-up and an idempotency key, like release."""
        deal, party = self._deal_and_party(pk)
        if party.role != DealRole.SELLER:
            raise PermissionDenied("Only the seller confirms the car is back.")
        key = _idempotency_key(request)

        def compute():
            require_step_up(session=request.session, deal_id=deal.id)
            services.confirm_return(deal=deal, actor=request.user, ip_address=client_ip(request))
            return self._detail(pk)

        return Response(
            run_idempotent(
                user=request.user,
                action=f"deals.confirm_return:{deal.id}",
                key=key,
                request_data=request.data,
                compute=compute,
            )
        )


class ClaimInviteViewSet(viewsets.ViewSet):
    """POST /api/invites/claim/: join a deal from an invite link.
    GET /api/invites/preview/?token=: what the link is for, signed out
    or in (CLAUDE.md D17)."""

    # Both endpoints check a token someone could try to guess, so both
    # share the sign-in rate limit.
    throttle_scope = "auth"

    def get_permissions(self):
        # The preview is the one deal endpoint that works signed out.
        if self.action == "preview":
            return [AllowAny()]
        return super().get_permissions()

    @extend_schema(
        parameters=[OpenApiParameter(name="token", location=OpenApiParameter.QUERY, required=True)],
        responses=s.InvitePreviewSerializer,
    )
    @action(detail=False, methods=["get"])
    def preview(self, request):
        token = request.query_params.get("token", "")
        if not token:
            raise ValidationError({"detail": "This invite link isn't valid."})
        return Response(s.InvitePreviewSerializer(invites.invite_preview(token=token, user=request.user)).data)

    @extend_schema(request=s.ClaimInviteSerializer, responses=s.ClaimInviteResultSerializer)
    @action(detail=False, methods=["post"])
    def claim(self, request):
        data = s.ClaimInviteSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        party = invites.claim_invite(token=data.validated_data["token"], user=request.user, ip_address=client_ip(request))
        return Response({"deal_id": party.deal_id})
