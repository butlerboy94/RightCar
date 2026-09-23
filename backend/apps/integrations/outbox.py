# enqueue() is the only way an OutboxMessage gets created. Call it inside
# the same transaction as whatever local change justifies the external
# call it describes (CLAUDE.md section 5.3). Never call an adapter
# directly from a service function, always go through here instead.
from django.db import transaction

from apps.deals.models import Deal

from .models import OutboxMessage


def enqueue(*, kind: str, payload: dict, deal: Deal | None = None) -> OutboxMessage:
    message = OutboxMessage.objects.create(deal=deal, kind=kind, payload=payload)

    def _trigger_send() -> None:
        # Local import: tasks.py imports apps.identity/vehicles/payments,
        # which import this module back, importing it at module level
        # here would be circular.
        from .tasks import sweep_outbox

        sweep_outbox.delay()

    # Fires once this transaction actually commits, for low latency in
    # real dev/prod. Celery beat's periodic sweep_outbox (config/celery.py)
    # is the safety net for anything this misses, a crashed worker, a
    # test that doesn't commit (on_commit never fires mid-test under
    # pytest-django's default transactional rollback, tests call
    # sweep_outbox directly instead).
    transaction.on_commit(_trigger_send)
    return message
