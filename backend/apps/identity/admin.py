# Read-only, same reasoning as apps/deals/admin.py: every row here only
# ever changes through services.py.
from django.contrib import admin

from .models import VerificationRequest


@admin.register(VerificationRequest)
class VerificationRequestAdmin(admin.ModelAdmin):
    list_display = ["created_at", "party", "provider", "status", "resolved_at"]
    list_filter = ["status", "provider"]
    readonly_fields = [field.name for field in VerificationRequest._meta.fields]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
