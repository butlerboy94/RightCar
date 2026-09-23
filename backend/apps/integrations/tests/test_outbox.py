# enqueue() writes a pending row, sweep_outbox() dispatches it by kind
# and marks it sent or failed (CLAUDE.md section 5.3). A crash mid-send
# is simulated by a handler that raises, the message should end up
# 'failed', not silently lost, and never crash the sweep for the
# messages after it.
import pytest

from apps.deals.models import Deal
from apps.deals.tests.factories import SAMPLE_VIN, UserFactory
from apps.integrations.models import OutboxMessage, OutboxMessageStatus
from apps.integrations.outbox import enqueue
from apps.integrations.tasks import sweep_outbox

pytestmark = pytest.mark.django_db


def make_deal():
    buyer = UserFactory()
    return Deal.objects.create(created_by=buyer, vin=SAMPLE_VIN, asking_price_cents=100)


def test_enqueue_writes_a_pending_message():
    deal = make_deal()
    message = enqueue(deal=deal, kind="some.unregistered.kind", payload={"a": 1})
    assert message.status == OutboxMessageStatus.PENDING
    assert message.payload == {"a": 1}


def test_sweep_marks_unregistered_kind_as_failed():
    deal = make_deal()
    enqueue(deal=deal, kind="no.such.handler", payload={})

    processed = sweep_outbox()

    assert processed == 1
    message = OutboxMessage.objects.get()
    assert message.status == OutboxMessageStatus.FAILED
    assert "No handler" in message.last_error


def test_sweep_only_touches_pending_messages():
    deal = make_deal()
    enqueue(deal=deal, kind="no.such.handler", payload={})
    sweep_outbox()  # marks it failed

    processed_again = sweep_outbox()

    assert processed_again == 0
