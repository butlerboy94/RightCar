# Admin for accounts. Ops can see who someone is and which sign-in methods
# they have, and can deactivate an account. Credentials themselves are
# read-only: a passkey's public key or an authenticator secret should
# never be edited by hand, only added or removed by the person.
from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as DjangoUserAdmin

from .models import PasskeyCredential, TOTPDevice, User


class PasskeyInline(admin.TabularInline):
    model = PasskeyCredential
    extra = 0
    fields = ("name", "created_at", "last_used_at", "sign_count")
    readonly_fields = ("name", "created_at", "last_used_at", "sign_count")

    def has_add_permission(self, request, obj=None):
        return False


class TOTPInline(admin.StackedInline):
    model = TOTPDevice
    extra = 0
    # Never show the secret, not even to staff.
    fields = ("confirmed_at", "created_at")
    readonly_fields = ("confirmed_at", "created_at")

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(User)
class UserAdmin(DjangoUserAdmin):
    """Django's UserAdmin assumes a username. This one is keyed on email,
    and full_name is encrypted, so it can be shown but not searched."""

    ordering = ["email"]
    list_display = ["email", "full_name", "is_staff", "is_active", "created_at"]
    list_filter = ["is_staff", "is_active", "groups"]
    search_fields = ["email"]
    readonly_fields = ["created_at", "updated_at", "last_login"]
    fieldsets = (
        (None, {"fields": ("email", "full_name", "password")}),
        ("Access", {"fields": ("is_active", "is_staff", "is_superuser", "groups", "user_permissions")}),
        ("Dates", {"fields": ("last_login", "created_at", "updated_at")}),
    )
    add_fieldsets = ((None, {"classes": ("wide",), "fields": ("email", "full_name", "password1", "password2")}),)
    inlines = [PasskeyInline, TOTPInline]
