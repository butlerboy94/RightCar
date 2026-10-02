# Read-only outbox/webhook browser for ops, plus two safe actions: retry
# a failed outbox message, and re-run a stored webhook that failed to
# process. Both are safe to repeat, every handler checks the current
# state before acting (tasks.py). Everything else about these rows only
# ever changes through outbox.py, webhooks/ingest.py, and tasks.py.
# docs/runbooks/failed-integration.md walks through using them.
from django.contrib import admin
from django.contrib.admin.models import CHANGE, LogEntry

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

    def has_retry_permission(self, request):
        return request.user.has_perm("integrations.retry_outboxmessage")

    @admin.action(description="Retry selected failed messages", permissions=["retry"])
    def retry_failed(self, request, queryset):
        from .tasks import sweep_outbox

        failed = list(queryset.filter(status=OutboxMessageStatus.FAILED))
        for message in failed:
            # Admin history, so who retried what is on record (CLAUDE.md
            # section 8: every admin action is logged).
            LogEntry.objects.log_actions(
                user_id=request.user.pk,
                queryset=[message],
                action_flag=CHANGE,
                change_message=f"Retried after: {message.last_error}",
                single_object=True,
            )
        count = OutboxMessage.objects.filter(pk__in=[m.pk for m in failed]).update(
            status=OutboxMessageStatus.PENDING, last_error=""
        )
        sweep_outbox.delay()
        self.message_user(request, f"Reset {count} message(s) to pending and triggered a sweep.")


class WebhookStatusFilter(admin.SimpleListFilter):
    title = "status"
    parameter_name = "status"

    def lookups(self, request, model_admin):
        return [("failed", "Failed to process"), ("waiting", "Not processed yet"), ("processed", "Processed")]

    def queryset(self, request, queryset):
        if self.value() == "failed":
            return queryset.filter(processed_at__isnull=True).exclude(processing_error="")
        if self.value() == "waiting":
            return queryset.filter(processed_at__isnull=True, processing_error="")
        if self.value() == "processed":
            return queryset.filter(processed_at__isnull=False)
        return queryset


@admin.register(InboundWebhook)
class InboundWebhookAdmin(admin.ModelAdmin):
    list_display = ["created_at", "provider", "event_id", "processed_at", "processing_error"]
    list_filter = [WebhookStatusFilter, "provider"]
    search_fields = ["event_id"]
    readonly_fields = _all_field_names(InboundWebhook)
    actions = ["reprocess"]

    def has_reprocess_permission(self, request):
        return request.user.has_perm("integrations.reprocess_inboundwebhook")

    @admin.action(description="Re-run selected webhooks that haven't been processed", permissions=["reprocess"])
    def reprocess(self, request, queryset):
        """Runs the stored webhook through its handler again, right now.
        Already processed ones are skipped. The handlers are idempotent,
        so this is safe even if one actually did take effect."""
        from .tasks import process_inbound_webhook

        done, still_failing = 0, 0
        for webhook in queryset.filter(processed_at__isnull=True):
            previous_error = webhook.processing_error
            process_inbound_webhook(str(webhook.id))
            webhook.refresh_from_db()
            LogEntry.objects.log_actions(
                user_id=request.user.pk,
                queryset=[webhook],
                action_flag=CHANGE,
                change_message=f"Re-ran after: {previous_error or 'not processed'}",
                single_object=True,
            )
            if webhook.processed_at:
                done += 1
            else:
                still_failing += 1
        self.message_user(request, f"Processed {done} webhook(s), {still_failing} still failing.")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
