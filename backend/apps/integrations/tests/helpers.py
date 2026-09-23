# Shared by every app's pipeline tests: repeatedly sweeps the outbox
# until nothing is left pending. One sweep only processes messages that
# existed when it started, a handler's own side effects (an identity
# webhook resolving and enqueueing a vehicle-verification message, for
# example) show up as new pending rows only the NEXT sweep will see, so
# draining fully needs more than one pass.
from apps.integrations.models import InboundWebhook, OutboxMessage, OutboxMessageStatus
from apps.integrations.tasks import sweep_outbox


def drain_outbox(max_passes: int = 10) -> int:
    """Sweeps until nothing is pending, then fails loudly if anything was
    left in a bad state. A mock adapter's simulated webhook is delivered
    via process_inbound_webhook.delay(), which under Celery's eager mode
    runs synchronously but still swallows the task's own exceptions the
    way a real async call would, an outbox message can come back 'sent'
    while the webhook it triggered silently failed to process (only
    visible in InboundWebhook.processing_error). Once bitten by exactly
    this in build step 4, see docs/BUILD_LOG.md."""
    total = 0
    for _ in range(max_passes):
        processed = sweep_outbox()
        total += processed
        if processed == 0:
            break
    else:
        raise AssertionError(f"Outbox still had pending messages after {max_passes} sweep passes.")

    failed = OutboxMessage.objects.filter(status=OutboxMessageStatus.FAILED)
    if failed.exists():
        details = "; ".join(f"{m.kind}: {m.last_error}" for m in failed)
        raise AssertionError(f"Outbox has failed message(s): {details}")

    broken_webhooks = InboundWebhook.objects.exclude(processing_error="")
    if broken_webhooks.exists():
        details = "; ".join(f"{w.provider}:{w.event_id}: {w.processing_error}" for w in broken_webhooks)
        raise AssertionError(f"Inbound webhook(s) failed to process: {details}")

    return total
