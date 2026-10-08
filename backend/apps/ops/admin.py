# The ops screens (build step 9, docs/runbooks/): a queue of deals that
# need a person, each with its reasons and everything an investigation
# needs on one page, and the reconciliation issues.
#
# Nothing here edits a record. Every button collects a note on a
# confirmation page and calls apps/ops/actions.py, and each one is gated
# by its own permission (apps/ops/models.py, the "Ops" group). Django's
# admin history (LogEntry) records every action too, alongside the
# deal's own event log.
from django import forms
from django.contrib import admin, messages
from django.contrib.admin import helpers
from django.contrib.admin.models import CHANGE, LogEntry
from django.http import HttpResponseRedirect
from django.template.response import TemplateResponse
from django.urls import path, reverse
from django.utils import timezone
from django.utils.html import format_html, format_html_join

from apps.core.money import format_cents
from apps.deals.models import DealEvent
from apps.integrations.models import OutboxMessage
from apps.payments.models import EscrowTransaction, ReconciliationIssue
from apps.payments.reconciliation import reconcile

from . import actions, attention
from .models import OpsDeal

RUNBOOKS = "docs/runbooks/"


def _all_field_names(model) -> list[str]:
    return [field.name for field in model._meta.fields]


def _log(request, obj, message: str) -> None:
    """Admin history entry, the "History" link on the object's page."""
    LogEntry.objects.log_actions(
        user_id=request.user.pk,
        queryset=[obj],
        action_flag=CHANGE,
        change_message=message,
        single_object=True,
    )


class NoteForm(forms.Form):
    note = forms.CharField(
        widget=forms.Textarea(attrs={"rows": 4, "cols": 70}),
        help_text="Why you're doing this. It's saved on the deal's event log with your name.",
    )


def confirm_with_note(modeladmin, request, queryset, *, title: str, warning: str, run, single: bool = False):
    """Shared by every action that needs a note: shows the confirmation
    page first, then runs run(obj, note) on each selected row once the
    form comes back. Errors are shown per row and never stop the rest."""
    if single and queryset.count() != 1:
        modeladmin.message_user(request, "Select exactly one row for this action.", messages.ERROR)
        return None
    form = NoteForm(request.POST if "apply" in request.POST else None)
    if form.is_valid():
        note = form.cleaned_data["note"]
        for obj in queryset:
            try:
                run(obj, note)
            except actions.OpsActionError as exc:
                modeladmin.message_user(request, f"{obj}: {exc}", messages.ERROR)
            else:
                _log(request, obj, f"{title}: {note}")
                modeladmin.message_user(request, f"{obj}: done.", messages.SUCCESS)
        return None
    return TemplateResponse(
        request,
        "admin/ops/confirm_action.html",
        {
            **modeladmin.admin_site.each_context(request),
            "title": title,
            "warning": warning,
            "objects": queryset,
            "form": form,
            "action": request.POST["action"],
            "opts": modeladmin.model._meta,
            "action_checkbox_name": helpers.ACTION_CHECKBOX_NAME,
        },
    )


class NeedsAttentionFilter(admin.SimpleListFilter):
    title = "needs attention"
    parameter_name = "attention"

    def lookups(self, request, model_admin):
        return [("any", "Any reason"), *[(key, label) for key, label, _runbook in attention.QUEUES]]

    def queryset(self, request, queryset):
        if self.value() == "any":
            return queryset.filter(attention.needs_attention_filter())
        if self.value():
            return queryset.filter(attention.queue_filter(self.value()))
        return queryset


class ReadOnlyInline(admin.TabularInline):
    extra = 0
    can_delete = False
    show_change_link = True

    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False


class EventInline(ReadOnlyInline):
    verbose_name_plural = "Event log"
    model = DealEvent
    fields = readonly_fields = ("created_at", "event_type", "from_state", "to_state", "actor", "data")
    ordering = ["created_at"]
    show_change_link = False


class EscrowInline(ReadOnlyInline):
    verbose_name_plural = "Escrow requests"
    model = EscrowTransaction
    fields = readonly_fields = ("created_at", "kind", "status", "amount_cents", "provider_reference", "completed_at")


class OutboxInline(ReadOnlyInline):
    verbose_name_plural = "Outbox messages"
    model = OutboxMessage
    fields = readonly_fields = ("created_at", "kind", "status", "attempts", "last_error", "sent_at")


