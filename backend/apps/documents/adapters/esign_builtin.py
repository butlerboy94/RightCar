# RightCar's own e-signature implementation (CLAUDE.md section 4:
# "Built-in signing with audit trail"). Each party signed in the app by
# typing their name against a specific document fingerprint (see
# apps.documents.services.sign_document). This adapter re-renders the
# same template with those signatures filled in and appends a signature
# certificate page listing the full audit trail.
from collections.abc import Sequence

from django.utils import timezone

from apps.documents import render
from apps.documents.formatting import format_datetime
from apps.documents.models import Document, Signature

from .esign_base import ESignAdapter


class BuiltinESignAdapter(ESignAdapter):
    provider_name = "builtin"
    display_name = "RightCar built-in electronic signature"

    def produce_signed_pdf(self, *, document: Document, signatures: Sequence[Signature]) -> bytes:
        signature_rows = [
            {
                "role": sig.role,
                "role_display": sig.role.capitalize(),
                "typed_name": sig.typed_name,
                "signed_at_display": format_datetime(sig.signed_at),
                "ip_address": sig.ip_address,
                "user_agent": sig.user_agent,
                "document_sha256": sig.document_sha256,
                "consent_text": sig.consent_text,
            }
            for sig in signatures
        ]
        context = {
            **document.data,
            "document_version": document.version,
            # Keyed by role for the signature lines on the document itself.
            "signatures": {row["role"]: row for row in signature_rows},
            "audit": {
                "document_id": str(document.id),
                "content_sha256": document.content_sha256,
                "esign_provider_display": self.display_name,
                "completed_at_display": format_datetime(timezone.now()),
                "signatures": signature_rows,
            },
        }
        return render.render_pdf(document.template_name, context)
