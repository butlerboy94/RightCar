# Always approves, immediately. A real provider (Persona) would take
# real time and could reject, this exists to exercise the full outbox ->
# adapter -> webhook -> processing pipeline honestly without a real
# partner chosen yet (CLAUDE.md section 4, D10). Mocks are clearly
# labeled in the UI once there is one (CLAUDE.md section 17 rule 14).
import json
import uuid

from apps.identity.models import VerificationRequest
from apps.integrations.webhooks.ingest import PROVIDER_SECRETS, ingest_webhook
from apps.integrations.webhooks.signatures import sign_payload

from .base import IdentityAdapter

PROVIDER_NAME = "identity_mock"


class MockIdentityAdapter(IdentityAdapter):
    def start_verification(self, verification_request: VerificationRequest) -> str:
        reference = f"mock-identity-{uuid.uuid4()}"
        payload = {
            "event_id": f"evt_{uuid.uuid4()}",
            "event_type": "verification.approved",
            "verification_request_id": str(verification_request.id),
            "provider_reference": reference,
        }
        payload_bytes = json.dumps(payload).encode()
        signature = sign_payload(payload_bytes, PROVIDER_SECRETS[PROVIDER_NAME])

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
