# The double-entry ledger (CLAUDE.md section 7 rule 3 and section 5.6).
# LedgerAccount is just a named bucket (a deal-scoped one like
# "escrow_held:{deal_id}", or a global one like "platform_fee_revenue").
# LedgerTransaction groups two or more LedgerEntry rows that must sum to
# zero, that invariant is enforced by ledger.py::post_transaction(), the
# only function allowed to create these, never by a row-level DB
# constraint (a balance is a property of a set of rows, not one row).
#
# Sign convention: a LedgerEntry's amount_cents is positive for a debit,
# negative for a credit. An account's balance is the sum of its entries.
from django.db import models

from apps.core.models import BaseModel
from apps.deals.models import Deal, DealEvent


class LedgerAccount(BaseModel):
    # e.g. "escrow_held:<deal-id>" (per deal) or "platform_fee_revenue"
    # (global). See apps/payments/ledger.py for the account codes used in
    # v1 (CLAUDE.md section 7 rule 4).
    code = models.CharField(max_length=128, unique=True)
    description = models.CharField(max_length=255, blank=True)

    def __str__(self) -> str:
        return self.code


class LedgerTransaction(BaseModel):
    deal = models.ForeignKey(Deal, on_delete=models.PROTECT, related_name="ledger_transactions")
    description = models.CharField(max_length=255)
    # Optional traceability back to the DealEvent that caused this
    # posting, for ops debugging a stuck or disputed deal.
    deal_event = models.ForeignKey(
        DealEvent,
        on_delete=models.SET_NULL,
        related_name="ledger_transactions",
        null=True,
        blank=True,
    )

    class Meta:
        ordering = ["created_at"]

    def __str__(self) -> str:
        return f"{self.description} ({self.deal_id})"


class LedgerEntry(BaseModel):
    transaction = models.ForeignKey(LedgerTransaction, on_delete=models.PROTECT, related_name="entries")
    account = models.ForeignKey(LedgerAccount, on_delete=models.PROTECT, related_name="entries")
    # Positive = debit, negative = credit. See the module docstring.
    amount_cents = models.BigIntegerField()

    def __str__(self) -> str:
        return f"{self.account_id}: {self.amount_cents}"
