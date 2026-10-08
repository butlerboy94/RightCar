# Stores the provider's reference and result only, never an ID image or
# any other raw identity document (CLAUDE.md section 8).
from django.db import models

from apps.core.models import BaseModel
from apps.deals.models import DealParty


class VerificationStatus(models.TextChoices):
    PENDING = "pending", "Pending"
    APPROVED = "approved", "Approved"
    # The provider wants another try (a blurry photo, glare, a session
    # that timed out). The person can try again, up to
    # IDENTITY_MAX_ATTEMPTS (CLAUDE.md D19).
    RETRY = "retry", "Needs another try"
    # A hard decline. The deal is cancelled.
    REJECTED = "rejected", "Declined"


class VerificationRequest(BaseModel):
    party = models.ForeignKey(DealParty, on_delete=models.CASCADE, related_name="verification_requests")
    provider = models.CharField(max_length=32)
    provider_reference = models.CharField(max_length=255, blank=True)
    status = models.CharField(
        max_length=16, choices=VerificationStatus.choices, default=VerificationStatus.PENDING
    )
    resolved_at = models.DateTimeField(null=True, blank=True)

    def __str__(self) -> str:
        return f"{self.provider} verification for {self.party_id} ({self.status})"
