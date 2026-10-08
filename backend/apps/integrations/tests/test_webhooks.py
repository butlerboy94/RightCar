# Signature verification and idempotent storage, the two halves of
# CLAUDE.md section 5.4 steps 1 and 2, in isolation from any specific
# provider's business logic.
import json

import pytest

from apps.integrations.models import InboundWebhook
from apps.integrations.webhooks.ingest import WebhookSignatureError, ingest_webhook, provider_secret
from apps.integrations.webhooks.signatures import sign_payload, verify_signature

pytestmark = pytest.mark.django_db


def make_payload_and_signature(event_id="evt_1", secret=None):
    payload = json.dumps({"event_id": event_id, "event_type": "test"}).encode()
    return payload, sign_payload(payload, secret or str(provider_secret("identity_mock")))


def test_verify_signature_accepts_a_correct_signature():
    payload, signature = make_payload_and_signature()
    assert verify_signature(payload, signature, str(provider_secret("identity_mock"))) is True


def test_verify_signature_rejects_a_wrong_signature():
    payload, _signature = make_payload_and_signature()
    assert verify_signature(payload, "not-the-real-signature", str(provider_secret("identity_mock"))) is False


def test_verify_signature_rejects_an_empty_signature():
    payload, _signature = make_payload_and_signature()
    assert verify_signature(payload, "", str(provider_secret("identity_mock"))) is False


def test_ingest_webhook_rejects_an_invalid_signature():
    payload, _signature = make_payload_and_signature()
    with pytest.raises(WebhookSignatureError):
        ingest_webhook(provider="identity_mock", payload_bytes=payload, signature="wrong")


def test_ingest_webhook_rejects_an_unknown_provider():
    payload, signature = make_payload_and_signature(secret="whatever")
    with pytest.raises(WebhookSignatureError):
        ingest_webhook(provider="not_a_real_provider", payload_bytes=payload, signature=signature)


def test_ingest_webhook_stores_a_new_event():
    payload, signature = make_payload_and_signature(event_id="evt_unique_1")
    result = ingest_webhook(provider="identity_mock", payload_bytes=payload, signature=signature)
    assert result.created is True
    assert InboundWebhook.objects.filter(provider="identity_mock", event_id="evt_unique_1").exists()


def test_ingest_webhook_is_a_no_op_for_a_duplicate_event_id():
    payload, signature = make_payload_and_signature(event_id="evt_duplicate")
    first = ingest_webhook(provider="identity_mock", payload_bytes=payload, signature=signature)
    second = ingest_webhook(provider="identity_mock", payload_bytes=payload, signature=signature)

    assert first.created is True
    assert second.created is False
    assert first.webhook.id == second.webhook.id
    assert InboundWebhook.objects.filter(provider="identity_mock", event_id="evt_duplicate").count() == 1
