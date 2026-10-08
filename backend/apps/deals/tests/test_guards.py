# Each guard function in isolation: given a deal in a particular state of
# readiness, does the guard accept or reject it, with the right reason.
import pytest

from apps.deals.guards import (
    GuardError,
    guard_closed,
    guard_funded,
    guard_invited,
    guard_parties_verified,
    guard_terms_agreed,
    guard_vehicle_verified,
)
from apps.deals.models import Deal, DealParty, DealRole, DealTerms
from apps.deals.tests.factories import SAMPLE_VIN, UserFactory
from apps.payments import ledger

pytestmark = pytest.mark.django_db


def make_deal(**kwargs):
    buyer = UserFactory()
    defaults = {"created_by": buyer, "vin": SAMPLE_VIN, "asking_price_cents": 2_500_000}
    defaults.update(kwargs)
    deal = Deal.objects.create(**defaults)
    return deal, buyer


# --- guard_invited ---


def test_guard_invited_passes_with_valid_vin_price_and_both_parties():
    deal, buyer = make_deal()
    DealParty.objects.create(deal=deal, role=DealRole.BUYER, user=buyer)
    DealParty.objects.create(deal=deal, role=DealRole.SELLER, invited_contact="seller@example.com")
    guard_invited(deal)  # does not raise


def test_guard_invited_rejects_missing_vin():
    deal, buyer = make_deal(vin="")
    DealParty.objects.create(deal=deal, role=DealRole.BUYER, user=buyer)
    DealParty.objects.create(deal=deal, role=DealRole.SELLER, invited_contact="seller@example.com")
    with pytest.raises(GuardError, match="VIN"):
        guard_invited(deal)


def test_guard_invited_rejects_zero_price():
    deal, buyer = make_deal(asking_price_cents=0)
    DealParty.objects.create(deal=deal, role=DealRole.BUYER, user=buyer)
    DealParty.objects.create(deal=deal, role=DealRole.SELLER, invited_contact="seller@example.com")
    with pytest.raises(GuardError, match="price"):
        guard_invited(deal)


def test_guard_invited_rejects_missing_invitee_contact():
    deal, buyer = make_deal()
    DealParty.objects.create(deal=deal, role=DealRole.BUYER, user=buyer)
    DealParty.objects.create(deal=deal, role=DealRole.SELLER)  # no user, no contact
    with pytest.raises(GuardError, match="contact"):
        guard_invited(deal)


# --- guard_parties_verified ---


def test_guard_parties_verified_passes_when_both_verified():
    deal, buyer = make_deal()
    DealParty.objects.create(deal=deal, role=DealRole.BUYER, user=buyer, identity_verified_at="2026-01-01T00:00:00Z")
    DealParty.objects.create(
        deal=deal, role=DealRole.SELLER, invited_contact="s@example.com", identity_verified_at="2026-01-01T00:00:00Z"
    )
    guard_parties_verified(deal)


def test_guard_parties_verified_rejects_when_one_unverified():
    deal, buyer = make_deal()
    DealParty.objects.create(deal=deal, role=DealRole.BUYER, user=buyer, identity_verified_at="2026-01-01T00:00:00Z")
    DealParty.objects.create(deal=deal, role=DealRole.SELLER, invited_contact="s@example.com")
    with pytest.raises(GuardError):
        guard_parties_verified(deal)


# --- guard_vehicle_verified ---


def test_guard_vehicle_verified_rejects_a_lien():
    deal, _buyer = make_deal()
    deal.vin_decoded_at = "2026-01-01T00:00:00Z"
    deal.title_check_passed = True
    deal.has_lien = True
    deal.maryland_title = True
    deal.seller_name_matches_identity = True
    with pytest.raises(GuardError, match="lien"):
        guard_vehicle_verified(deal)


def test_guard_vehicle_verified_passes_when_everything_checks_out():
    deal, _buyer = make_deal()
    deal.vin_decoded_at = "2026-01-01T00:00:00Z"
    deal.title_check_passed = True
    deal.has_lien = False
    deal.maryland_title = True
    deal.seller_name_matches_identity = True
    guard_vehicle_verified(deal)


# --- guard_terms_agreed / guard_funded ---


def test_guard_terms_agreed_rejects_one_sided_acceptance():
    deal, _buyer = make_deal()
    DealTerms.objects.create(
        deal=deal,
        version=1,
        price_cents=2_500_000,
        buyer_fee_cents=9900,
        seller_fee_cents=9900,
        inspection_window_hours=48,
        accepted_by_buyer_at="2026-01-01T00:00:00Z",
    )
    with pytest.raises(GuardError):
        guard_terms_agreed(deal)


def test_guard_funded_rejects_amount_mismatch():
    deal, _buyer = make_deal()
    DealTerms.objects.create(
        deal=deal,
        version=1,
        price_cents=2_500_000,
        buyer_fee_cents=9900,
        seller_fee_cents=9900,
        inspection_window_hours=48,
        accepted_by_buyer_at="2026-01-01T00:00:00Z",
        accepted_by_seller_at="2026-01-01T00:00:00Z",
    )
    deal.funded_amount_cents = 2_500_000  # missing the buyer fee
    with pytest.raises(GuardError, match="does not match"):
        guard_funded(deal)


def test_guard_funded_passes_with_exact_total():
    deal, _buyer = make_deal()
    DealTerms.objects.create(
        deal=deal,
        version=1,
        price_cents=2_500_000,
        buyer_fee_cents=9900,
        seller_fee_cents=9900,
        inspection_window_hours=48,
        accepted_by_buyer_at="2026-01-01T00:00:00Z",
        accepted_by_seller_at="2026-01-01T00:00:00Z",
    )
    deal.funded_amount_cents = 2_509_900
    guard_funded(deal)


# --- guard_closed ---


def test_guard_closed_rejects_when_never_funded():
    # A zero escrow balance looks the same whether the deal was never
    # funded or was already fully settled, either way there's nothing to
    # close.
    deal, _buyer = make_deal()
    with pytest.raises(GuardError):
        guard_closed(deal)


def test_guard_closed_rejects_when_funded_but_escrow_not_yet_settled():
    deal, _buyer = make_deal()
    terms = DealTerms.objects.create(
        deal=deal, version=1, price_cents=2_500_000, buyer_fee_cents=9900, seller_fee_cents=9900, inspection_window_hours=48
    )
    ledger.post_funding(deal=deal, terms=terms)
    with pytest.raises(GuardError, match="settled"):
        guard_closed(deal)


def test_guard_closed_rejects_when_revenue_not_yet_recognized():
    deal, _buyer = make_deal()
    terms = DealTerms.objects.create(
        deal=deal, version=1, price_cents=2_500_000, buyer_fee_cents=9900, seller_fee_cents=9900, inspection_window_hours=48
    )
    ledger.post_funding(deal=deal, terms=terms)
    ledger.settle_escrow(deal=deal, terms=terms, description="settled")
    with pytest.raises(GuardError, match="revenue"):
        guard_closed(deal)


def test_guard_closed_passes_once_escrow_settled_and_revenue_recognized():
    deal, _buyer = make_deal()
    terms = DealTerms.objects.create(
        deal=deal, version=1, price_cents=2_500_000, buyer_fee_cents=9900, seller_fee_cents=9900, inspection_window_hours=48
    )
    ledger.post_funding(deal=deal, terms=terms)
    ledger.settle_escrow(deal=deal, terms=terms, description="settled")
    ledger.recognize_fee_revenue(deal=deal, terms=terms)
    guard_closed(deal)
