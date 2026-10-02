# Use cases: the actions a person (or a later build step's webhook
# handler) actually performs on a deal. Each one records whatever data
# the action produced, then calls transition() when that action completes
# a state's guard conditions. Where two independent facts both have to be
# true before a move is allowed (both parties verified, both accepted
# terms, both confirmed handoff), the function only attempts the
# transition once the second fact lands, so a service call never raises
# a GuardError just because the OTHER party hasn't acted yet.
from django.db import transaction as db_transaction
from django.utils import timezone

from apps.payments import ledger
from apps.payments.fees import get_buyer_fee_cents, get_seller_fee_cents

from .models import Deal, DealEvent, DealParty, DealRole, DealTerms, OdometerStatus
from .states import DealState
from .transitions import transition


class DealActionError(Exception):
    """A person tried an action that doesn't fit where the deal is or who
    they are on it (the seller trying to fund, a second funding attempt).
    The message is safe to show them. Different from GuardError, which is
    the state machine itself refusing a move."""


def _require_role(deal: Deal, actor, role: str, message: str) -> DealParty:
    """The actor's party on this deal, if it has the given role."""
    party = deal.parties.filter(user=actor).first() if actor is not None else None
    if party is None or party.role != role:
        raise DealActionError(message)
    return party


def create_deal(*, creator, role: str, vin: str, asking_price_cents: int) -> Deal:
    """Starts a new deal. The creator takes one role (buyer or seller),
    state starts at 'created'. Does not transition anything, 'invited'
    only happens once the other party is added."""
    deal = Deal.objects.create(created_by=creator, vin=vin, asking_price_cents=asking_price_cents)
    DealParty.objects.create(deal=deal, role=role, user=creator)
    return deal


def invite_second_party(*, deal: Deal, invited_contact: str, actor=None) -> Deal:
    """Adds the other party as an invited contact and moves the deal to
    'invited'. CLAUDE.md section 6.3: triggered by the deal creator.
    Atomic, so a refused transition never leaves a half-invited party
    behind."""
    if deal.state != DealState.CREATED or deal.parties.count() != 1:
        raise DealActionError("The other person has already been invited to this deal.")
    creator_party = deal.parties.get(user_id=deal.created_by_id)
    other_role = DealRole.SELLER if creator_party.role == DealRole.BUYER else DealRole.BUYER
    with db_transaction.atomic():
        DealParty.objects.create(deal=deal, role=other_role, invited_contact=invited_contact)
        return transition(
            deal_id=deal.id,
            to_state=DealState.INVITED,
            actor=actor,
            event_type="party_invited",
            data={"invited_contact": invited_contact},
        )


def verify_party_identity(*, party: DealParty, actor=None) -> Deal:
    """Records one party's identity verification result. Moves the deal
    to 'parties_verified' once both parties are done, and kicks off
    vehicle verification right after (CLAUDE.md section 6.3: identity and
    vehicle checks happen back to back, no separate human trigger needed
    for the second one). Called by apps.identity.services
    .handle_identity_webhook once the (mock, for now) identity adapter
    approves a party."""
    party.identity_verified_at = timezone.now()
    party.save(update_fields=["identity_verified_at", "updated_at"])
    deal = party.deal
    if not deal.parties.filter(identity_verified_at__isnull=True).exists():
        deal = transition(
            deal_id=deal.id,
            to_state=DealState.PARTIES_VERIFIED,
            actor=actor,
            event_type="identity_verified",
        )
        # Local import: apps.vehicles.services imports back into
        # apps.deals.services (verify_vehicle), a module-level import
        # here would be circular.
        from apps.vehicles.services import request_vehicle_verification

        request_vehicle_verification(deal=deal)
        return deal
    return deal


