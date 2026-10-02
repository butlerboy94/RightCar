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
from django.conf import settings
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


class EscrowTransactionKind(models.TextChoices):
    FUNDING = "funding", "Funding"
    RELEASE = "release", "Release"
    REFUND = "refund", "Refund"


class EscrowTransactionStatus(models.TextChoices):
    PENDING = "pending", "Pending"
    COMPLETED = "completed", "Completed"


class EscrowTransaction(BaseModel):
    """One record per outbound request to the escrow adapter (create a
    funding transaction, release, or refund), CLAUDE.md's repo map calls
    this out separately from the ledger, this is the API-level record
    (provider reference, status), the ledger is the accounting record.
    Deferred out of build step 3 since it needed the adapter this build
    step adds, see docs/BUILD_LOG.md."""

    deal = models.ForeignKey(Deal, on_delete=models.PROTECT, related_name="escrow_transactions")
    kind = models.CharField(max_length=16, choices=EscrowTransactionKind.choices)
    status = models.CharField(
        max_length=16, choices=EscrowTransactionStatus.choices, default=EscrowTransactionStatus.PENDING
    )
    # Only meaningful for a funding transaction, what the buyer needs to
    # pay in total (price + buyer fee).
    amount_cents = models.BigIntegerField(null=True, blank=True)
    provider = models.CharField(max_length=32, blank=True)
    provider_reference = models.CharField(max_length=255, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    def __str__(self) -> str:
        return f"{self.kind} for {self.deal_id} ({self.status})"


class ReconciliationIssueKind(models.TextChoices):
    LEDGER_UNBALANCED = "ledger_unbalanced", "The ledger as a whole doesn't sum to zero"
    ESCROW_BALANCE_MISMATCH = "escrow_balance_mismatch", "Escrow balance doesn't match the deal's state"
    ESCROW_CONFIRMATION_OVERDUE = "escrow_confirmation_overdue", "Escrow hasn't confirmed a request"
    ESCROW_CONFIRMED_NOT_APPLIED = "escrow_confirmed_not_applied", "Escrow confirmed, but the deal didn't move"


class ReconciliationIssue(BaseModel):
    """Something reconciliation.py found that doesn't add up, for ops to
    look into (CLAUDE.md section 7 rule 7, docs/runbooks/reconciliation.md).
    One open issue per deal and kind: finding it again on the next run
    updates last_seen_at instead of adding a duplicate. Only a person
    closes an issue, with a note, even if the next run no longer finds
    it, because a money difference that fixed itself still needs
    someone to know why."""

    deal = models.ForeignKey(
        Deal, on_delete=models.PROTECT, related_name="reconciliation_issues", null=True, blank=True
    )
    kind = models.CharField(max_length=40, choices=ReconciliationIssueKind.choices)
    # Plain words for ops, and the numbers behind them (cents, ids).
    summary = models.TextField()
    details = models.JSONField(default=dict, blank=True)
    last_seen_at = models.DateTimeField()
    resolved_at = models.DateTimeField(null=True, blank=True)
    resolved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, related_name="+", null=True, blank=True
    )
    resolution_note = models.TextField(blank=True)

    class Meta:
        ordering = ["-created_at"]
        permissions = [("resolve_reconciliationissue", "Can mark a reconciliation issue resolved")]

    def __str__(self) -> str:
        return f"{self.get_kind_display()} ({'resolved' if self.resolved_at else 'open'})"
