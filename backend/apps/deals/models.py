# The heart of the app. Deal is the workflow itself, DealParty is one side
# of it (buyer or seller), DealTerms is a versioned, immutable snapshot of
# what both parties agreed to, and DealEvent is the append-only audit
# trail (CLAUDE.md section 5.2). No code outside transitions.py may ever
# set Deal.state directly (CLAUDE.md section 5.1, section 17 rule 5).
#
# Several fields below (vin_decoded_at, title_check_passed, and similar)
# are facts recorded on Deal by the subsystem that produced them
# (apps.vehicles for vehicle verification) so guards.py can check them
# cheaply. Two earlier placeholders are already gone, replaced by real
# checks in guards.py: ledger_balanced (build step 3, now checks
# apps.payments.ledger) and documents_fully_signed_at (build step 5, now
# checks apps.documents' Document and Signature rows).
from django.conf import settings
from django.db import models

from apps.core.models import BaseModel

from .states import DealState


class OdometerStatus(models.TextChoices):
    """The seller's statement about the odometer reading, printed on the
    odometer disclosure (apps.documents). See that template for the
    TODO(verify) on the exact required wording."""

    ACTUAL = "actual", "Actual mileage"
    EXCEEDS_MECHANICAL_LIMITS = "exceeds_mechanical_limits", "Exceeds mechanical limits"
    NOT_ACTUAL = "not_actual", "Not actual mileage"


class DealRole(models.TextChoices):
    BUYER = "buyer", "Buyer"
    SELLER = "seller", "Seller"


class Deal(BaseModel):
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="deals_created"
    )
    state = models.CharField(
        max_length=32, choices=DealState.choices, default=DealState.CREATED, db_index=True
    )

    # --- Vehicle and price, set at creation (CLAUDE.md section 6.3: "to
    # invited" guard needs a valid VIN and a price above zero) ---
    vin = models.CharField(max_length=17, blank=True)
    asking_price_cents = models.BigIntegerField(default=0)

    # --- Vehicle verification facts. Real VIN decode and title check
    # integration lands in build step 4 (apps.vehicles adapters) ---
    vin_decoded_at = models.DateTimeField(null=True, blank=True)
    title_check_passed = models.BooleanField(default=False)
    has_lien = models.BooleanField(default=False)
    maryland_title = models.BooleanField(default=False)
    seller_name_matches_identity = models.BooleanField(default=False)

    # --- Funding. Real escrow adapter integration lands in build step 4 ---
    funded_amount_cents = models.BigIntegerField(null=True, blank=True)

    # --- Handoff. The paperwork itself (and its signatures) lives in
    # apps.documents, generated from these values ---
    odometer_reading_miles = models.PositiveIntegerField(null=True, blank=True)
    odometer_status = models.CharField(
        max_length=32, choices=OdometerStatus.choices, default=OdometerStatus.ACTUAL
    )
    buyer_confirmed_handoff_at = models.DateTimeField(null=True, blank=True)
    seller_confirmed_handoff_at = models.DateTimeField(null=True, blank=True)

    # --- Release. Step-up auth enforcement lands with apps.accounts's
    # step_up.py (a later build step) ---
    buyer_approved_release_at = models.DateTimeField(null=True, blank=True)
    escrow_release_confirmed = models.BooleanField(default=False)
    # The inspection window (CLAUDE.md D18). Set when both confirm the
    # handoff, from the hours locked into the agreed terms. If the buyer
    # neither releases nor reports a problem by then, apps/deals/tasks.py
    # asks escrow to release, and records when here.
    release_due_at = models.DateTimeField(null=True, blank=True)
    auto_release_requested_at = models.DateTimeField(null=True, blank=True)

    # --- Refund ---
    escrow_refund_confirmed = models.BooleanField(default=False)
    # After a problem reported once the car changed hands, the buyer is
    # refunded only when the seller confirms the car, keys, and title are
    # back with them (D18), so nobody ends up with both the car and the money.
    seller_confirmed_return_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]

    @property
    def handed_over(self) -> bool:
        """Both people confirmed the car and keys changed hands."""
        return self.buyer_confirmed_handoff_at is not None and self.seller_confirmed_handoff_at is not None

    def __str__(self) -> str:
        return f"Deal {self.id} ({self.state})"


