from django.apps import AppConfig


class VehiclesConfig(AppConfig):
    """VIN decode (NHTSA vPIC, real from day one) and title history checks
    (mock until an NMVTIS-approved provider is chosen, see CLAUDE.md D10)."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.vehicles"
