# Shared fixtures for the rules engine tests: the real Maryland rules
# (loaded from fixtures/maryland_v1.json, exactly what `make seed` loads)
# and a buyer's closed deal to build a checklist for.
import datetime
from typing import Any

import pytest
from django.core.management import call_command

from apps.deals.models import DealRole
from apps.deals.tests.builders import build_deal_at
from apps.mva_guide import engine
from apps.vehicles.models import Vehicle

# A date comfortably inside every loaded rule's effective range, before
# the notarized bill of sale repeal (2026-10-01).
TITLING_DATE = datetime.date(2026, 9, 28)
SALE_DATE = datetime.date(2026, 9, 24)

DEFAULT_ANSWERS = {
    "county": "montgomery",
    "has_md_insurance": "yes",
    "already_inspected": "yes",
    "plates": "new",
    "vehicle_weight": "3500_or_less",
    "fuel_type": "gas_or_hybrid",
    "active_duty_military": "no",
}


@pytest.fixture
def rules(db):
    call_command("loaddata", "maryland_v1", verbosity=0)
    return engine.active_ruleset("MD")


def make_facts(**overrides) -> engine.Facts:
    answers = {**DEFAULT_ANSWERS, **overrides.pop("answers", {})}
    values: dict[str, Any] = {
        "sale_date": SALE_DATE,
        "titling_date": TITLING_DATE,
        "price_cents": 2_500_000,
        "model_year": 2020,
        "answers": answers,
    }
    values.update(overrides)
    return engine.Facts(**values)


@pytest.fixture
def closed_deal(rules):
    """A closed deal (so its bill of sale exists) whose car decoded as a
    2020 model."""
    deal, _terms = build_deal_at("closed")
    # Verifying both parties already created this deal's Vehicle row
    # (apps.vehicles.services.request_vehicle_verification), set the
    # decoded model year on it.
    Vehicle.objects.update_or_create(
        deal=deal, defaults={"vin": deal.vin, "year": 2020, "make": "HONDA", "model": "Accord"}
    )
    return deal


@pytest.fixture
def buyer(closed_deal):
    return closed_deal.parties.get(role=DealRole.BUYER).user