class IssueInline(ReadOnlyInline):
    verbose_name_plural = "Reconciliation issues"
    model = ReconciliationIssue
    fields = readonly_fields = ("created_at", "kind", "summary", "last_seen_at", "resolved_at", "resolution_note")


@admin.register(OpsDeal)
class OpsDealAdmin(admin.ModelAdmin):
    list_display = ["short_id", "vin", "state", "attention", "last_activity_at", "created_at"]
    list_filter = [NeedsAttentionFilter, "state"]
    search_fields = ["id", "vin"]
    readonly_fields = ["attention_detail", "runbooks", *_all_field_names(OpsDeal)]
    fieldsets = [
        ("Why it's here", {"fields": ["attention_detail", "runbooks"]}),
        ("Deal", {"fields": ["id", "state", "vin", "asking_price_cents", "created_by", "created_at", "updated_at"]}),
        (
            "Vehicle check",
            {"fields": ["vin_decoded_at", "title_check_passed", "has_lien", "maryland_title", "seller_name_matches_identity"]},
        ),
        (
            "Money and handoff",
            {
                "fields": [
                    "funded_amount_cents",
                    "odometer_reading_miles",
                    "odometer_status",
                    "buyer_confirmed_handoff_at",
                    "seller_confirmed_handoff_at",
                    "release_due_at",
                    "buyer_approved_release_at",
                    "auto_release_requested_at",
                    "escrow_release_confirmed",
                    "seller_confirmed_return_at",
                    "escrow_refund_confirmed",
                ]
            },
        ),
    ]
    inlines = [IssueInline, EscrowInline, OutboxInline, EventInline]
    actions = ["add_note", "open_dispute", "refund_buyer", "cancel_deal", "expire_deal"]

    def get_queryset(self, request):
        # Longest-untouched first. Set here, not as `ordering`, because
        # last_activity is an annotation, not a field.
        return attention.with_last_activity(super().get_queryset(request)).order_by("last_activity")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    # One check per action permission, see OpsDeal.Meta.permissions.
    def _has(self, request, codename: str) -> bool:
        return request.user.has_perm(f"ops.{codename}")

    def has_add_ops_note_permission(self, request):
        return self._has(request, "add_ops_note")

    def has_open_dispute_permission(self, request):
        return self._has(request, "open_dispute")

    def has_refund_buyer_permission(self, request):
        return self._has(request, "refund_buyer")

    def has_cancel_deal_permission(self, request):
        return self._has(request, "cancel_deal")

    def has_expire_deal_permission(self, request):
        return self._has(request, "expire_deal")

    @admin.display(description="Deal", ordering="id")
    def short_id(self, obj):
        return str(obj.id)[:8]

    @admin.display(description="Last activity", ordering="last_activity")
    def last_activity_at(self, obj):
        return obj.last_activity

    @admin.display(description="Needs attention because")
    def attention(self, obj):
        found = attention.reasons(obj)
        return "; ".join(found) if found else "-"

    @admin.display(description="Needs attention because")
    def attention_detail(self, obj):
        found = attention.reasons(obj)
        if not found:
            return "Nothing right now."
        return format_html("<ul>{}</ul>", format_html_join("", "<li>{}</li>", ((reason,) for reason in found)))

    @admin.display(description="Runbooks")
    def runbooks(self, obj):
        return format_html_join(
            ", ", "{} ({}{})", ((label, RUNBOOKS, runbook) for _key, label, runbook in attention.QUEUES)
        )

    @admin.action(description="Add a note", permissions=["add_ops_note"])
    def add_note(self, request, queryset):
        return confirm_with_note(
            self,
            request,
            queryset,
            title="Add a note",
            warning="The note goes on each selected deal's event log. Nothing else changes.",
            run=lambda deal, note: actions.add_note(deal=deal, actor=request.user, note=note),
        )

    @admin.action(description="Open a dispute (holds the money)", permissions=["open_dispute"])
    def open_dispute(self, request, queryset):
        return confirm_with_note(
            self,
            request,
            queryset,
            title="Open a dispute",
            warning=(
                "The money stays in escrow and the deal stops until ops settles it. Only possible after the "
                "buyer funded and before the money is released. See docs/runbooks/dispute.md."
            ),
            run=lambda deal, note: actions.open_dispute(deal=deal, actor=request.user, note=note),
            single=True,
        )

    @admin.action(description="Refund the buyer", permissions=["refund_buyer"])
    def refund_buyer(self, request, queryset):
        deal = queryset.first()
        terms = deal.terms_versions.first() if deal else None
        amount = format_cents(terms.total_due_from_buyer_cents) if terms else "the held amount"
        return confirm_with_note(
            self,
            request,
            queryset,
            title="Refund the buyer",
            warning=(
                f"Asks the escrow partner to return {amount} to the buyer. This can't be undone, and no fees are "
                "charged. The deal moves to refunded when escrow confirms. See docs/runbooks/dispute.md."
            ),
            run=lambda deal, note: actions.refund_buyer(deal=deal, actor=request.user, note=note),
            single=True,
        )

    @admin.action(description="Cancel (only before funding)", permissions=["cancel_deal"])
    def cancel_deal(self, request, queryset):
        return confirm_with_note(
            self,
            request,
            queryset,
            title="Cancel",
            warning="Ends each deal for good. No fees. Not possible once the buyer has funded escrow.",
            run=lambda deal, note: actions.cancel(deal=deal, actor=request.user, note=note),
        )

    @admin.action(description="Mark expired (only before funding)", permissions=["expire_deal"])
    def expire_deal(self, request, queryset):
        return confirm_with_note(
            self,
            request,
            queryset,
            title="Mark expired",
            warning="Ends each abandoned deal for good. No fees. Not possible once the buyer has funded escrow.",
            run=lambda deal, note: actions.expire(deal=deal, actor=request.user, note=note),
        )


