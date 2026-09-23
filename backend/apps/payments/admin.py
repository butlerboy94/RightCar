# Read-only ledger browser for ops. Every row here comes from
# ledger.post_transaction(), never from the admin form, CLAUDE.md section
# 5.1's "no view, task, admin action, or script may set state directly"
# applies just as much to money as it does to deal.state.
from django.contrib import admin

from .models import EscrowTransaction, LedgerAccount, LedgerEntry, LedgerTransaction


def _all_field_names(model) -> list[str]:
    return [field.name for field in model._meta.fields]


class LedgerEntryInline(admin.TabularInline):
    model = LedgerEntry
    extra = 0
    can_delete = False
    readonly_fields = _all_field_names(LedgerEntry)

    def has_add_permission(self, request, obj=None):
        return False


class ReadOnlyAdmin(admin.ModelAdmin):
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(LedgerAccount)
class LedgerAccountAdmin(ReadOnlyAdmin):
    list_display = ["code", "description"]
    search_fields = ["code"]
    readonly_fields = _all_field_names(LedgerAccount)


@admin.register(LedgerTransaction)
class LedgerTransactionAdmin(ReadOnlyAdmin):
    list_display = ["created_at", "deal", "description"]
    search_fields = ["deal__id", "deal__vin", "description"]
    readonly_fields = _all_field_names(LedgerTransaction)
    inlines = [LedgerEntryInline]


@admin.register(EscrowTransaction)
class EscrowTransactionAdmin(ReadOnlyAdmin):
    list_display = ["created_at", "deal", "kind", "status", "amount_cents", "provider_reference"]
    list_filter = ["kind", "status"]
    search_fields = ["deal__id", "deal__vin", "provider_reference"]
    readonly_fields = _all_field_names(EscrowTransaction)
