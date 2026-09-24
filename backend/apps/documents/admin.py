# Read-only view of every deal's paperwork for ops. Nothing here can add,
# edit, or delete a Document or Signature: documents are immutable
# versions and signatures are the legal audit trail (append-only, like
# DealEvent). A fresh 15-minute view link for the logged-in staff member
# is shown on each document's page, minted per page load after the same
# permission check every other link goes through (storage.py).
from contextvars import ContextVar

from django.contrib import admin
from django.utils.html import format_html

from . import storage
from .models import Document, Signature

_current_request: ContextVar = ContextVar("documents_admin_request", default=None)


def _all_field_names(model) -> list[str]:
    return [field.name for field in model._meta.fields]


class SignatureInline(admin.TabularInline):
    model = Signature
    extra = 0
    can_delete = False
    readonly_fields = _all_field_names(Signature)

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Document)
class DocumentAdmin(admin.ModelAdmin):
    list_display = ["id", "deal", "kind", "version", "status", "created_at"]
    list_filter = ["kind", "status"]
    search_fields = ["id", "deal__id"]
    readonly_fields = [*_all_field_names(Document), "view_links"]
    inlines = [SignatureInline]

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def change_view(self, request, object_id, form_url="", extra_context=None):
        # A readonly field method only receives the object, not the
        # request, but view links are minted for the logged-in user. The
        # request is handed over through a ContextVar, which is scoped to
        # this thread (or async task). Storing it on self would leak
        # across requests, ModelAdmin instances are shared.
        token = _current_request.set(request)
        try:
            response = super().change_view(request, object_id, form_url, extra_context)
            # change_view returns a lazy TemplateResponse that would
            # otherwise render after the finally block below has already
            # cleared the request. Render it now, while it's still set.
            if hasattr(response, "render"):
                response.render()
            return response
        finally:
            _current_request.reset(token)

    @admin.display(description="View (links expire in 15 minutes)")
    def view_links(self, obj: Document) -> str:
        request = _current_request.get()
        if request is None:
            return "-"
        return _view_links_html(obj, request.user)


def _view_links_html(document: Document, user) -> str:
    if document.pk is None:
        return "-"
    unsigned = storage.create_view_url(document=document, user=user)
    if not document.signed_storage_key:
        return format_html('<a href="{}" target="_blank" rel="noreferrer">Unsigned PDF</a>', unsigned)
    signed = storage.create_view_url(document=document, user=user, variant=storage.Variant.SIGNED)
    return format_html(
        '<a href="{}" target="_blank" rel="noreferrer">Unsigned PDF</a> | '
        '<a href="{}" target="_blank" rel="noreferrer">Signed PDF</a>',
        unsigned,
        signed,
    )