def verify_vehicle(
    *,
    deal: Deal,
    title_check_passed: bool,
    has_lien: bool,
    maryland_title: bool,
    seller_name_matches_identity: bool,
    actor=None,
) -> Deal:
    """Records the VIN decode and title check outcome and attempts the
    move to 'vehicle_verified'. Called by apps.vehicles.services
    .handle_outbox_verify_vehicle once the real NHTSA vPIC decode and the
    (mock, for now) title check both return."""
    deal.vin_decoded_at = timezone.now()
    deal.title_check_passed = title_check_passed
    deal.has_lien = has_lien
    deal.maryland_title = maryland_title
    deal.seller_name_matches_identity = seller_name_matches_identity
    deal.save(
        update_fields=[
            "vin_decoded_at",
            "title_check_passed",
            "has_lien",
            "maryland_title",
            "seller_name_matches_identity",
            "updated_at",
        ]
    )
    return transition(
        deal_id=deal.id, to_state=DealState.VEHICLE_VERIFIED, actor=actor, event_type="vehicle_verified"
    )


def propose_terms(*, deal: Deal, price_cents: int, handoff_details: str = "") -> DealTerms:
    """Creates a new, immutable terms version. Fees are locked in now from
    settings (CLAUDE.md section 7 rule 5), never typed as a literal.
    Proposing a new version replaces the old one, so both parties have
    to accept again."""
    if deal.state != DealState.VEHICLE_VERIFIED:
        raise DealActionError("Terms can be proposed once both of you and the car are verified.")
    if price_cents <= 0:
        raise DealActionError("The price has to be more than $0.")
    last = deal.terms_versions.first()  # DealTerms.Meta.ordering is -version
    version = (last.version + 1) if last else 1
    return DealTerms.objects.create(
        deal=deal,
        version=version,
        price_cents=price_cents,
        buyer_fee_cents=get_buyer_fee_cents(),
        seller_fee_cents=get_seller_fee_cents(),
        handoff_details=handoff_details,
    )


def accept_terms(*, terms: DealTerms, role: str, actor=None, ip_address: str | None = None) -> Deal:
    """Records one party's acceptance of a specific terms version. Moves
    the deal to 'terms_agreed' once both parties accepted the SAME
    version (a new version created after one accepts starts over).
    Funding is a separate step the buyer takes (start_funding), with
    step-up auth, per CLAUDE.md section 6.3."""
    deal = terms.deal
    if deal.state != DealState.VEHICLE_VERIFIED:
        raise DealActionError("Terms can only be accepted while the deal is open for terms.")
    latest = deal.terms_versions.first()
    if latest is None or latest.pk != terms.pk:
        raise DealActionError("These terms were replaced by a newer version. Please review the latest one.")
    now = timezone.now()
    if role == DealRole.BUYER:
        terms.accepted_by_buyer_at = now
        terms.save(update_fields=["accepted_by_buyer_at", "updated_at"])
    elif role == DealRole.SELLER:
        terms.accepted_by_seller_at = now
        terms.save(update_fields=["accepted_by_seller_at", "updated_at"])
    else:
        raise ValueError(f"Unknown role: {role!r}")

    if terms.accepted_by_buyer_at and terms.accepted_by_seller_at:
        return transition(
            deal_id=deal.id,
            to_state=DealState.TERMS_AGREED,
            actor=actor,
            event_type="terms_accepted",
            data={"terms_version": terms.version},
            ip_address=ip_address,
        )
    return deal


