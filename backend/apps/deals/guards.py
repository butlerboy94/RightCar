# Guard conditions for each transition: is this specific deal actually
# allowed to make the move right now? states.py answers "is this move
# shape allowed at all", guards.py answers "is this deal ready for it".
# See CLAUDE.md section 6.3 for the guard each transition needs.
#
# A few guards below only re-state what the state graph in states.py
# already enforces (for example DISPUTED is only reachable from the
# states CLAUDE.md's guard describes), those are deliberately trivial,
# kept here so every target state has an entry and the mapping in GUARDS
# is complete and easy to scan.
from collections.abc import Callable

from .models import Deal
from .states import DealState


class GuardError(Exception):
    """Raised when a deal does not satisfy a transition's guard. Distinct
    from TransitionError (transitions.py), which covers a move the state
    graph doesn't allow at all."""


def guard_invited(deal: Deal) -> None:
    if len(deal.vin) != 17:
        raise GuardError("A valid 17 character VIN is required before inviting the other party.")
    if deal.asking_price_cents <= 0:
        raise GuardError("Asking price must be greater than zero before inviting the other party.")
    if deal.parties.count() != 2:
        raise GuardError("Both a buyer and a seller must be set on the deal before inviting.")
    invitee = deal.parties.exclude(user_id=deal.created_by_id).first()
    if invitee is None or not (invitee.user_id or invitee.invited_contact):
        raise GuardError("The invited party needs contact information or an existing account.")


def guard_parties_verified(deal: Deal) -> None:
    parties = list(deal.parties.all())
    if len(parties) != 2 or any(party.identity_verified_at is None for party in parties):
        raise GuardError("Both parties must have an approved identity verification.")


def guard_vehicle_verified(deal: Deal) -> None:
    if deal.vin_decoded_at is None:
        raise GuardError("The VIN has not been decoded yet.")
    if not deal.title_check_passed:
        raise GuardError("The title history check has not passed.")
    if deal.has_lien:
        raise GuardError("A vehicle with a lien cannot proceed, v1 excludes liens (CLAUDE.md D4).")
    if not deal.maryland_title:
        raise GuardError("Only a Maryland title is supported in v1.")
    if not deal.seller_name_matches_identity:
        raise GuardError("The seller's name on the title must match their verified identity.")


def guard_terms_agreed(deal: Deal) -> None:
    terms = deal.terms_versions.first()  # DealTerms.Meta.ordering is -version
    if terms is None or terms.accepted_by_buyer_at is None or terms.accepted_by_seller_at is None:
        raise GuardError("Both parties must accept the same terms version.")


def guard_funded(deal: Deal) -> None:
    terms = deal.terms_versions.first()
    if terms is None or terms.accepted_by_buyer_at is None or terms.accepted_by_seller_at is None:
        raise GuardError("Terms must be agreed before funding.")
    if deal.funded_amount_cents is None:
        raise GuardError("No funding confirmation has been recorded yet.")
    if deal.funded_amount_cents != terms.total_due_from_buyer_cents:
        raise GuardError(
            f"Funded amount {deal.funded_amount_cents} does not match the agreed total "
            f"{terms.total_due_from_buyer_cents} (CLAUDE.md section 7 rule 6)."
        )


def guard_documents_signed(deal: Deal) -> None:
    # Local import, same reason as guard_closed below: apps.documents
    # imports apps.deals (Document.deal).
    from apps.documents.models import REQUIRED_HANDOFF_DOCUMENTS
    from apps.documents.services import all_documents_fully_signed, current_document

    if deal.odometer_reading_miles is None:
        raise GuardError("The odometer reading must be recorded before documents can be signed.")
    if not all_documents_fully_signed(deal):
        raise GuardError(
            "Both parties must sign the bill of sale and odometer disclosure, and the signed "
            "copies must be stored, first."
        )
    for kind in REQUIRED_HANDOFF_DOCUMENTS:
        document = current_document(deal, kind)
        assert document is not None, "all_documents_fully_signed already guarantees this"
        if document.data.get("odometer_miles") != deal.odometer_reading_miles:
            raise GuardError(
                f"The signed {document.get_kind_display().lower()} shows a different odometer "
                "reading than the one recorded on the deal."
            )


def guard_handoff_confirmed(deal: Deal) -> None:
    if deal.buyer_confirmed_handoff_at is None or deal.seller_confirmed_handoff_at is None:
        raise GuardError("Both parties must confirm the handoff.")


def guard_funds_released(deal: Deal) -> None:
    # Two ways to release (CLAUDE.md D18): the buyer's own tap with
    # step-up, or the inspection window ending with no problem reported.
    if deal.buyer_approved_release_at is None and deal.auto_release_requested_at is None:
        raise GuardError(
            "The buyer must approve release with step-up authentication, or the inspection window must end, first."
        )
    if not deal.handed_over:
        raise GuardError("Funds are only released after both parties confirmed the handoff.")
    if not deal.escrow_release_confirmed:
        raise GuardError("Escrow has not confirmed the release yet.")


def guard_closed(deal: Deal) -> None:
    # Import here, not at module level: apps.payments imports apps.deals
    # (LedgerTransaction.deal), so importing it back at the top of this
    # file would be a circular import at app-loading time.
    from apps.payments import ledger

    if ledger.get_balance_cents(ledger.escrow_held_account_code(deal)) != 0:
        raise GuardError("Escrow has not been fully settled for this deal yet.")
    if ledger.get_balance_cents(ledger.seller_payable_account_code(deal)) != 0:
        raise GuardError("The seller has not been paid out yet.")
    if not ledger.fee_revenue_recognized_for_deal(deal):
        raise GuardError("Platform fee revenue has not been recognized for this deal yet.")


def guard_cancelled(deal: Deal) -> None:
    # Already enforced by states.ALLOWED_TRANSITIONS (CANCELLED is only
    # reachable from pre-funding states), kept as a documented no-op so
    # every target state below has an entry.
    return None


def guard_expired(deal: Deal) -> None:
    # Which deals have timed out is decided by whatever calls
    # transitions.transition() (a scheduled task, once one exists), not
    # by this guard.
    return None


def guard_disputed(deal: Deal) -> None:
    # Already enforced by states.ALLOWED_TRANSITIONS (DISPUTED is only
    # reachable from funded, documents_signed, and handoff_confirmed).
    return None


def guard_refunded(deal: Deal) -> None:
    if not deal.escrow_refund_confirmed:
        raise GuardError("Escrow has not confirmed the refund yet.")
    # Once the car changed hands, the buyer never gets the money back
    # while keeping the car (CLAUDE.md D18).
    if deal.handed_over and deal.seller_confirmed_return_at is None:
        raise GuardError("The seller must confirm the car, keys, and title are back before the buyer is refunded.")


GUARDS: dict[str, Callable[[Deal], None]] = {
    DealState.INVITED: guard_invited,
    DealState.PARTIES_VERIFIED: guard_parties_verified,
    DealState.VEHICLE_VERIFIED: guard_vehicle_verified,
    DealState.TERMS_AGREED: guard_terms_agreed,
    DealState.FUNDED: guard_funded,
    DealState.DOCUMENTS_SIGNED: guard_documents_signed,
    DealState.HANDOFF_CONFIRMED: guard_handoff_confirmed,
    DealState.FUNDS_RELEASED: guard_funds_released,
    DealState.CLOSED: guard_closed,
    DealState.CANCELLED: guard_cancelled,
    DealState.EXPIRED: guard_expired,
    DealState.DISPUTED: guard_disputed,
    DealState.REFUNDED: guard_refunded,
}
