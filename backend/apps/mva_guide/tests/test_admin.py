# Rules are maintained in Django Admin (CLAUDE.md section 10), so the
# admin pages have to render and must enforce the same guarantees as
# the model: no source, no rule, and no malformed condition.
import pytest

from apps.deals.tests.factories import UserFactory
from apps.mva_guide.models import FeeRule, Requirement

pytestmark = pytest.mark.django_db


@pytest.fixture
def staff_client(client):
    client.force_login(UserFactory(is_staff=True, is_superuser=True))
    return client


def test_rule_pages_render(staff_client, rules):
    fee = FeeRule.objects.get(code="excise_tax")
    requirement = Requirement.objects.get(code="emissions_veip")
    for url in (
        "/admin/mva_guide/feerule/",
        f"/admin/mva_guide/feerule/{fee.pk}/change/",
        "/admin/mva_guide/requirement/",
        f"/admin/mva_guide/requirement/{requirement.pk}/change/",
        "/admin/mva_guide/requirement/add/",
        "/admin/mva_guide/buyerchecklist/",
    ):
        assert staff_client.get(url).status_code == 200, url


def _requirement_form(rules, **overrides):
    data = {
        "ruleset": str(rules.pk),
        "code": "admin_test",
        "name": "Admin test",
        "order": "99",
        "step_title": "Admin test step",
        "explanation": "Explanation",
        "conditions": "{}",
        "fee_codes": "[]",
        "effective_from": "2026-09-24",
        "effective_date_basis": "titling_date",
        "source_url": "https://mva.maryland.gov/example",
        "source_title": "Example",
        "source_quote": "Example quote",
        "source_checked_on": "2026-09-24",
        "verification_status": "sourced",
    }
    data.update(overrides)
    return data


def test_admin_saves_a_valid_rule(staff_client, rules):
    response = staff_client.post("/admin/mva_guide/requirement/add/", _requirement_form(rules))
    assert response.status_code == 302
    assert Requirement.objects.filter(code="admin_test").exists()


def test_admin_refuses_a_malformed_condition(staff_client, rules):
    form = _requirement_form(rules, conditions='{"answer": "plates", "equals": "helicopter"}')
    response = staff_client.post("/admin/mva_guide/requirement/add/", form)
    assert response.status_code == 200  # form redisplayed with an error
    assert not Requirement.objects.filter(code="admin_test").exists()


def test_admin_refuses_a_rule_without_a_source(staff_client, rules):
    response = staff_client.post("/admin/mva_guide/requirement/add/", _requirement_form(rules, source_url=""))
    assert response.status_code == 200
    assert not Requirement.objects.filter(code="admin_test").exists()
