# Start verification, handle the result. The outbound call to the
# provider and the inbound webhook that eventually resolves it are two
# separate steps connected by the outbox and the InboundWebhook table
# (CLAUDE.md section 5.3, 5.4), never a direct call from here.
from django.utils import timezone

from apps.deals.models import DealParty
from apps.integrations.models import OutboxMessage
from apps.integrations.outbox import enqueue

from .adapters import get_identity_adapter
from .models import VerificationRequest, VerificationStatus


def start_verification(*, party: DealParty) -> VerificationRequest:
    """Kicks off identity verification for one party. Represents the
    party submitting their ID. The actual call to the provider happens
    later, via the outbox, not here.

    Refuses a second check while one is pending or after one was
    approved, so a double tap never runs (and, with a real provider,
    pays for) two identity checks."""
    # Local import: apps.deals.services imports this app's services back
    # through verify_party_identity's callers.
    from apps.deals.services import DealActionError
    from apps.deals.states import DealState

    if party.user_id is None:
        raise DealActionError("This person hasn't joined the deal yet.")
    if party.deal.state not in (DealState.CREATED, DealState.INVITED):
        raise DealActionError("Identity checks happen at the start of the deal.")
    if party.identity_verified_at is not None:
        raise DealActionError("Your identity is already verified.")
    if party.verification_requests.filter(status=VerificationStatus.PENDING).exists():
        raise DealActionError("Your identity check is already in progress.")
    request = VerificationRequest.objects.create(party=party, provider="mock")
    enqueue(
        deal=party.deal,
        kind="identity.start_verification",
        payload={"verification_request_id": str(request.id)},
    )
    return request


def handle_outbox_start_verification(message: OutboxMessage) -> None:
    """OutboxMessage handler (apps.integrations.tasks.sweep_outbox): the
    actual outbound call to the identity adapter."""
    request = VerificationRequest.objects.get(pk=message.payload["verification_request_id"])
    reference = get_identity_adapter().start_verification(request)
    request.provider_reference = reference
    request.save(update_fields=["provider_reference", "updated_at"])


def handle_identity_webhook(payload: dict) -> None:
    """InboundWebhook handler (apps.integrations.tasks.process_inbound_webhook):
    applies a verification result to the deal. Idempotent: a webhook
    delivered twice for an already-resolved request is a no-op, on top
    of the InboundWebhook table's own (provider, event_id) uniqueness
    already preventing it from being processed twice in the first place."""
    request = VerificationRequest.objects.get(pk=payload["verification_request_id"])
    if request.status != VerificationStatus.PENDING:
        return

    approved = payload["event_type"] == "verification.approved"
    request.status = VerificationStatus.APPROVED if approved else VerificationStatus.REJECTED
    request.resolved_at = timezone.now()
    request.save(update_fields=["status", "resolved_at", "updated_at"])

    if approved:
        # Local import: apps.deals.services already imports apps.payments
        # and, once wired up below, will chain into apps.vehicles too,
        # importing apps.deals.services at module level here risks a
        # future circular import as those chains grow.
        from apps.deals import services as deal_services

        deal_services.verify_party_identity(party=request.party)
    # TODO(product decision, not a CLAUDE.md section 18 legal/Maryland
    # item): what happens to a deal on a REJECTED identity check isn't
    # decided yet, dispute it, cancel it, manual ops review? The mock
    # always approves, so this doesn't block anything today.
