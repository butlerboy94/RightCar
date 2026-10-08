# The core of CLAUDE.md section 5.4: verify, then idempotently store.
# Used by both the real Django view (views.py) and every mock adapter
# simulating instant delivery, so both paths are provably the same code.
import json

from django.conf import settings
from django.db import IntegrityError, transaction

from ..models import InboundWebhook
from .signatures import verify_signature

# Per-provider shared secrets. Real providers will each have their own
# signing scheme and a real secret from settings (CLAUDE.md section 14).
# The mocks' are derived from MOCK_WEBHOOK_SECRET, so a deployed demo
# never accepts a webhook signed with a key that's written in the repo.
MOCK_PROVIDERS = frozenset({"identity_mock", "title_mock", "escrow_mock"})


def provider_secret(provider: str) -> str | None:
    """The signing secret for a provider, or None if we don't know it.
    Read from settings on every call, not at import, so it always matches
    the running environment."""
    if provider in MOCK_PROVIDERS:
        return f"{settings.MOCK_WEBHOOK_SECRET}:{provider}"
    return None


class WebhookSignatureError(Exception):
    """Raised when a webhook's signature doesn't verify, or the provider
    isn't recognized at all."""


class WebhookIngestResult:
    def __init__(self, webhook: InboundWebhook, created: bool):
        self.webhook = webhook
        self.created = created


def ingest_webhook(*, provider: str, payload_bytes: bytes, signature: str) -> WebhookIngestResult:
    """Verifies the signature, then stores the webhook keyed by
    (provider, event_id), a duplicate delivery just returns the existing
    row with created=False. Processing (calling the right service) is a
    separate step, tasks.process_inbound_webhook, triggered by the
    caller only when created is True."""
    secret = provider_secret(provider)
    if secret is None or not verify_signature(payload_bytes, signature, secret):
        raise WebhookSignatureError(f"Invalid signature for provider {provider!r}.")

    payload = json.loads(payload_bytes)
    event_id = payload["event_id"]

    try:
        # A real savepoint (not just a bare try/except): Postgres poisons
        # the whole enclosing transaction after any error, including a
        # caught IntegrityError, so the .get() in the except branch would
        # otherwise itself fail with "you can't execute queries until the
        # end of the atomic block". atomic() here is what makes only this
        # one insert roll back.
        with transaction.atomic():
            webhook = InboundWebhook.objects.create(provider=provider, event_id=event_id, payload=payload)
        return WebhookIngestResult(webhook=webhook, created=True)
    except IntegrityError:
        webhook = InboundWebhook.objects.get(provider=provider, event_id=event_id)
        return WebhookIngestResult(webhook=webhook, created=False)