class DealParty(BaseModel):
    deal = models.ForeignKey(Deal, on_delete=models.CASCADE, related_name="parties")
    role = models.CharField(max_length=16, choices=DealRole.choices)
    # Null until the invited person has an account. Set immediately for
    # the party who created the deal.
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="deal_parties",
        null=True,
        blank=True,
    )
    invited_contact = models.CharField(max_length=255, blank=True)
    # Real identity verification integration lands in build step 4
    # (apps.identity adapters).
    identity_verified_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["deal", "role"], name="deals_one_party_per_role"),
        ]

    def __str__(self) -> str:
        return f"{self.get_role_display()} on {self.deal_id}"


class DealTerms(BaseModel):
    deal = models.ForeignKey(Deal, on_delete=models.CASCADE, related_name="terms_versions")
    version = models.PositiveIntegerField()
    price_cents = models.BigIntegerField()
    # Locked in at proposal time from settings (CLAUDE.md section 7 rule
    # 5), read through apps.payments.fees, never hardcoded here.
    buyer_fee_cents = models.BigIntegerField()
    seller_fee_cents = models.BigIntegerField()
    handoff_details = models.TextField(blank=True)
    # Locked in at proposal time from settings, like the fees, so both
    # people agree to the window that will actually apply (D18).
    inspection_window_hours = models.PositiveIntegerField()
    accepted_by_buyer_at = models.DateTimeField(null=True, blank=True)
    accepted_by_seller_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["deal", "version"], name="deals_terms_unique_version_per_deal"
            ),
        ]
        ordering = ["-version"]

    @property
    def total_due_from_buyer_cents(self) -> int:
        """What funding must match exactly (CLAUDE.md section 7 rule 6):
        the price plus the buyer's own fee, the seller's fee comes out of
        their proceeds at release instead."""
        return self.price_cents + self.buyer_fee_cents

    @property
    def seller_proceeds_cents(self) -> int:
        """What the seller receives at release: the price minus their fee
        (the same amount apps.payments.ledger pays out). Computed here so
        the frontend never does math on money (CLAUDE.md section 11)."""
        return self.price_cents - self.seller_fee_cents

    def __str__(self) -> str:
        return f"Terms v{self.version} for {self.deal_id}"


class DealEvent(BaseModel):
    """Append-only audit trail. Never updated or deleted, not even in
    admin (CLAUDE.md section 5.2, section 17 rule 6), enforced below."""

    deal = models.ForeignKey(Deal, on_delete=models.CASCADE, related_name="events")
    event_type = models.CharField(max_length=64)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name="deal_events",
        null=True,
        blank=True,
    )
    from_state = models.CharField(max_length=32, blank=True)
    to_state = models.CharField(max_length=32, blank=True)
    # Snapshot of whatever data is relevant to this event, e.g. a funded
    # amount or a dispute reason.
    data = models.JSONField(default=dict, blank=True)
    # For the consent log (CLAUDE.md section 8): terms of service,
    # identity check, e-signature, and data sharing consent all become a
    # DealEvent with a timestamp and IP address.
    ip_address = models.GenericIPAddressField(null=True, blank=True)

    class Meta:
        ordering = ["created_at"]

    def save(self, *args, **kwargs):
        if self.pk and DealEvent.objects.filter(pk=self.pk).exists():
            raise NotImplementedError("DealEvent rows are append-only, they can never be updated.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise NotImplementedError("DealEvent rows are append-only, they can never be deleted.")

    def __str__(self) -> str:
        return f"{self.event_type} on {self.deal_id} ({self.from_state} -> {self.to_state})"
