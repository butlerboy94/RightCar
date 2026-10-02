# The outbound side of escrow (ask the adapter to fund/release/refund)
# and the inbound side (apply the escrow partner's webhook once it
# confirms). CLAUDE.md section 6.3: funded and funds_released are both
# "triggered by Escrow webhook", this is that webhook's handler.
from django.utils import timezone

from apps.deals.models import Deal, DealTerms
from apps.integrations.models import OutboxMessage
from apps.integrations.outbox import enqueue

from .adapters import get_escrow_adapter
from .models import EscrowTransaction, EscrowTransactionKind, EscrowTransactionStatus


def initiate_funding(*, deal: Deal, terms: DealTerms) -> EscrowTransaction:
    """Asks the escrow partner to set up funding, called once both
    parties accept the same terms version."""
    transaction = EscrowTransaction.objects.create(
        deal=deal, kind=EscrowTransactionKind.FUNDING, amount_cents=terms.total_due_from_buyer_cents
    )
    enqueue(
        deal=deal,
        kind="escrow.create_funding_transaction",
        payload={"escrow_transaction_id": str(transaction.id)},
    )
    return transaction


def request_release(*, deal: Deal) -> EscrowTransaction:
    """Asks the escrow partner to release funds to the seller. Called
    once the buyer approves with step-up auth."""
    transaction = EscrowTransaction.objects.create(deal=deal, kind=EscrowTransactionKind.RELEASE)
    enqueue(deal=deal, kind="escrow.release_funds", payload={"escrow_transaction_id": str(transaction.id)})
    return transaction


def request_refund(*, deal: Deal) -> EscrowTransaction:
    """Asks the escrow partner to return funds to the buyer. Only ops
    calls this (apps/ops/actions.py refund_buyer), which checks the deal
    can be refunded first."""
    transaction = EscrowTransaction.objects.create(deal=deal, kind=EscrowTransactionKind.REFUND)
    enqueue(deal=deal, kind="escrow.refund_funds", payload={"escrow_transaction_id": str(transaction.id)})
    return transaction


def handle_outbox_escrow_funding(message: OutboxMessage) -> None:
    _dispatch_outbound(message, lambda adapter, txn: adapter.create_funding_transaction(txn))


def handle_outbox_escrow_release(message: OutboxMessage) -> None:
    _dispatch_outbound(message, lambda adapter, txn: adapter.release_funds(txn))


def handle_outbox_escrow_refund(message: OutboxMessage) -> None:
    _dispatch_outbound(message, lambda adapter, txn: adapter.refund_funds(txn))


def _dispatch_outbound(message: OutboxMessage, call) -> None:
    """Shared by the three OutboxMessage handlers above: load the
    transaction, call whichever adapter method applies, store the
    reference it returns. The adapter call is what actually fires the
    (simulated) webhook."""
    txn = EscrowTransaction.objects.get(pk=message.payload["escrow_transaction_id"])
    reference = call(get_escrow_adapter(), txn)
    txn.provider = "mock"
    txn.provider_reference = reference
    txn.save(update_fields=["provider", "provider_reference", "updated_at"])


def handle_escrow_webhook(payload: dict) -> None:
    """InboundWebhook handler: applies a completed escrow transaction to
    the deal. Idempotent, same pattern as apps.identity.services
    .handle_identity_webhook: a webhook for an already-completed
    transaction is a no-op."""
    txn = EscrowTransaction.objects.get(pk=payload["escrow_transaction_id"])
    if txn.status != EscrowTransactionStatus.PENDING:
        return

    txn.status = EscrowTransactionStatus.COMPLETED
    txn.provider_reference = payload["provider_reference"]
    txn.completed_at = timezone.now()
    txn.save(update_fields=["status", "provider_reference", "completed_at", "updated_at"])

    # Local import: apps.deals.services calls back into this module
    # (approve_release -> request_release, accept_terms -> initiate_funding),
    # a module-level import here would be circular.
    from apps.deals import services as deal_services

    if txn.kind == EscrowTransactionKind.FUNDING:
        assert txn.amount_cents is not None, "initiate_funding always sets amount_cents"
        deal_services.fund_deal(deal=txn.deal, funded_amount_cents=txn.amount_cents)
    elif txn.kind == EscrowTransactionKind.RELEASE:
        deal_services.confirm_escrow_release(deal=txn.deal)
    elif txn.kind == EscrowTransactionKind.REFUND:
        deal_services.refund_deal(deal=txn.deal)