class OpenIssueFilter(admin.SimpleListFilter):
    title = "status"
    parameter_name = "status"

    def lookups(self, request, model_admin):
        return [("open", "Open"), ("resolved", "Resolved")]

    def queryset(self, request, queryset):
        if self.value() == "open":
            return queryset.filter(resolved_at__isnull=True)
        if self.value() == "resolved":
            return queryset.filter(resolved_at__isnull=False)
        return queryset


@admin.register(ReconciliationIssue)
class ReconciliationIssueAdmin(admin.ModelAdmin):
    list_display = ["created_at", "kind", "deal_link", "summary", "last_seen_at", "resolved_at"]
    list_filter = [OpenIssueFilter, "kind"]
    search_fields = ["deal__id", "summary"]
    readonly_fields = [*_all_field_names(ReconciliationIssue), "deal_link"]
    actions = ["mark_resolved"]
    change_list_template = "admin/ops/reconciliationissue_change_list.html"

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def has_resolve_permission(self, request):
        return request.user.has_perm("payments.resolve_reconciliationissue")

    @admin.display(description="Deal")
    def deal_link(self, obj):
        if obj.deal_id is None:
            return "Whole ledger"
        url = reverse("admin:ops_opsdeal_change", args=[obj.deal_id])
        return format_html('<a href="{}">{}</a>', url, str(obj.deal_id)[:8])

    def get_urls(self):
        run = self.admin_site.admin_view(self.run_now)
        return [path("run/", run, name="payments_reconciliationissue_run"), *super().get_urls()]

    def changelist_view(self, request, extra_context=None):
        extra_context = {**(extra_context or {}), "can_run": self.has_resolve_permission(request)}
        return super().changelist_view(request, extra_context)

    def run_now(self, request):
        """The "Run reconciliation now" button. POST only, so a link
        preview or a reload can't trigger it."""
        changelist = reverse("admin:payments_reconciliationissue_changelist")
        if request.method != "POST" or not self.has_resolve_permission(request):
            return HttpResponseRedirect(changelist)
        found = reconcile()
        self.message_user(request, f"Reconciliation ran. {len(found)} issue(s) found.")
        return HttpResponseRedirect(f"{changelist}?status=open")

    @admin.action(description="Mark resolved", permissions=["resolve"])
    def mark_resolved(self, request, queryset):
        def resolve(issue, note):
            if issue.resolved_at is not None:
                raise actions.OpsActionError("already resolved.")
            issue.resolved_at = timezone.now()
            issue.resolved_by = request.user
            issue.resolution_note = note
            issue.save(update_fields=["resolved_at", "resolved_by", "resolution_note", "updated_at"])
            if issue.deal_id:
                actions.add_note(
                    deal=issue.deal, actor=request.user, note=f"Reconciliation issue resolved ({issue.kind}): {note}"
                )

        return confirm_with_note(
            self,
            request,
            queryset,
            title="Mark resolved",
            warning=(
                "Only once you know why the numbers differed and it's fixed. The note says what you found. "
                "See docs/runbooks/reconciliation.md."
            ),
            run=resolve,
        )