def start_funding(*, deal: Deal, actor, ip_address: str | None = None):
    """The buyer asks the escrow partner to take their funds (CLAUDE.md
    section 6.3: "Buyer initiated funding with step-up auth"). The caller
    (the API) has already checked the step-up. Does not transition: the
    move to 'funded' happens when the escrow webhook confirms the money
    actually arrived (fund_deal below).

    Refuses a second attempt while one is pending or done, so a double
    tap can never open two funding transactions, on top of the
    idempotency key the API also requires (section 5.5)."""
    # Local imports: apps.payments imports this module back.
    from apps.payments.models import EscrowTransactionKind
    from apps.payments.services import initiate_funding

    with db_transaction.atomic():
        deal = Deal.objects.select_for_update().get(pk=deal.pk)
        if deal.state != DealState.TERMS_AGREED:
            raise DealActionError("Funding opens once both of you have agreed to the same terms.")
        _require_role(deal, actor, DealRole.BUYER, "Only the buyer can fund escrow.")
        if deal.escrow_transactions.filter(kind=EscrowTransactionKind.FUNDING).exists():
            raise DealActionError("Funding has already been started for this deal.")
        terms = deal.terms_versions.first()
        assert terms is not None, "terms_agreed already guarantees a terms version exists"
        escrow_transaction = initiate_funding(deal=deal, terms=terms)
        DealEvent.objects.create(
            deal=deal,
            event_type="funding_initiated",
            actor=actor,
            from_state=deal.state,
            to_state=deal.state,
            data={"amount_cents": escrow_transaction.amount_cents, "terms_version": terms.version},
            ip_address=ip_address,
        )
    return escrow_transaction


def fund_deal(*, deal: Deal, funded_amount_cents: int, actor=None) -> Deal:
    """Records the escrow partner's funding confirmation, moves the deal
    to 'funded', and posts the ledger entry for the money landing in
    escrow. The transition happens first: if funded_amount_cents doesn't
    match the agreed total, guard_funded rejects it before anything gets
    posted to the ledger. Called by apps.payments.services
    .handle_escrow_webhook once the (mock, for now) escrow adapter
    confirms funding."""
    deal.funded_amount_cents = funded_amount_cents
    deal.save(update_fields=["funded_amount_cents", "updated_at"])
    with db_transaction.atomic():
        deal = transition(
            deal_id=deal.id,
            to_state=DealState.FUNDED,
            actor=actor,
            event_type="escrow_funded",
            data={"amount_cents": funded_amount_cents},
        )
        terms = deal.terms_versions.first()
        assert terms is not None, "guard_funded already guarantees a terms version exists"
        ledger.post_funding(deal=deal, terms=terms)
    return deal


def record_odometer(
    *,
    deal: Deal,
    odometer_reading_miles: int,
    odometer_status: str = OdometerStatus.ACTUAL,
    actor=None,
) -> Deal:
    """Records the mileage at the handoff and queues the bill of sale and
    odometer disclosure to be generated from it (CLAUDE.md D12: the
    odometer disclosure must reflect the mileage when ownership
    transfers, so documents are only prepared once it is recorded).

    Can be corrected until anyone signs. Recording a different reading
    before then makes apps.documents supersede the unsigned documents
    with new versions. After the first signature it is locked, changing
    it would mean invalidating someone's signature."""
    # Local import: apps.documents.services imports back into this
    # module (complete_document_signing), a module-level import here
    # would be circular.
    from apps.documents.services import (
        DocumentError,
        deal_has_any_signatures,
        request_handoff_documents,
    )

    if deal.state != DealState.FUNDED:
        raise DocumentError("The odometer is recorded at the handoff, after the buyer's funds are held.")
    if odometer_reading_miles < 0:
        raise DocumentError("The odometer reading can't be negative.")
    if odometer_status not in OdometerStatus.values:
        raise DocumentError(f"Unknown odometer status {odometer_status!r}.")

    with db_transaction.atomic():
        if deal_has_any_signatures(deal):
            raise DocumentError(
                "The documents have already been signed with the current reading, it can't be changed now."
            )
        deal.odometer_reading_miles = odometer_reading_miles
        deal.odometer_status = odometer_status
        deal.save(update_fields=["odometer_reading_miles", "odometer_status", "updated_at"])
        request_handoff_documents(deal=deal)
    return deal


