# Every method succeeds immediately, real escrow settlement (a wire
# transfer, per CLAUDE.md D3's known problem with Escrow.com) would take
# days, not seconds, this exists purely to exercise the outbox ->
# adapter -> webhook -> processing pipeline honestly (CLAUDE.md section
# 4, D10) without a real partner chosen yet (CLAUDE.md section 18).
import json
import uuid

from apps.integrations.webhooks.ingest import ingest_webhook, provider_secret
from apps.integrations.webhooks.signatures import sign_payload
from apps.payments.models import EscrowTransaction

from .escrow_base import EscrowAdapter

PROVIDER_NAME = "escrow_mock"


class MockEscrowAdapter(EscrowAdapter):
    def create_funding_transaction(self, transaction: EscrowTransaction) -> str:
        return self._complete(transaction, "funding.completed")

    def release_funds(self, transaction: EscrowTransaction) -> str:
        return self._complete(transaction, "release.completed")

    def refund_funds(self, transaction: EscrowTransaction) -> str:
        return self._complete(transaction, "refund.completed")

    def _complete(self, transaction: EscrowTransaction, event_type: str) -> str:
        reference = f"mock-escrow-{transaction.kind}-{uuid.uuid4()}"
        payload = {
            "event_id": f"evt_{uuid.uuid4()}",
            "event_type": event_type,
            "escrow_transaction_id": str(transaction.id),
            "provider_reference": reference,
        }
        payload_bytes = json.dumps(payload).encode()
        signature = sign_payload(payload_bytes, str(provider_secret(PROVIDER_NAME)))

        # Same reasoning as apps.identity.adapters.mock: calls straight
        # into the real ingestion function instead of waiting on an
        # actual HTTP round trip, since there is nothing to wait on.
        result = ingest_webhook(provider=PROVIDER_NAME, payload_bytes=payload_bytes, signature=signature)
        if result.created:
            from apps.integrations.tasks import process_inbound_webhook

            process_inbound_webhook.delay(str(result.webhook.id))
        return reference
