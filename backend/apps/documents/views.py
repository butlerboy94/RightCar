# Serves a document PDF through a 15-minute signed link minted by
# storage.create_view_url() (CLAUDE.md section 8, D14). The link alone is
# not enough: the person opening it must be logged in as the user it was
# issued to, and must still have access to the deal. Otherwise they get
# a 403 and nothing about the document.
from django.http import HttpRequest, HttpResponse, HttpResponseForbidden, HttpResponseNotFound
from django.views.decorators.http import require_GET

from . import storage
from .models import Document


@require_GET
def view_document(request: HttpRequest, token: str) -> HttpResponse:
    try:
        link = storage.parse_view_token(token, user=request.user)
    except storage.InvalidViewLink as exc:
        return HttpResponseForbidden(str(exc))

    document = Document.objects.select_related("deal").filter(pk=link.document_id).first()
    # Checked again here, not only when the link was minted: access may
    # have been removed in the last 15 minutes.
    if document is None or not storage.user_can_view_deal_documents(request.user, document.deal):
        return HttpResponseForbidden("You don't have access to this document.")

    try:
        pdf_bytes = storage.read_document_pdf(document, link.variant)
    except FileNotFoundError:
        return HttpResponseNotFound("This document isn't available.")
    # DocumentIntegrityError and DecryptionError are deliberately not
    # caught: a document that fails its hash check must never be served,
    # and the resulting 500 reaches Sentry for ops to investigate.

    suffix = "-signed" if link.variant == storage.Variant.SIGNED else ""
    response = HttpResponse(pdf_bytes, content_type="application/pdf")
    response["Content-Disposition"] = (
        f'inline; filename="{document.kind}-v{document.version}{suffix}.pdf"'
    )
    # Private paperwork: no shared caches, no copies on disk, and the
    # token in the URL never leaks through a Referer header.
    response["Cache-Control"] = "private, no-store"
    response["Referrer-Policy"] = "no-referrer"
    response["X-Content-Type-Options"] = "nosniff"
    return response
