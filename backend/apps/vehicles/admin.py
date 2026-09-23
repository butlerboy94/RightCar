from django.contrib import admin

from .models import TitleCheck, Vehicle


class TitleCheckInline(admin.StackedInline):
    model = TitleCheck
    extra = 0
    can_delete = False
    readonly_fields = [field.name for field in TitleCheck._meta.fields]

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Vehicle)
class VehicleAdmin(admin.ModelAdmin):
    list_display = ["vin", "deal", "year", "make", "model", "decoded_at"]
    search_fields = ["vin"]
    readonly_fields = [field.name for field in Vehicle._meta.fields]
    inlines = [TitleCheckInline]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
