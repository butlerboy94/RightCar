# post_transaction() is the ledger's transition()-equivalent: the one
# gateway that must reject anything unbalanced (CLAUDE.md section 7 rule
# 3), and the deal-lifecycle postings built on top of it must always
# balance and only recognize revenue when a deal actually closes.
import pytest

from apps.deals.models import Deal, DealTerms
from apps.deals.tests.factories import SAMPLE_VIN, UserFactory
from apps.payments import ledger

pytestmark = pytest.mark.django_db


def make_deal_and_terms(price_cents=2_500_000, buyer_fee_cents=9_900, seller_fee_cents=9_900):
    buyer = UserFactory()
    deal = Deal.objects.create(created_by=buyer, vin=SAMPLE_VIN, asking_price_cents=price_cents)
    terms = DealTerms.objects.create(
        deal=deal,
        version=1,
        price_cents=price_cents,
        buyer_fee_cents=buyer_fee_cents,
        seller_fee_cents=seller_fee_cents,
        inspection_window_hours=48,
    )
    return deal, terms


def test_post_transaction_rejects_unbalanced_entries():
    deal, _terms = make_deal_and_terms()
    with pytest.raises(ledger.LedgerError):
        ledger.post_transaction(
            deal=deal,
            description="not balanced",
            entries=[("some_account", 100), ("other_account", -50)],
        )


def test_post_transaction_accepts_balanced_entries_and_updates_balances():
    deal, _terms = make_deal_and_terms()
    ledger.post_transaction(
        deal=deal,
        description="balanced",
        entries=[("account_a", 500), ("account_b", -500)],
    )
    assert ledger.get_balance_cents("account_a") == 500
    assert ledger.get_balance_cents("account_b") == -500


def test_unbalanced_entries_write_nothing():
    from apps.payments.models import LedgerTransaction

    deal, _terms = make_deal_and_terms()
    before = LedgerTransaction.objects.count()
    with pytest.raises(ledger.LedgerError):
        ledger.post_transaction(deal=deal, description="x", entries=[("a", 1)])
    assert LedgerTransaction.objects.count() == before


def test_post_funding_balances_and_splits_correctly():
    deal, terms = make_deal_and_terms(price_cents=2_500_000, buyer_fee_cents=9_900, seller_fee_cents=9_900)
    ledger.post_funding(deal=deal, terms=terms)

    assert ledger.get_balance_cents(ledger.escrow_held_account_code(deal)) == 2_509_900
    assert ledger.get_balance_cents(ledger.seller_payable_account_code(deal)) == -(2_500_000 - 9_900)
    assert ledger.get_balance_cents(ledger.BUYER_FEE_RECEIVABLE_ACCOUNT) == -9_900
    assert ledger.get_balance_cents(ledger.SELLER_FEE_RECEIVABLE_ACCOUNT) == -9_900


def test_settle_escrow_clears_escrow_and_seller_payable():
    deal, terms = make_deal_and_terms()
    ledger.post_funding(deal=deal, terms=terms)

    ledger.settle_escrow(deal=deal, terms=terms, description="settled")

    assert ledger.get_balance_cents(ledger.escrow_held_account_code(deal)) == 0
    assert ledger.get_balance_cents(ledger.seller_payable_account_code(deal)) == 0
    # Fee-receivable accounts are global, so check this deal's own net
    # contribution nets to zero rather than the whole account's balance,
    # another deal's funding could be sitting in the same account.
    assert ledger.get_balance_cents(ledger.BUYER_FEE_RECEIVABLE_ACCOUNT) == 0
    assert ledger.get_balance_cents(ledger.SELLER_FEE_RECEIVABLE_ACCOUNT) == 0


def test_settle_escrow_alone_never_recognizes_revenue():
    """The refund path calls settle_escrow() and nothing else, no fee
    should ever be recognized (CLAUDE.md: no fee on cancel/expire/refund)."""
    deal, terms = make_deal_and_terms()
    ledger.post_funding(deal=deal, terms=terms)
    ledger.settle_escrow(deal=deal, terms=terms, description="refunded")

    assert ledger.get_balance_cents(ledger.PLATFORM_FEE_REVENUE_ACCOUNT) == 0
    assert ledger.fee_revenue_recognized_for_deal(deal) is False


def test_recognize_fee_revenue_credits_platform_revenue():
    deal, terms = make_deal_and_terms(buyer_fee_cents=9_900, seller_fee_cents=9_900)
    ledger.post_funding(deal=deal, terms=terms)
    ledger.settle_escrow(deal=deal, terms=terms, description="settled")

    ledger.recognize_fee_revenue(deal=deal, terms=terms)

    assert ledger.get_balance_cents(ledger.PLATFORM_FEE_REVENUE_ACCOUNT) == -19_800
    assert ledger.fee_revenue_recognized_for_deal(deal) is True
    # Both receivable accounts now hold a genuine outstanding balance:
    # revenue earned but not yet actually collected from the escrow
    # partner (see the ledger.py module docstring and CLAUDE.md section 18).
    assert ledger.get_balance_cents(ledger.BUYER_FEE_RECEIVABLE_ACCOUNT) == 9_900
    assert ledger.get_balance_cents(ledger.SELLER_FEE_RECEIVABLE_ACCOUNT) == 9_900


def test_full_lifecycle_leaves_every_account_traceable_to_zero_or_revenue():
    """Funding then settling then recognizing revenue, in the order
    close_deal() actually calls them, should leave escrow_held and
    seller_payable at zero and platform_fee_revenue holding exactly the
    two fees, nothing lost or double-counted anywhere."""
    deal, terms = make_deal_and_terms(price_cents=1_000_000, buyer_fee_cents=5_000, seller_fee_cents=7_000)

    ledger.post_funding(deal=deal, terms=terms)
    ledger.settle_escrow(deal=deal, terms=terms, description="settled")
    ledger.recognize_fee_revenue(deal=deal, terms=terms)

    assert ledger.get_balance_cents(ledger.escrow_held_account_code(deal)) == 0
    assert ledger.get_balance_cents(ledger.seller_payable_account_code(deal)) == 0
    assert ledger.get_balance_cents(ledger.PLATFORM_FEE_REVENUE_ACCOUNT) == -12_000
