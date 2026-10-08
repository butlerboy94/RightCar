# Start verification, handle the result. The outbound call to the
# provider and the inbound webhook that eventually resolves it are two
# separate steps connected by the outbox and the InboundWebhook table
# (CLAUDE.md section 5.3, 5.4), never a direct call from here.
#
# A check can pass, ask for another try (a blurry photo), or be declined.
# Another try is allowed up to IDENTITY_MAX_ATTEMPTS checks per person per
# deal. A decline, or running out of tries, cancels the deal, and the
# other person is never told why (CLAUDE.md D19).
from django.utils import timezone

from apps.deals.models import DealParty
from apps.integrations.models import OutboxMessage
from apps.integrations.outbox import enqueue

from .adapters import get_identity_adapter
from .models import VerificationRequest, VerificationStatus

# The provider's result, by webhook event type. Anything else is an
# error, never treated as a decline: an event we don't understand must
# not cancel someone's deal.
_OUTCOMES = {
    "verification.approved": VerificationStatus.APPROVED,
    "verification.retry": VerificationStatus.RETRY,
    "verification.declined": VerificationStatus.REJECTED,
}


def start_verification(*, party: DealParty) -> VerificationRequest:
    """Kicks off identity verification for one party. Represents the
    party submitting their ID. The actual call to the provider happens
    later, via the outbox, not here.

    Refuses a second check while one is pending or after one was
    approved, so a double tap never runs (and, with a real provider,
    pays for) two identity checks."""
    # Local import: apps.deals.services imports this app's services back
    # through verify_party_identity's callers.
    from apps.deals.rules import get_identity_max_attempts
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
    if party.verification_requests.filter(status=VerificationStatus.REJECTED).exists():
        raise DealActionError("Your identity couldn't be verified, so this deal can't go ahead.")
    if party.verification_requests.count() >= get_identity_max_attempts():
        raise DealActionError("You've used all your tries at the identity check on this deal.")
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
    # Local imports: apps.deals.services already imports apps.payments
    # and chains into apps.vehicles too, importing it at module level
    # here risks a circular import as those chains grow.
    from apps.deals import services as deal_services
    from apps.deals.rules import get_identity_max_attempts

    request = VerificationRequest.objects.get(pk=payload["verification_request_id"])
    if request.status != VerificationStatus.PENDING:
        return
    outcome = _OUTCOMES.get(payload["event_type"])
    if outcome is None:
        raise ValueError(f"Unknown identity event type {payload['event_type']!r}.")

    request.status = outcome
    request.resolved_at = timezone.now()
    request.save(update_fields=["status", "resolved_at", "updated_at"])

    party = request.party
    if outcome == VerificationStatus.APPROVED:
        deal_services.verify_party_identity(party=party)
        return
    out_of_tries = party.verification_requests.count() >= get_identity_max_attempts()
    if outcome == VerificationStatus.RETRY and not out_of_tries:
        return  # They can try again from the verify screen.
    _cancel_for_failed_identity(party=party, declined=outcome == VerificationStatus.REJECTED)


def _cancel_for_failed_identity(*, party: DealParty, declined: bool) -> None:
    """Cancels the deal after a decline or the last failed try (CLAUDE.md
    D19). Identity checks happen before funding, so no money or fee is
    involved. The reason is for ops only: the other person's screen just
    says the deal was cancelled."""
    from apps.deals import services as deal_services
    from apps.deals.states import DealState

    deal = party.deal
    # Identity checks only run in these two states (start_verification).
    if deal.state not in (DealState.CREATED, DealState.INVITED):
        return  # Already cancelled or expired meanwhile.
    why = "was declined" if declined else "needed another try too many times"
    deal_services.cancel_deal(deal=deal, reason=f"The {party.role}'s identity check {why}.")
