# Service-layer behavior that isn't already covered by the full happy
# path in test_transitions.py: terms versioning and role validation.
import pytest

from apps.deals import services
from apps.deals.models import DealRole
from apps.deals.tests.factories import SAMPLE_VIN, UserFactory

pytestmark = pytest.mark.django_db


def test_propose_terms_increments_version_per_deal():
    buyer = UserFactory()
    deal = services.create_deal(creator=buyer, role=DealRole.BUYER, vin=SAMPLE_VIN, asking_price_cents=100)

    first = services.propose_terms(deal=deal, price_cents=100)
    second = services.propose_terms(deal=deal, price_cents=150)

    assert first.version == 1
    assert second.version == 2


def test_propose_terms_reads_fees_from_settings_not_a_literal(settings):
    settings.BUYER_FEE_CENTS = 12_345
    settings.SELLER_FEE_CENTS = 6_789
    buyer = UserFactory()
    deal = services.create_deal(creator=buyer, role=DealRole.BUYER, vin=SAMPLE_VIN, asking_price_cents=100)

    terms = services.propose_terms(deal=deal, price_cents=100)

    assert terms.buyer_fee_cents == 12_345
    assert terms.seller_fee_cents == 6_789


def test_accept_terms_rejects_unknown_role():
    buyer = UserFactory()
    deal = services.create_deal(creator=buyer, role=DealRole.BUYER, vin=SAMPLE_VIN, asking_price_cents=100)
    terms = services.propose_terms(deal=deal, price_cents=100)

    with pytest.raises(ValueError):
        services.accept_terms(terms=terms, role="not-a-role")


def test_confirm_handoff_rejects_unknown_role():
    buyer = UserFactory()
    deal = services.create_deal(creator=buyer, role=DealRole.BUYER, vin=SAMPLE_VIN, asking_price_cents=100)

    with pytest.raises(ValueError):
        services.confirm_handoff(deal=deal, role="not-a-role")
