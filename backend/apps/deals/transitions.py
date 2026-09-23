# The only function allowed to change a deal's state (CLAUDE.md section
# 5.1, section 17 rule 5). No view, task, admin action, or script may set
# deal.state directly, everything goes through transition().
import uuid

from django.db import transaction as db_transaction

from .guards import GUARDS
from .models import Deal, DealEvent
from .states import ALLOWED_TRANSITIONS


class TransitionError(Exception):
    """Raised when the state graph itself doesn't allow this move. A
    guard rejecting a move that IS shaped correctly raises GuardError
    (guards.py) instead, callers of transition() should expect either."""


def transition(
    *,
    deal_id: uuid.UUID,
    to_state: str,
    actor=None,
    event_type: str,
    data: dict | None = None,
    ip_address: str | None = None,
) -> Deal:
    """Moves a deal to a new state. Locks the deal row, checks the move is
    allowed and its guard passes, writes the new state, and writes a
    DealEvent, all in one database transaction (CLAUDE.md section 5.1).

    External calls (escrow, notifications, ...) never happen in here,
    they go through the outbox instead (CLAUDE.md section 5.3, build step
    4), so this function stays fast and never risks leaving a state
    change and its side effect out of sync.
    """
    with db_transaction.atomic():
        deal = Deal.objects.select_for_update().get(pk=deal_id)
        from_state = deal.state

        allowed = ALLOWED_TRANSITIONS.get(from_state, frozenset())
        if to_state not in allowed:
            raise TransitionError(f"Cannot move a deal from '{from_state}' to '{to_state}'.")

        guard = GUARDS.get(to_state)
        if guard is not None:
            guard(deal)  # raises GuardError if this deal isn't ready

        deal.state = to_state
        deal.save(update_fields=["state", "updated_at"])

        DealEvent.objects.create(
            deal=deal,
            event_type=event_type,
            actor=actor,
            from_state=from_state,
            to_state=to_state,
            data=data or {},
            ip_address=ip_address,
        )

        # TODO(build step 4): enqueue OutboxMessage rows here, in the same
        # transaction, for state changes that need an external call (for
        # example instructing the escrow adapter to release funds). See
        # CLAUDE.md section 5.3.

    return deal
