# Decodes the VIN and runs the title check for a deal, then hands the
# result to apps.deals.services.verify_vehicle(). Unlike identity and
# escrow, this is entirely synchronous within one outbox handler, no
# webhook needed, both the real NHTSA call and the mock title check
# resolve immediately (see adapters/vin_nhtsa.py's module docstring).
from django.conf import settings
from django.utils import timezone

from apps.deals.models import Deal
from apps.integrations.models import OutboxMessage
from apps.integrations.outbox import enqueue

from .adapters import get_title_check_adapter, get_vin_decode_adapter
from .models import TitleCheck, Vehicle


def request_vehicle_verification(*, deal: Deal) -> Vehicle:
    """Kicks off VIN decode and the title check for a deal. Called once
    both parties are identity-verified."""
    vehicle, _created = Vehicle.objects.get_or_create(deal=deal, defaults={"vin": deal.vin})
    enqueue(deal=deal, kind="vehicles.verify", payload={"vehicle_id": str(vehicle.id)})
    return vehicle


def handle_outbox_verify_vehicle(message: OutboxMessage) -> None:
    """OutboxMessage handler: decodes the VIN, runs the title check, and
    attempts to move the deal to vehicle_verified."""
    vehicle = Vehicle.objects.select_related("deal").get(pk=message.payload["vehicle_id"])

    decoded = get_vin_decode_adapter().decode(vehicle.vin)
    vehicle.year = decoded["year"]
    vehicle.make = decoded["make"]
    vehicle.model = decoded["model"]
    vehicle.raw_decode = decoded["raw"]
    vehicle.decoded_at = timezone.now()
    vehicle.save(update_fields=["year", "make", "model", "raw_decode", "decoded_at", "updated_at"])

    title_result = get_title_check_adapter().check(vehicle.vin)
    TitleCheck.objects.update_or_create(
        vehicle=vehicle,
        defaults={
            "provider": settings.TITLE_ADAPTER,
            "passed": title_result["passed"],
            "has_lien": title_result["has_lien"],
            "maryland_title": title_result["maryland_title"],
            "raw_result": title_result,
        },
    )

    # Local import: apps.deals.services imports apps.payments and
    # apps.vehicles (this module) back, a module-level import here would
    # be circular.
    from apps.deals import services as deal_services

    deal_services.verify_vehicle(
        deal=vehicle.deal,
        title_check_passed=title_result["passed"],
        has_lien=title_result["has_lien"],
        maryland_title=title_result["maryland_title"],
        seller_name_matches_identity=title_result["seller_name_matches_identity"],
    )
