# The user admin actually renders, list, change, and add pages. Admin
# bugs only show up when a page is rendered (docs/BUILD_LOG.md, steps 5
# and 6), and Django's stock UserAdmin assumes a username field this
# user model doesn't have.
import pytest
from django.test import Client

from apps.accounts.models import PasskeyCredential, TOTPDevice, User
from apps.deals.tests.factories import UserFactory

pytestmark = pytest.mark.django_db


@pytest.fixture
def staff_client():
    admin = User.objects.create_superuser(email="ops@example.com", password="pw-for-tests")
    client = Client()
    client.force_login(admin)
    return client


def test_user_admin_pages_render(staff_client):
    user = UserFactory()
    PasskeyCredential.objects.create(user=user, credential_id=b"c", public_key=b"k", name="Phone")
    TOTPDevice.objects.create(user=user, secret="SECRETVALUE", confirmed_at="2026-01-01T00:00:00Z")

    assert staff_client.get("/admin/accounts/user/").status_code == 200
    change = staff_client.get(f"/admin/accounts/user/{user.id}/change/")
    assert change.status_code == 200
    assert b"Phone" in change.content
    # The authenticator secret is never shown, not even to staff.
    assert b"SECRETVALUE" not in change.content
    assert staff_client.get("/admin/accounts/user/add/").status_code == 200


def test_createsuperuser_style_account_has_a_password():
    admin = User.objects.create_superuser(email="Ops2@Example.com", password="pw-for-tests")
    assert admin.email == "ops2@example.com"
    assert admin.is_staff and admin.is_superuser
    assert admin.check_password("pw-for-tests")
