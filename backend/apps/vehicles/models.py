# VIN decode and title history results. One Vehicle and, once checked,
# one TitleCheck per deal in v1.
from django.db import models

from apps.core.models import BaseModel
from apps.deals.models import Deal


class Vehicle(BaseModel):
    deal = models.OneToOneField(Deal, on_delete=models.CASCADE, related_name="vehicle")
    vin = models.CharField(max_length=17)
    decoded_at = models.DateTimeField(null=True, blank=True)
    year = models.PositiveIntegerField(null=True, blank=True)
    make = models.CharField(max_length=64, blank=True)
    model = models.CharField(max_length=64, blank=True)
    # The full NHTSA vPIC response, kept for audit/debugging even though
    # we only surface a few fields today.
    raw_decode = models.JSONField(default=dict, blank=True)

    def __str__(self) -> str:
        return self.vin


class TitleCheck(BaseModel):
    vehicle = models.OneToOneField(Vehicle, on_delete=models.CASCADE, related_name="title_check")
    provider = models.CharField(max_length=32)
    passed = models.BooleanField()
    has_lien = models.BooleanField()
    maryland_title = models.BooleanField()
    raw_result = models.JSONField(default=dict, blank=True)

    def __str__(self) -> str:
        return f"{self.provider} check for {self.vehicle_id}"