def complete_document_signing(*, deal: Deal, actor=None) -> Deal:
    """Moves the deal to 'documents_signed'. Called by
    apps.documents.services once both parties have signed both documents
    and the signed PDFs are stored. guard_documents_signed checks those
    rows itself, so this can't be used to skip the actual signing."""
    return transition(
        deal_id=deal.id, to_state=DealState.DOCUMENTS_SIGNED, actor=actor, event_type="documents_signed"
    )


def confirm_handoff(*, deal: Deal, role: str, actor=None) -> Deal:
    """Records one party's handoff confirmation. Moves the deal to
    'handoff_confirmed' once both have confirmed."""
    if deal.state != DealState.DOCUMENTS_SIGNED:
        raise DealActionError("The handoff is confirmed after both of you have signed the documents.")
    now = timezone.now()
    if role == DealRole.BUYER:
        deal.buyer_confirmed_handoff_at = now
        deal.save(update_fields=["buyer_confirmed_handoff_at", "updated_at"])
    elif role == DealRole.SELLER:
        deal.seller_confirmed_handoff_at = now
        deal.save(update_fields=["seller_confirmed_handoff_at", "updated_at"])
    else:
        raise ValueError(f"Unknown role: {role!r}")

    if deal.buyer_confirmed_handoff_at and deal.seller_confirmed_handoff_at:
        return transition(
            deal_id=deal.id, to_state=DealState.HANDOFF_CONFIRMED, actor=actor, event_type="handoff_confirmed"
        )
    return deal


def approve_release(*, deal: Deal, actor=None, ip_address: str | None = None) -> Deal:
    """Buyer approves release. Step-up auth enforcement (passkey, 5
    minute window) lands with apps.accounts.step_up in a later build
    step, this only records that approval happened, then immediately
    asks the escrow partner to release funds. Does not transition by
    itself, confirm_escrow_release() does that once the escrow webhook
    arrives, matching CLAUDE.md section 6.3: 'to funds_released' is
    triggered by the escrow webhook, which always arrives after the
    buyer's approval in the real flow. The API checks the step-up and
    that the caller is the buyer before calling this. Refuses a second
    approval, so a double tap can never ask escrow to release twice."""
    # Local import: apps.payments.services imports back into
    # apps.deals.services (confirm_escrow_release), a module-level
    # import here would be circular.
    from apps.payments.services import request_release

    with db_transaction.atomic():
        deal = Deal.objects.select_for_update().get(pk=deal.pk)
        # DISPUTED too: ops can settle a dispute by having the buyer
        # release after all (CLAUDE.md section 6.2, disputed ->
        # funds_released), but only a dispute raised after both
        # confirmed the handoff. Before that the car never changed
        # hands, so that dispute can only end in a refund. Same rule as
        # apps/deals/api/actions.py, which decides when the button shows.
        handed_over = deal.buyer_confirmed_handoff_at is not None and deal.seller_confirmed_handoff_at is not None
        if deal.state not in (DealState.HANDOFF_CONFIRMED, DealState.DISPUTED) or not handed_over:
            raise DealActionError("Funds can be released once both of you have confirmed the handoff.")
        if deal.buyer_approved_release_at is not None:
            raise DealActionError("You've already approved the release.")
        deal.buyer_approved_release_at = timezone.now()
        deal.save(update_fields=["buyer_approved_release_at", "updated_at"])
        DealEvent.objects.create(
            deal=deal,
            event_type="release_approved",
            actor=actor,
            from_state=deal.state,
            to_state=deal.state,
            ip_address=ip_address,
        )
        request_release(deal=deal)
    return deal


