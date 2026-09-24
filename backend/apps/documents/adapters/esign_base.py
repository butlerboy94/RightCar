# One interface for "turn a fully signed document into the final signed
# PDF" (CLAUDE.md D10). v1 uses the built-in implementation
# (esign_builtin.py), signing happens inside RightCar and every signature
# is recorded as a Signature row with its audit data.
#
# A hosted provider (Dropbox Sign, DocuSign) would work differently: the
# signing ceremony happens on their side and a webhook reports
# completion. When one is added, this interface will grow methods for
# sending a document out and applying the completion webhook, the same
# outbox/webhook shape apps.payments uses for escrow. Nothing today
# depends on that, so it isn't designed ahead of time.
from abc import ABC, abstractmethod
from collections.abc import Sequence

from apps.documents.models import Document, Signature


class ESignAdapter(ABC):
    # Stored on Document.esign_provider so every signed PDF records how
    # it was signed.
    provider_name: str
    # Human-readable, printed on the signature certificate page.
    display_name: str

    @abstractmethod
    def produce_signed_pdf(self, *, document: Document, signatures: Sequence[Signature]) -> bytes:
        """Returns the final signed PDF for a document that every
        required party has signed."""
