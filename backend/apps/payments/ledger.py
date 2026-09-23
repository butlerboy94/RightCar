# Post balanced transactions, and the deal-lifecycle postings built on
# top of that primitive. post_transaction() is the ONLY way to create a
# LedgerTransaction, mirroring how apps.deals.transitions.transition() is
# the only way to change a deal's state, CLAUDE.md section 7 rule 3: "The
# database enforces this through the ledger service, and tests check it."
#
# Chart of accounts (CLAUDE.md section 7 rule 4). escrow_held and
# seller_payable are per deal, the rest are global, shared across every
# deal:
#   escrow_held:{deal_id}    asset, debit-normal: cash the escrow partner
#                            is holding for this deal right now.
#   seller_payable:{deal_id} liability, credit-normal: the seller's NET
#                            proceeds (price minus their own fee), owed
#                            until the deal closes.
#   buyer_fee_receivable     asset, debit-normal: the buyer's fee, earned
#                            revenue not yet actually collected from the
#                            escrow partner (see CLAUDE.md section 18,
#                            escrow fee handling is still undecided).
#   seller_fee_receivable    asset, debit-normal: same, for the seller's
#                            fee.
#   platform_fee_revenue     revenue, credit-normal: recognized only when
#                            a deal closes (CLAUDE.md: "collected only
#                            when the deal completes").
#   escrow_partner_fee       expense, not posted to in v1, pending the
#                            absorbed-vs-passed-through decision in
#                            CLAUDE.md section 18.
#
# Postings, per deal:
#   funded: Dr escrow_held                total_due_from_buyer
#           Cr seller_payable                  price - seller_fee
#           Cr buyer_fee_receivable            buyer_fee
#           Cr seller_fee_receivable           seller_fee
#   closed (settle_escrow, see below):
#           Dr seller_payable               price - seller_fee
#           Dr buyer_fee_receivable          buyer_fee
#           Dr seller_fee_receivable         seller_fee
#           Cr escrow_held                       total_due_from_buyer
#   closed (recognize_fee_revenue, closed only, not refunded):
#           Dr buyer_fee_receivable          buyer_fee
#           Dr seller_fee_receivable         seller_fee
#           Cr platform_fee_revenue              buyer_fee + seller_fee
#   refunded: settle_escrow only (never recognize_fee_revenue), the exact
#           same entries as closing's first half, no fee is ever earned.
from collections.abc import Sequence

from django.db import transaction as db_transaction
from django.db.models import Sum

from apps.deals.models import Deal, DealEvent, DealTerms

from .models import LedgerAccount, LedgerEntry, LedgerTransaction

BUYER_FEE_RECEIVABLE_ACCOUNT = "buyer_fee_receivable"
SELLER_FEE_RECEIVABLE_ACCOUNT = "seller_fee_receivable"
PLATFORM_FEE_REVENUE_ACCOUNT = "platform_fee_revenue"
# Not posted to in v1, see the module docstring and CLAUDE.md section 18.
ESCROW_PARTNER_FEE_ACCOUNT = "escrow_partner_fee"


class LedgerError(Exception):
    """Raised when a set of entries does not sum to zero."""


def escrow_held_account_code(deal: Deal) -> str:
    return f"escrow_held:{deal.id}"


def seller_payable_account_code(deal: Deal) -> str:
    return f"seller_payable:{deal.id}"


def get_balance_cents(account_code: str) -> int:
    return (
        LedgerEntry.objects.filter(account__code=account_code).aggregate(total=Sum("amount_cents"))[
            "total"
        ]
        or 0
    )


def fee_revenue_recognized_for_deal(deal: Deal) -> bool:
    """Whether a platform_fee_revenue credit has been posted for this
    specific deal (used by guards.guard_closed to confirm revenue was
    actually recognized, not just that the escrow account is empty)."""
    return LedgerEntry.objects.filter(
        transaction__deal=deal, account__code=PLATFORM_FEE_REVENUE_ACCOUNT
    ).exists()


def post_transaction(
    *,
    deal: Deal,
    description: str,
    entries: Sequence[tuple[str, int]],
    deal_event: DealEvent | None = None,
) -> LedgerTransaction:
    """Posts a balanced transaction. entries is a list of
    (account_code, amount_cents) pairs, positive for a debit, negative for
    a credit, that must sum to exactly zero. Never call LedgerTransaction
    or LedgerEntry's managers directly, always go through this function."""
    total = sum(amount for _, amount in entries)
    if total != 0:
        raise LedgerError(f"Ledger entries must sum to zero, got {total} cents.")

    with db_transaction.atomic():
        txn = LedgerTransaction.objects.create(deal=deal, description=description, deal_event=deal_event)
        for account_code, amount_cents in entries:
            account, _ = LedgerAccount.objects.get_or_create(code=account_code)
            LedgerEntry.objects.create(transaction=txn, account=account, amount_cents=amount_cents)
    return txn


def post_funding(*, deal: Deal, terms: DealTerms) -> LedgerTransaction:
    """The buyer's payment lands in escrow. Called once a deal reaches
    'funded' (CLAUDE.md section 6.1)."""
    seller_net_cents = terms.price_cents - terms.seller_fee_cents
    return post_transaction(
        deal=deal,
        description="Buyer funded escrow",
        entries=[
            (escrow_held_account_code(deal), terms.total_due_from_buyer_cents),
            (seller_payable_account_code(deal), -seller_net_cents),
            (BUYER_FEE_RECEIVABLE_ACCOUNT, -terms.buyer_fee_cents),
            (SELLER_FEE_RECEIVABLE_ACCOUNT, -terms.seller_fee_cents),
        ],
    )


def settle_escrow(*, deal: Deal, terms: DealTerms, description: str) -> LedgerTransaction:
    """Clears escrow_held, seller_payable, and both fee-receivable
    accounts for this deal, the exact reverse of post_funding(). Used by
    both the close and the refund path, description says which: at close
    it means the seller got paid, at refund it means the liability to pay
    the seller was voided and the cash went back to the buyer instead. No
    fee is recognized here either way, recognize_fee_revenue() does that
    separately and only runs for an actual close."""
    seller_net_cents = terms.price_cents - terms.seller_fee_cents
    return post_transaction(
        deal=deal,
        description=description,
        entries=[
            (seller_payable_account_code(deal), seller_net_cents),
            (BUYER_FEE_RECEIVABLE_ACCOUNT, terms.buyer_fee_cents),
            (SELLER_FEE_RECEIVABLE_ACCOUNT, terms.seller_fee_cents),
            (escrow_held_account_code(deal), -terms.total_due_from_buyer_cents),
        ],
    )


def recognize_fee_revenue(*, deal: Deal, terms: DealTerms) -> LedgerTransaction:
    """Recognizes both fees as platform revenue. Only ever called when a
    deal actually closes (CLAUDE.md: fees are "collected only when the
    deal completes"), never for a refund. The offsetting debit stays on
    the receivable accounts, meaning they keep a real balance after this:
    revenue earned but not yet actually collected from the escrow
    partner, see the module docstring and CLAUDE.md section 18."""
    total_fee_cents = terms.buyer_fee_cents + terms.seller_fee_cents
    return post_transaction(
        deal=deal,
        description="Platform fee revenue recognized",
        entries=[
            (BUYER_FEE_RECEIVABLE_ACCOUNT, terms.buyer_fee_cents),
            (SELLER_FEE_RECEIVABLE_ACCOUNT, terms.seller_fee_cents),
            (PLATFORM_FEE_REVENUE_ACCOUNT, -total_fee_cents),
        ],
    )
