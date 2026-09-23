# The full outbox -> (real NHTSA, network mocked) + mock title check ->
# apps.deals.services.verify_vehicle pipeline. Vehicle verification is
# synchronous (no webhook), see apps/vehicles/services.py's module
# docstring for why.
import pytest
import responses

from apps.deals.models import Deal
from apps.deals.states import DealState
from apps.deals.tests.factories import SAMPLE_VIN, UserFactory
from apps.integrations.tests.helpers import drain_outbox
from apps.vehicles.adapters.vin_nhtsa import NHTSA_DECODE_URL
from apps.vehicles.models import TitleCheck, Vehicle
from apps.vehicles.services import request_vehicle_verification

pytestmark = pytest.mark.django_db


def _mock_nhtsa_response():
    responses.add(
        responses.GET,
        NHTSA_DECODE_URL.format(vin=SAMPLE_VIN),
        json={"Results": [{"Make": "HONDA", "Model": "Accord", "ModelYear": "2003"}]},
        status=200,
    )


@responses.activate
def test_vehicle_verification_reaches_deal_verified():
    _mock_nhtsa_response()
    buyer = UserFactory()
    deal = Deal.objects.create(created_by=buyer, vin=SAMPLE_VIN, asking_price_cents=2_500_000)
    deal.state = DealState.PARTIES_VERIFIED
    deal.save(update_fields=["state"])

    request_vehicle_verification(deal=deal)
    drain_outbox()

    deal.refresh_from_db()
    assert deal.state == DealState.VEHICLE_VERIFIED

    vehicle = Vehicle.objects.get(deal=deal)
    assert vehicle.make == "HONDA"
    assert vehicle.year == 2003
    title_check = TitleCheck.objects.get(vehicle=vehicle)
    assert title_check.passed is True
    assert title_check.has_lien is False
