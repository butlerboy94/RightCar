# The handoff paperwork (CLAUDE.md section 6.3, "to documents_signed"):
# a bill of sale and an odometer disclosure per deal, each signed by
# both parties.
#
# Document is one rendered version of one kind of paperwork. Its
# content_sha256 is the fingerprint of the exact PDF both parties are
# shown and asked to sign. Signature is one party's signature on one
# Document version, and records the hash that party actually viewed, so
# nobody can end up bound to a version they never saw. If anything on
# the paperwork has to change (say the odometer was mistyped), a new
# Document version is generated and the old one is marked superseded,
# existing rows are never edited in place.
#
# Signature rows are append-only, like DealEvent (CLAUDE.md section 5.2),
# they are the legal audit trail for the e-signature.
from django.conf import settings
from django.db import models

from apps.core.encryption import EncryptedJSONField, EncryptedTextField
from apps.core.models import BaseModel
from apps.deals.models import Deal, DealParty


class DocumentKind(models.TextChoices):
    BILL_OF_SALE = "bill_of_sale", "Bill of sale"
    ODOMETER_DISCLOSURE = "odometer_disclosure", "Odometer disclosure"


# Every deal needs one fully signed copy of each of these before it can
# move to documents_signed (apps.deals.guards.guard_documents_signed).
REQUIRED_HANDOFF_DOCUMENTS: tuple[str, ...] = (
    DocumentKind.BILL_OF_SALE,
    DocumentKind.ODOMETER_DISCLOSURE,
)


class DocumentStatus(models.TextChoices):
    # Rendered and stored, waiting on one or both signatures.
    AWAITING_SIGNATURES = "awaiting_signatures", "Awaiting signatures"
    # Both parties signed, the signed PDF (with its audit page) is stored.
    SIGNED = "signed", "Signed"
    # Replaced by a newer version before it was fully signed. Kept, never
    # deleted, so the history of what was shown to whom stays intact.
    SUPERSEDED = "superseded", "Superseded"


class Document(BaseModel):
    deal = models.ForeignKey(Deal, on_delete=models.PROTECT, related_name="documents")
    kind = models.CharField(max_length=32, choices=DocumentKind.choices)
    version = models.PositiveIntegerField()
    status = models.CharField(
        max_length=24, choices=DocumentStatus.choices, default=DocumentStatus.AWAITING_SIGNATURES
    )
    # Which template produced this PDF, so an old document can always be
    # traced to the exact wording it was rendered with.
    template_name = models.CharField(max_length=128)

    # The structured field values the template was rendered from (names,
    # VIN, price, odometer, and so on). Encrypted because it holds
    # names (CLAUDE.md section 8). This is what the AI assistant will
    # explain in build step 8, never the PDF itself (CLAUDE.md D11).
    data = EncryptedJSONField()

    # The unsigned PDF both parties review and sign. Stored encrypted,
    # see storage.py. The hash is of the plain PDF bytes, before
    # encryption, so it identifies the document itself, not one
    # particular encryption of it.
    content_storage_key = models.CharField(max_length=255)
    content_sha256 = models.CharField(max_length=64)

    # The final PDF with both signatures and the audit certificate page,
    # set once both parties have signed (services.finalize_document).
    signed_storage_key = models.CharField(max_length=255, blank=True)
    signed_sha256 = models.CharField(max_length=64, blank=True)
    # Which e-signature adapter produced the signed PDF (CLAUDE.md D10).
    esign_provider = models.CharField(max_length=32, blank=True)
    signed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["deal", "kind", "version"], name="documents_unique_version_per_kind"
            ),
        ]
        ordering = ["deal", "kind", "-version"]

    def __str__(self) -> str:
        return f"{self.get_kind_display()} v{self.version} for {self.deal_id} ({self.status})"


class Signature(BaseModel):
    """One party's signature on one Document version. Append-only."""

    document = models.ForeignKey(Document, on_delete=models.PROTECT, related_name="signatures")
    party = models.ForeignKey(DealParty, on_delete=models.PROTECT, related_name="signatures")
    # Snapshot of the party's role at signing time, printed on the
    # signed PDF's signature block.
    role = models.CharField(max_length=16)
    signer = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="signatures"
    )
    # The name the signer typed as their signature. Encrypted, it's a
    # person's name (CLAUDE.md section 8).
    typed_name = EncryptedTextField()
    # The hash of the PDF this signer was shown. Always equal to
    # document.content_sha256, services.sign_document refuses anything
    # else, stored anyway so the audit record stands on its own.
    document_sha256 = models.CharField(max_length=64)
    # The exact consent statement the signer agreed to, stored verbatim
    # so later wording changes never rewrite what someone agreed to.
    consent_text = models.TextField()
    signed_at = models.DateTimeField()
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=512, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["document", "party"], name="documents_one_signature_per_party"),
        ]
        ordering = ["signed_at"]

    def save(self, *args, **kwargs):
        if self.pk and Signature.objects.filter(pk=self.pk).exists():
            raise NotImplementedError("Signature rows are append-only, they can never be updated.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise NotImplementedError("Signature rows are append-only, they can never be deleted.")

    def __str__(self) -> str:
        return f"{self.role} signature on {self.document_id}"
