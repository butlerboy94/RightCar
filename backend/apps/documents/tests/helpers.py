# Shared by every test that needs a deal's handoff paperwork generated or
# signed: the deals builders (to reach documents_signed), and this app's
# own tests.
from apps.deals.models import Deal
from apps.documents import services
from apps.documents.models import Document
from apps.integrations.models import OutboxMessage, OutboxMessageStatus
from apps.integrations.tasks import _outbox_handlers

TEST_IP = "203.0.113.10"  # TEST-NET-3, reserved for documentation and tests
TEST_USER_AGENT = "pytest (RightCar test suite)"


def run_document_outbox_messages() -> int:
    """Runs only the pending documents.* outbox messages, through the same
    handler registry sweep_outbox uses, and lets a handler's exception
    propagate so the test fails right where the problem is.

    Not drain_outbox(): the step-2 deal builders fund deals by calling
    apps.deals.services.fund_deal directly, which leaves the escrow
    funding message accept_terms() queued still pending. Draining
    everything would replay that message and try to fund the deal a
    second time."""
    handlers = _outbox_handlers()
    processed = 0
    while True:
        pending = list(
            OutboxMessage.objects.filter(
                status=OutboxMessageStatus.PENDING, kind__startswith="documents."
            )
        )
        if not pending:
            return processed
        for message in pending:
            handlers[message.kind](message)
            message.status = OutboxMessageStatus.SENT
            message.save(update_fields=["status", "updated_at"])
            processed += 1


def sign(document: Document, user, *, typed_name: str | None = None):
    """Signs one document as one user, the way the frontend will: with
    the fingerprint of the exact version that user was shown."""
    return services.sign_document(
        document=document,
        user=user,
        typed_name=typed_name or user.get_full_name() or user.get_username(),
        viewed_sha256=document.content_sha256,
        ip_address=TEST_IP,
        user_agent=TEST_USER_AGENT,
    )


def generate_and_sign_all(deal: Deal) -> Deal:
    """From a funded deal with the odometer recorded: generates both
    documents, has both parties sign both, and finalizes them, which
    moves the deal to documents_signed."""
    run_document_outbox_messages()
    for document in services.current_documents(deal):
        for party in deal.parties.select_related("user"):
            sign(document, party.user)
    run_document_outbox_messages()
    deal.refresh_from_db()
    return deal
