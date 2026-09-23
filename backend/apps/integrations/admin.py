# Read-only outbox/webhook browser for ops, plus one safe action: retry
# a failed outbox message. Everything else about these rows only ever
# changes through outbox.py, webhooks/ingest.py, and tasks.py.
from django.contrib import admin

from .models import InboundWebhook, OutboxMessage, OutboxMessageStatus


def _all_field_names(model) -> list[str]:
    return [field.name for field in model._meta.fields]


@admin.register(OutboxMessage)
class OutboxMessageAdmin(admin.ModelAdmin):
    list_display = ["created_at", "kind", "status", "attempts", "deal"]
    list_filter = ["status", "kind"]
    readonly_fields = _all_field_names(OutboxMessage)
    actions = ["retry_failed"]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    @admin.action(description="Retry selected failed messages")
    def retry_failed(self, request, queryset):
        from .tasks import sweep_outbox

        count = queryset.filter(status=OutboxMessageStatus.FAILED).update(
            status=OutboxMessageStatus.PENDING, last_error=""
        )
        sweep_outbox.delay()
        self.message_user(request, f"Reset {count} message(s) to pending and triggered a sweep.")


@admin.register(InboundWebhook)
class InboundWebhookAdmin(admin.ModelAdmin):
    list_display = ["created_at", "provider", "event_id", "processed_at"]
    list_filter = ["provider"]
    search_fields = ["event_id"]
    readonly_fields = _all_field_names(InboundWebhook)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