def confirm_escrow_release(*, deal: Deal, actor=None) -> Deal:
    """Records the escrow partner's release confirmation and moves the
    deal to 'funds_released'. Called by apps.payments.services
    .handle_escrow_webhook once the (mock, for now) escrow adapter
    confirms release."""
    # Local import: apps.integrations.outbox imports apps.deals.models.
    from apps.integrations.outbox import enqueue

    with db_transaction.atomic():
        deal.escrow_release_confirmed = True
        deal.save(update_fields=["escrow_release_confirmed", "updated_at"])
        deal = transition(
            deal_id=deal.id, to_state=DealState.FUNDS_RELEASED, actor=actor, event_type="funds_released"
        )
        # CLAUDE.md section 6.3: closing is a system task, nobody presses
        # a button for it. Queued through the outbox in the same
        # transaction, so it can't be lost if a worker dies right here.
        enqueue(deal=deal, kind="deals.close", payload={"deal_id": str(deal.id)})
    return deal


def handle_outbox_close_deal(message) -> None:
    """OutboxMessage handler for "deals.close". Safe to run twice: a deal
    that's already closed is left alone."""
    deal = Deal.objects.get(pk=message.payload["deal_id"])
    if deal.state == DealState.CLOSED:
        return
    close_deal(deal=deal)


def close_deal(*, deal: Deal, actor=None) -> Deal:
    """Settles escrow (clears escrow_held and seller_payable), recognizes
    the platform's fee revenue, and moves the deal to 'closed'. Posted
    before the transition this time, not after: guard_closed checks the
    ledger itself balances, so the posting has to exist first for the
    guard to see it. Wrapped in one atomic block so a guard rejection
    rolls back the postings too, never leaving an orphaned entry."""
    terms = deal.terms_versions.first()
    assert terms is not None, "reaching funds_released already guarantees a terms version exists"
    with db_transaction.atomic():
        ledger.settle_escrow(deal=deal, terms=terms, description="Escrow settled, seller paid")
        ledger.recognize_fee_revenue(deal=deal, terms=terms)
        deal = transition(deal_id=deal.id, to_state=DealState.CLOSED, actor=actor, event_type="deal_closed")
    return deal


def cancel_deal(*, deal: Deal, actor=None, reason: str = "") -> Deal:
    """reason is optional for a party cancelling, ops always gives one
    (apps/ops/actions.py), and it's kept on the event."""
    return transition(
        deal_id=deal.id,
        to_state=DealState.CANCELLED,
        actor=actor,
        event_type="deal_cancelled",
        data={"reason": reason} if reason else None,
    )


def expire_deal(*, deal: Deal, actor=None, reason: str = "") -> Deal:
    return transition(
        deal_id=deal.id,
        to_state=DealState.EXPIRED,
        actor=actor,
        event_type="deal_expired",
        data={"reason": reason} if reason else None,
    )


def dispute_deal(*, deal: Deal, actor=None, reason: str = "") -> Deal:
    return transition(
        deal_id=deal.id,
        to_state=DealState.DISPUTED,
        actor=actor,
        event_type="deal_disputed",
        data={"reason": reason},
    )


def refund_deal(*, deal: Deal, actor=None) -> Deal:
    """Records the escrow partner's refund confirmation, moves the deal
    to 'refunded', and settles escrow back out, same entries as closing's
    settle_escrow step, just meaning the cash went back to the buyer
    instead of out to the seller. No fee is ever recognized here (CLAUDE.md
    section 2: no fee on a refund). Called by apps.payments.services
    .handle_escrow_webhook once the (mock, for now) escrow adapter
    confirms a refund, itself triggered by apps.payments.services
    .request_refund(), which ops calls (apps/ops/actions.py)."""
    deal.escrow_refund_confirmed = True
    deal.save(update_fields=["escrow_refund_confirmed", "updated_at"])
    terms = deal.terms_versions.first()
    assert terms is not None, "reaching funded already guarantees a terms version exists"
    with db_transaction.atomic():
        deal = transition(
            deal_id=deal.id, to_state=DealState.REFUNDED, actor=actor, event_type="deal_refunded"
        )
        ledger.settle_escrow(
            deal=deal, terms=terms, description="Escrow settled, funds returned to buyer"
        )
    return deal
