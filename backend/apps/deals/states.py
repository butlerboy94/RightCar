# The full list of deal states and the only transitions allowed between
# them. This is the state machine's shape, guards.py decides whether a
# specific deal may make an allowed move right now, transitions.py is the
# only code that actually applies one. See CLAUDE.md section 6.
#
# Adding a state means updating this file, guards.py, the frontend copies
# in frontend/lib/deal-states.ts and frontend/hooks/use-deal.ts, the AI
# context in apps/assistant/context.py, and CLAUDE.md section 6 itself
# (CLAUDE.md section 6.4).
from django.db import models


class DealState(models.TextChoices):
    CREATED = "created", "Created"
    INVITED = "invited", "Invited"
    PARTIES_VERIFIED = "parties_verified", "Parties verified"
    VEHICLE_VERIFIED = "vehicle_verified", "Vehicle verified"
    TERMS_AGREED = "terms_agreed", "Terms agreed"
    FUNDED = "funded", "Funded"
    DOCUMENTS_SIGNED = "documents_signed", "Documents signed"
    HANDOFF_CONFIRMED = "handoff_confirmed", "Handoff confirmed"
    FUNDS_RELEASED = "funds_released", "Funds released"
    CLOSED = "closed", "Closed"
    # Side states, CLAUDE.md section 6.1
    CANCELLED = "cancelled", "Cancelled"
    EXPIRED = "expired", "Expired"
    DISPUTED = "disputed", "Disputed"
    REFUNDED = "refunded", "Refunded"


# CLAUDE.md section 6.2. Once funds are in escrow, a deal can no longer be
# simply cancelled, it has to go through refunded so the money path stays
# explicit, that is why FUNDED's outgoing edges don't include CANCELLED.
ALLOWED_TRANSITIONS: dict[str, frozenset[str]] = {
    DealState.CREATED: frozenset({DealState.INVITED, DealState.CANCELLED, DealState.EXPIRED}),
    DealState.INVITED: frozenset(
        {DealState.PARTIES_VERIFIED, DealState.CANCELLED, DealState.EXPIRED}
    ),
    DealState.PARTIES_VERIFIED: frozenset(
        {DealState.VEHICLE_VERIFIED, DealState.CANCELLED, DealState.EXPIRED}
    ),
    DealState.VEHICLE_VERIFIED: frozenset(
        {DealState.TERMS_AGREED, DealState.CANCELLED, DealState.EXPIRED}
    ),
    DealState.TERMS_AGREED: frozenset(
        {DealState.FUNDED, DealState.CANCELLED, DealState.EXPIRED}
    ),
    DealState.FUNDED: frozenset(
        {DealState.DOCUMENTS_SIGNED, DealState.DISPUTED, DealState.REFUNDED}
    ),
    DealState.DOCUMENTS_SIGNED: frozenset(
        {DealState.HANDOFF_CONFIRMED, DealState.DISPUTED}
    ),
    DealState.HANDOFF_CONFIRMED: frozenset(
        {DealState.FUNDS_RELEASED, DealState.DISPUTED}
    ),
    DealState.FUNDS_RELEASED: frozenset({DealState.CLOSED}),
    DealState.DISPUTED: frozenset({DealState.FUNDS_RELEASED, DealState.REFUNDED}),
    # Terminal states: no outgoing edges.
    DealState.CLOSED: frozenset(),
    DealState.CANCELLED: frozenset(),
    DealState.EXPIRED: frozenset(),
    DealState.REFUNDED: frozenset(),
}

TERMINAL_STATES: frozenset[str] = frozenset(
    state for state, edges in ALLOWED_TRANSITIONS.items() if not edges
)
