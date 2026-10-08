# Approves immediately. A real provider (Persona) would take real time
# and could ask for another try or decline, this exists to exercise the
# full outbox -> adapter -> webhook -> processing pipeline honestly
# without a real partner chosen yet (CLAUDE.md section 4, D10). Mocks are
# clearly labeled in the UI (CLAUDE.md section 17 rule 14).
#
# To try the other outcomes in the demo (CLAUDE.md D19), sign up with
# "+idretry" or "+iddecline" in the email address, for example
# you+idretry@example.com. Every check for that person then asks for
# another try, or is declined.
import json
import uuid

from apps.identity.models import VerificationRequest
from apps.integrations.webhooks.ingest import ingest_webhook, provider_secret
from apps.integrations.webhooks.signatures import sign_payload

from .base import IdentityAdapter

PROVIDER_NAME = "identity_mock"


def _event_type_for(verification_request: VerificationRequest) -> str:
    """The simulated result, picked by a marker in the email address."""
    user = verification_request.party.user
    email = (user.email if user else "").lower()
    if "+iddecline" in email:
        return "verification.declined"
    if "+idretry" in email:
        return "verification.retry"
    return "verification.approved"


class MockIdentityAdapter(IdentityAdapter):
    def start_verification(self, verification_request: VerificationRequest) -> str:
        reference = f"mock-identity-{uuid.uuid4()}"
        payload = {
            "event_id": f"evt_{uuid.uuid4()}",
            "event_type": _event_type_for(verification_request),
            "verification_request_id": str(verification_request.id),
            "provider_reference": reference,
        }
        payload_bytes = json.dumps(payload).encode()
        signature = sign_payload(payload_bytes, str(provider_secret(PROVIDER_NAME)))

        # A real provider would call our /webhooks/identity_mock/
        # endpoint over HTTP, later, asynchronously. There is nothing
        # for the mock to actually wait on, so it calls straight into
        # the same ingestion function that endpoint uses, simulating
        # instant delivery of the same signed payload a real HTTP
        # request would carry.
        result = ingest_webhook(provider=PROVIDER_NAME, payload_bytes=payload_bytes, signature=signature)
        if result.created:
            from apps.integrations.tasks import process_inbound_webhook

            process_inbound_webhook.delay(str(result.webhook.id))
        return reference
