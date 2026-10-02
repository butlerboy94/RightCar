# Read-only deals, terms, and event log. Every field on Deal here is
# read-only: the admin form must never be a second, unguarded way to
# change a deal's facts (CLAUDE.md section 5.1, section 17 rule 5). The
# ops actions (cancel, expire, dispute, refund, notes) live on the ops
# queue in apps/ops/admin.py, where each one needs a note and its own
# permission.
from django.contrib import admin

from .models import Deal, DealEvent, DealParty, DealTerms


def _all_field_names(model) -> list[str]:
    return [field.name for field in model._meta.fields]


class DealPartyInline(admin.TabularInline):
    model = DealParty
    extra = 0
    can_delete = False
    readonly_fields = _all_field_names(DealParty)

    def has_add_permission(self, request, obj=None):
        return False


class DealEventInline(admin.TabularInline):
    model = DealEvent
    extra = 0
    can_delete = False
    readonly_fields = _all_field_names(DealEvent)
    ordering = ["created_at"]

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Deal)
class DealAdmin(admin.ModelAdmin):
    list_display = ["id", "vin", "state", "asking_price_cents", "created_by", "created_at"]
    list_filter = ["state"]
    search_fields = ["id", "vin"]
    readonly_fields = _all_field_names(Deal)
    inlines = [DealPartyInline, DealEventInline]

    def has_add_permission(self, request):
        # Deals are created through services.create_deal(), not the admin
        # form, there is no valid "blank" deal to create here.
        return False


@admin.register(DealTerms)
class DealTermsAdmin(admin.ModelAdmin):
    list_display = ["deal", "version", "price_cents", "accepted_by_buyer_at", "accepted_by_seller_at"]
    readonly_fields = _all_field_names(DealTerms)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(DealEvent)
class DealEventAdmin(admin.ModelAdmin):
    """Fully read-only: DealEvent rows are append-only (CLAUDE.md section
    17 rule 6), admin must not be a backdoor around that."""

    list_display = ["created_at", "deal", "event_type", "from_state", "to_state", "actor"]
    list_filter = ["event_type"]
    search_fields = ["deal__id", "deal__vin"]
    readonly_fields = _all_field_names(DealEvent)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
