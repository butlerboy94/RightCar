# The transactional outbox (outbound calls, CLAUDE.md section 5.3) and
# inbound webhook storage (CLAUDE.md section 5.4). Neither is ever
# created directly: outbox.py::enqueue() and webhooks/ingest.py's
# ingest_webhook() are the only ways these rows come into existence.
from django.db import models

from apps.core.models import BaseModel
from apps.deals.models import Deal


class OutboxMessageStatus(models.TextChoices):
    PENDING = "pending", "Pending"
    SENT = "sent", "Sent"
    FAILED = "failed", "Failed"


class OutboxMessage(BaseModel):
    # Null when the message isn't about one specific deal (nothing in v1
    # needs that yet, but nothing should force one either).
    deal = models.ForeignKey(
        Deal, on_delete=models.CASCADE, related_name="outbox_messages", null=True, blank=True
    )
    # e.g. "identity.start_verification", see apps/integrations/tasks.py
    # for the full registry of kinds and their handlers.
    kind = models.CharField(max_length=128)
    payload = models.JSONField(default=dict)
    status = models.CharField(
        max_length=16, choices=OutboxMessageStatus.choices, default=OutboxMessageStatus.PENDING
    )
    attempts = models.PositiveIntegerField(default=0)
    last_error = models.TextField(blank=True)
    sent_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["created_at"]
        permissions = [("retry_outboxmessage", "Can retry a failed outbox message")]

    def __str__(self) -> str:
        return f"{self.kind} ({self.status})"


class InboundWebhook(BaseModel):
    provider = models.CharField(max_length=64)
    # The provider's own event ID. The unique constraint below is what
    # makes a duplicate delivery a no-op (CLAUDE.md section 5.4 step 2).
    event_id = models.CharField(max_length=255)
    payload = models.JSONField(default=dict)
    processed_at = models.DateTimeField(null=True, blank=True)
    processing_error = models.TextField(blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["provider", "event_id"], name="integrations_webhook_unique_event"),
        ]
        ordering = ["created_at"]
        permissions = [("reprocess_inboundwebhook", "Can re-run a stored webhook that failed to process")]

    def __str__(self) -> str:
        return f"{self.provider}:{self.event_id}"
