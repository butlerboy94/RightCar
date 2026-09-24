# HTML template plus data to PDF, via WeasyPrint (CLAUDE.md section 4).
# Templates live in templates/documents/ and are plain Django templates,
# so a document's wording can be previewed in a browser and changed
# without touching Python.
#
# WeasyPrint needs OS-level C libraries (Pango, Cairo, GDK-Pixbuf) that
# backend/Dockerfile installs. It is imported inside render_pdf(), not at
# module level, so importing this module (and so apps.documents) never
# fails on a machine without those libraries, only actually rendering
# does. Run anything that renders inside the Docker image.
from django.template.loader import render_to_string

# One template per DocumentKind. Changing a template's wording for new
# documents means adding a new file (bill_of_sale_v2.html) and pointing
# this map at it, never editing the old file: Document.template_name
# must keep pointing at the exact wording an existing document was
# rendered with.
TEMPLATES: dict[str, str] = {
    "bill_of_sale": "documents/bill_of_sale.html",
    "odometer_disclosure": "documents/odometer_disclosure.html",
}


def render_html(template_name: str, context: dict) -> str:
    """Renders a document template to an HTML string. Split out from
    render_pdf() so tests (and a future preview endpoint) can check the
    wording without paying for a full PDF render."""
    return render_to_string(template_name, context)


def render_pdf(template_name: str, context: dict) -> bytes:
    """Renders a document template to PDF bytes. The context is the
    Document's structured data, plus, for the signed copy, the
    signatures and audit details (see services.finalize_document)."""
    from weasyprint import HTML  # see the module comment for why this is local

    html = render_html(template_name, context)
    pdf = HTML(string=html).write_pdf()
    assert pdf is not None, "write_pdf() with no target always returns bytes"
    return pdf
