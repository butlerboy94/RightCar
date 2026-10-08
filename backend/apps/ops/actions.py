# What ops can do to a deal, and nothing else (CLAUDE.md section 12:
# "Safe admin actions, always through transition()"). The admin buttons
# in admin.py only collect a note and call these.
#
# The rules every action here follows:
# - A state change goes through the deal's own service function, which
#   goes through transition(), never deal.state directly (section 17
#   rule 5).
# - Every action needs a note saying why. It's kept on the deal's event
#   log with the ops person as the actor (section 8: every admin action
#   is logged).
# - Ops never pays the seller. Ops can ask escrow to return the buyer's
#   money before the car changed hands, never to release it to the
#   seller. Release takes the buyer's own tap with step-up, or the
#   inspection window ending with no problem reported (CLAUDE.md D18).
#   Once the car changed hands, a refund only follows the seller
#   confirming the car is back, see docs/runbooks/dispute.md.
from django.db import transaction as db_transaction

from apps.deals import services as deal_services
from apps.deals.guards import GuardError
from apps.deals.models import Deal, DealEvent
from apps.deals.services import DealActionError
from apps.deals.states import DealState
from apps.deals.transitions import TransitionError
from apps.payments.models import EscrowTransactionKind
from apps.payments.services import request_refund


class OpsActionError(Exception):
    """The action doesn't fit this deal right now. The message says why,
    in words ops can act on."""


# Refunds come straight from these states. From documents_signed or
# handoff_confirmed, the deal has to be disputed first (the state graph,
# CLAUDE.md section 6.2), so the paper trail shows why money went back
# after documents were signed.
REFUNDABLE_STATES = frozenset({DealState.FUNDED, DealState.DISPUTED})


def _require_note(note: str) -> str:
    note = note.strip()
    if not note:
        raise OpsActionError("Add a note saying why. It goes on the deal's event log.")
    return note


def _moved(call):
    """Runs a service call, turning the state machine's refusals into
    OpsActionError so the admin can show them as a message."""
    try:
        return call()
    except (TransitionError, GuardError, DealActionError) as exc:
        raise OpsActionError(str(exc)) from exc


def add_note(*, deal: Deal, actor, note: str) -> DealEvent:
    """A note on the deal's event log, for anything ops did or learned
    outside the app (a phone call, an email from the escrow partner).
    Doesn't change the deal."""
    return DealEvent.objects.create(
        deal=deal,
        event_type="ops_note",
        actor=actor,
        from_state=deal.state,
        to_state=deal.state,
        data={"note": _require_note(note)},
    )


def open_dispute(*, deal: Deal, actor, note: str) -> Deal:
    """Puts the deal on hold with the money still in escrow. For when a
    party reports a problem to support instead of in the app."""
    note = _require_note(note)
    return _moved(lambda: deal_services.dispute_deal(deal=deal, actor=actor, reason=note))


def cancel(*, deal: Deal, actor, note: str) -> Deal:
    """Cancels a deal that isn't funded yet. No fees."""
    note = _require_note(note)
    return _moved(lambda: deal_services.cancel_deal(deal=deal, actor=actor, reason=note))


def expire(*, deal: Deal, actor, note: str) -> Deal:
    """Marks an abandoned, unfunded deal expired. No fees. Manual until
    per-state timeouts are decided (CLAUDE.md section 18)."""
    note = _require_note(note)
    return _moved(lambda: deal_services.expire_deal(deal=deal, actor=actor, reason=note))


def refund_buyer(*, deal: Deal, actor, note: str) -> Deal:
    """Asks the escrow partner to return the buyer's money. The deal
    moves to refunded only when escrow confirms (its webhook, through
    deal_services.refund_deal), exactly like funding and release, so
    this records the request and nothing more."""
    note = _require_note(note)
    with db_transaction.atomic():
        deal = Deal.objects.select_for_update().get(pk=deal.pk)
        if deal.state not in REFUNDABLE_STATES:
            if deal.state in (DealState.DOCUMENTS_SIGNED, DealState.HANDOFF_CONFIRMED):
                raise OpsActionError("The documents are already signed. Open a dispute first, then refund.")
            raise OpsActionError(f"A deal in '{deal.state}' has no money held to refund.")
        if deal.escrow_transactions.filter(kind=EscrowTransactionKind.REFUND).exists():
            raise OpsActionError("A refund has already been requested for this deal.")
        if deal.escrow_transactions.filter(kind=EscrowTransactionKind.RELEASE).exists():
            raise OpsActionError("Escrow was already asked to release the money to the seller.")
        if deal.handed_over:
            # D18: the buyer never gets the money back while keeping the car.
            raise OpsActionError(
                "The car already changed hands. The buyer is refunded only when the seller confirms in the app "
                "that the car, keys, and title are back. See docs/runbooks/dispute.md."
            )
        DealEvent.objects.create(
            deal=deal,
            event_type="refund_requested",
            actor=actor,
            from_state=deal.state,
            to_state=deal.state,
            data={"reason": note},
        )
        request_refund(deal=deal)
    return deal
