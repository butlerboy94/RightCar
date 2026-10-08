# Which actions the signed-in person can take on a deal right now. The
# frontend shows a button for exactly these and nothing else, so it
# never has to re-implement the state machine's rules in TypeScript
# (CLAUDE.md section 5.1: one source of truth for what's allowed).
#
# This is a UI hint, not a permission check. Every action endpoint still
# goes through the service layer, which refuses anything out of turn on
# its own (DealActionError, GuardError), so a stale or tampered list can
# never make something happen that shouldn't.
from apps.documents.models import DocumentStatus
from apps.documents.services import current_documents, deal_has_any_signatures
from apps.identity.models import VerificationStatus
from apps.payments.models import EscrowTransactionKind

from ..models import Deal, DealParty, DealRole
from ..services import can_report_problem
from ..states import DealState

# Stable names the frontend switches on. Keep in sync with
# frontend/lib/deal-actions.ts.
INVITE = "invite"
VERIFY_IDENTITY = "verify_identity"
PROPOSE_TERMS = "propose_terms"
ACCEPT_TERMS = "accept_terms"
FUND = "fund"
RECORD_ODOMETER = "record_odometer"
SIGN_DOCUMENTS = "sign_documents"
CONFIRM_HANDOFF = "confirm_handoff"
APPROVE_RELEASE = "approve_release"
CONFIRM_RETURN = "confirm_return"
START_CHECKLIST = "start_checklist"
CANCEL = "cancel"
DISPUTE = "dispute"

ALL_ACTIONS = (
    INVITE,
    VERIFY_IDENTITY,
    PROPOSE_TERMS,
    ACCEPT_TERMS,
    FUND,
    RECORD_ODOMETER,
    SIGN_DOCUMENTS,
    CONFIRM_HANDOFF,
    APPROVE_RELEASE,
    CONFIRM_RETURN,
    START_CHECKLIST,
    CANCEL,
    DISPUTE,
)

_CANCELLABLE = {
    DealState.CREATED,
    DealState.INVITED,
    DealState.PARTIES_VERIFIED,
    DealState.VEHICLE_VERIFIED,
    DealState.TERMS_AGREED,
}


def available_actions(deal: Deal, party: DealParty) -> list[str]:
    """The actions open to this party, in the order a person would take
    them. party is the caller's own DealParty on this deal."""
    actions: list[str] = []
    state = deal.state
    is_buyer = party.role == DealRole.BUYER
    other = next((p for p in deal.parties.all() if p.pk != party.pk), None)

    if state == DealState.CREATED and other is None and deal.created_by_id == party.user_id:
        actions.append(INVITE)

    if (
        state in (DealState.CREATED, DealState.INVITED)
        and party.identity_verified_at is None
        and not party.verification_requests.filter(status=VerificationStatus.PENDING).exists()
    ):
        actions.append(VERIFY_IDENTITY)

    if state == DealState.VEHICLE_VERIFIED:
        actions.append(PROPOSE_TERMS)
        terms = deal.terms_versions.first()
        if terms is not None:
            accepted = terms.accepted_by_buyer_at if is_buyer else terms.accepted_by_seller_at
            if accepted is None:
                actions.append(ACCEPT_TERMS)

    if (
        state == DealState.TERMS_AGREED
        and is_buyer
        and not deal.escrow_transactions.filter(kind=EscrowTransactionKind.FUNDING).exists()
    ):
        actions.append(FUND)

    if state == DealState.FUNDED:
        # The seller states the mileage (it's their odometer disclosure),
        # and can correct it until anyone signs.
        if not is_buyer and not deal_has_any_signatures(deal):
            actions.append(RECORD_ODOMETER)
        documents = current_documents(deal)
        if any(
            doc.status == DocumentStatus.AWAITING_SIGNATURES and not doc.signatures.filter(party=party).exists()
            for doc in documents
        ):
            actions.append(SIGN_DOCUMENTS)

    if state == DealState.DOCUMENTS_SIGNED:
        confirmed = deal.buyer_confirmed_handoff_at if is_buyer else deal.seller_confirmed_handoff_at
        if confirmed is None:
            actions.append(CONFIRM_HANDOFF)

    if (
        state == DealState.HANDOFF_CONFIRMED
        and is_buyer
        and deal.buyer_approved_release_at is None
        and deal.auto_release_requested_at is None
    ):
        actions.append(APPROVE_RELEASE)
    # A dispute raised after both confirmed the handoff can still end with
    # the buyer releasing after all (CLAUDE.md section 6.2, disputed ->
    # funds_released), the way ops settles one in the seller's favor
    # (docs/runbooks/dispute.md). Before the handoff, the car and
    # documents never changed hands, so a dispute there only ends in a
    # refund. Ops can never release for the buyer.
    if (
        state == DealState.DISPUTED
        and is_buyer
        and deal.buyer_approved_release_at is None
        and deal.seller_confirmed_return_at is None
        and deal.handed_over
    ):
        actions.append(APPROVE_RELEASE)
    # The other way that dispute ends (D18): the buyer brings the car,
    # keys, and title back, the seller confirms it, and escrow returns the
    # buyer's money. The buyer never gets the money while keeping the car.
    if (
        state == DealState.DISPUTED
        and not is_buyer
        and deal.handed_over
        and deal.seller_confirmed_return_at is None
        and deal.buyer_approved_release_at is None
    ):
        actions.append(CONFIRM_RETURN)

    if state == DealState.CLOSED and is_buyer:
        actions.append(START_CHECKLIST)

    if state in _CANCELLABLE:
        actions.append(CANCEL)
    if can_report_problem(deal, party):
        actions.append(DISPUTE)
    return actions
