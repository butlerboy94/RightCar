# The outbox sender and the webhook processor (CLAUDE.md section 5.3 and
# 5.4). Both dispatch by a string key to a handler function owned by the
# app the message/webhook is actually about, apps.integrations exists to
# route, not to know how to talk to any specific provider.
from celery import shared_task
from django.utils import timezone

from .models import InboundWebhook, OutboxMessage, OutboxMessageStatus


def _outbox_handlers():
    # Imported lazily, not at module level: these apps import back into
    # apps.integrations (outbox.enqueue, webhooks.ingest), a module-level
    # import here would be circular.
    from apps.deals.services import handle_outbox_close_deal
    from apps.documents.services import (
        handle_outbox_finalize_documents,
        handle_outbox_generate_handoff_documents,
    )
    from apps.identity.services import handle_outbox_start_verification
    from apps.payments.services import (
        handle_outbox_escrow_funding,
        handle_outbox_escrow_refund,
        handle_outbox_escrow_release,
    )
    from apps.vehicles.services import handle_outbox_verify_vehicle

    return {
        "identity.start_verification": handle_outbox_start_verification,
        "vehicles.verify": handle_outbox_verify_vehicle,
        "escrow.create_funding_transaction": handle_outbox_escrow_funding,
        "escrow.release_funds": handle_outbox_escrow_release,
        "escrow.refund_funds": handle_outbox_escrow_refund,
        "documents.generate_handoff": handle_outbox_generate_handoff_documents,
        "documents.finalize": handle_outbox_finalize_documents,
        "deals.close": handle_outbox_close_deal,
    }


@shared_task
def sweep_outbox() -> int:
    """Sends every currently pending OutboxMessage. A message is only
    marked sent/failed after its handler returns, so if a worker crashes
    mid-send the message is still 'pending' and the next sweep (Celery
    beat, config/celery.py) picks it back up automatically (CLAUDE.md
    section 5.3). Returns how many messages were processed. A message
    that fails cleanly (the handler raised) is marked 'failed' and left
    for manual retry via the admin, not retried automatically, to avoid
    silently looping on something that will never succeed."""
    handlers = _outbox_handlers()
    processed = 0
    for message in OutboxMessage.objects.filter(status=OutboxMessageStatus.PENDING):
        handler = handlers.get(message.kind)
        message.attempts += 1
        if handler is None:
            message.status = OutboxMessageStatus.FAILED
            message.last_error = f"No handler registered for kind {message.kind!r}."
        else:
            try:
                handler(message)
                message.status = OutboxMessageStatus.SENT
                message.sent_at = timezone.now()
            except Exception as exc:  # noqa: BLE001 - one bad message must never stop the sweep
                message.status = OutboxMessageStatus.FAILED
                message.last_error = str(exc)
        message.save(update_fields=["status", "attempts", "last_error", "sent_at", "updated_at"])
        processed += 1
    return processed


def _webhook_handlers():
    from apps.identity.services import handle_identity_webhook
    from apps.payments.services import handle_escrow_webhook

    return {
        "identity_mock": handle_identity_webhook,
        "escrow_mock": handle_escrow_webhook,
    }


@shared_task
def process_inbound_webhook(webhook_id: str) -> None:
    """Applies one stored InboundWebhook's effect (CLAUDE.md section 5.4
    step 3). Safe to run more than once for the same row, every handler
    below checks the current state before acting, so a retried or
    manually re-run task is a no-op the second time."""
    webhook = InboundWebhook.objects.get(pk=webhook_id)
    handler = _webhook_handlers().get(webhook.provider)
    if handler is None:
        webhook.processing_error = f"No handler registered for provider {webhook.provider!r}."
        webhook.save(update_fields=["processing_error", "updated_at"])
        return

    try:
        handler(webhook.payload)
        webhook.processed_at = timezone.now()
        webhook.processing_error = ""
    except Exception as exc:  # noqa: BLE001 - record the failure, don't crash the worker
        webhook.processing_error = str(exc)
    webhook.save(update_fields=["processed_at", "processing_error", "updated_at"])
