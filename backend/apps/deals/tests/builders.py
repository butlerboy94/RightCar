# Step-by-step helpers for driving a fresh deal to a specific checkpoint
# state through the real service layer, so edge-coverage tests don't each
# have to re-walk the whole happy path by hand.
from apps.deals import services
from apps.deals.models import Deal, DealRole, DealTerms
from apps.deals.tests.factories import SAMPLE_VIN, UserFactory


def start_deal() -> Deal:
    """A fresh deal in 'created', with a buyer and a seller-to-be-invited."""
    buyer = UserFactory()
    return services.create_deal(
        creator=buyer, role=DealRole.BUYER, vin=SAMPLE_VIN, asking_price_cents=2_500_000
    )


def to_invited(deal: Deal) -> Deal:
    return services.invite_second_party(deal=deal, invited_contact="seller@example.com")


def to_parties_verified(deal: Deal) -> Deal:
    seller = UserFactory()
    seller_party = deal.parties.get(role=DealRole.SELLER)
    seller_party.user = seller  # type: ignore[assignment]  # factory_boy has no type stubs
    seller_party.save(update_fields=["user"])
    buyer_party = deal.parties.get(role=DealRole.BUYER)

    services.verify_party_identity(party=buyer_party)
    return services.verify_party_identity(party=seller_party)


def to_vehicle_verified(deal: Deal) -> Deal:
    return services.verify_vehicle(
        deal=deal,
        title_check_passed=True,
        has_lien=False,
        maryland_title=True,
        seller_name_matches_identity=True,
    )


def to_terms_agreed(deal: Deal) -> tuple[Deal, DealTerms]:
    terms = services.propose_terms(deal=deal, price_cents=deal.asking_price_cents)
    services.accept_terms(terms=terms, role=DealRole.BUYER)
    deal = services.accept_terms(terms=terms, role=DealRole.SELLER)
    return deal, terms


def to_funded(deal: Deal, terms: DealTerms) -> Deal:
    return services.fund_deal(deal=deal, funded_amount_cents=terms.total_due_from_buyer_cents)


def to_documents_signed(deal: Deal) -> Deal:
    # Local import: apps.documents' test helpers import apps.deals, keep
    # this module importable on its own.
    from apps.documents.tests.helpers import generate_and_sign_all

    services.record_odometer(deal=deal, odometer_reading_miles=42_000)
    return generate_and_sign_all(deal)


def to_handoff_confirmed(deal: Deal) -> Deal:
    services.confirm_handoff(deal=deal, role=DealRole.BUYER)
    return services.confirm_handoff(deal=deal, role=DealRole.SELLER)


def to_closed(deal: Deal) -> Deal:
    """Release confirmed directly (no outbox drain, same as to_funded),
    then close."""
    services.approve_release(deal=deal)
    deal = services.confirm_escrow_release(deal=deal)
    return services.close_deal(deal=deal)


def build_deal_at(state: str) -> tuple[Deal, DealTerms | None]:
    """Drives a fresh deal to one of the checkpoint states below (not the
    side states, those are what the edge-coverage tests exercise from
    here) through the real service layer. Returns (deal, terms), terms is
    None before terms_agreed."""
    deal = start_deal()
    terms = None
    if state == "created":
        return deal, terms
    deal = to_invited(deal)
    if state == "invited":
        return deal, terms
    deal = to_parties_verified(deal)
    if state == "parties_verified":
        return deal, terms
    deal = to_vehicle_verified(deal)
    if state == "vehicle_verified":
        return deal, terms
    deal, terms = to_terms_agreed(deal)
    if state == "terms_agreed":
        return deal, terms
    deal = to_funded(deal, terms)
    if state == "funded":
        return deal, terms
    deal = to_documents_signed(deal)
    if state == "documents_signed":
        return deal, terms
    deal = to_handoff_confirmed(deal)
    if state == "handoff_confirmed":
        return deal, terms
    deal = to_closed(deal)
    if state == "closed":
        return deal, terms
    raise ValueError(f"No builder for checkpoint state {state!r}")
