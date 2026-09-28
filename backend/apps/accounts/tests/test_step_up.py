# Step-up for money actions (CLAUDE.md section 8): valid for 5 minutes,
# only for the one deal it was done for, and only for a party to that
# deal.
from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import patch

import pyotp
import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts import passkeys, step_up
from apps.accounts.models import PasskeyCredential, TOTPDevice
from apps.accounts.tests.test_auth_api import _assertion
from apps.deals.tests.builders import start_deal
from apps.deals.tests.factories import UserFactory

pytestmark = pytest.mark.django_db


def _client_for(user):
    client = APIClient()
    client.force_login(user)
    return client


def _with_authenticator(user) -> pyotp.TOTP:
    secret = pyotp.random_base32()
    TOTPDevice.objects.create(user=user, secret=secret, confirmed_at=timezone.now())
    return pyotp.TOTP(secret)


def test_step_up_with_an_authenticator_code():
    deal = start_deal()
    buyer = deal.created_by
    totp = _with_authenticator(buyer)
    client = _client_for(buyer)

    options = client.post("/api/auth/step-up/options/", {"deal_id": str(deal.id)}, format="json").json()
    assert options == {"methods": ["authenticator"], "passkey_options": None}

    response = client.post(
        "/api/auth/step-up/verify/", {"deal_id": str(deal.id), "code": totp.now()}, format="json"
    )
    assert response.status_code == 200
    assert step_up.has_recent_step_up(session=client.session, deal_id=deal.id)


def test_step_up_with_a_passkey():
    deal = start_deal()
    buyer = deal.created_by
    PasskeyCredential.objects.create(user=buyer, credential_id=b"cred", public_key=b"pk")
    client = _client_for(buyer)

    options = client.post("/api/auth/step-up/options/", {"deal_id": str(deal.id)}, format="json").json()
    assert options["methods"] == ["passkey"]
    # Only this person's own passkeys may answer.
    assert len(options["passkey_options"]["allowCredentials"]) == 1

    with patch.object(passkeys, "verify_authentication_response", return_value=SimpleNamespace(new_sign_count=1)):
        response = client.post(
            "/api/auth/step-up/verify/",
            {"deal_id": str(deal.id), "credential": _assertion(b"cred")},
            format="json",
        )
    assert response.status_code == 200
    assert step_up.has_recent_step_up(session=client.session, deal_id=deal.id)


def test_someone_elses_passkey_does_not_step_up():
    deal = start_deal()
    buyer = deal.created_by
    PasskeyCredential.objects.create(user=buyer, credential_id=b"mine", public_key=b"pk")
    PasskeyCredential.objects.create(user=UserFactory(), credential_id=b"theirs", public_key=b"pk")
    client = _client_for(buyer)
    client.post("/api/auth/step-up/options/", {"deal_id": str(deal.id)}, format="json")

    with patch.object(passkeys, "verify_authentication_response", return_value=SimpleNamespace(new_sign_count=1)):
        response = client.post(
            "/api/auth/step-up/verify/",
            {"deal_id": str(deal.id), "credential": _assertion(b"theirs")},
            format="json",
        )
    assert response.status_code == 400
    assert not step_up.has_recent_step_up(session=client.session, deal_id=deal.id)


def test_step_up_is_only_for_parties_to_the_deal():
    deal = start_deal()
    stranger = UserFactory()
    totp = _with_authenticator(stranger)
    client = _client_for(stranger)
    assert client.post("/api/auth/step-up/options/", {"deal_id": str(deal.id)}, format="json").status_code == 404
    response = client.post(
        "/api/auth/step-up/verify/", {"deal_id": str(deal.id), "code": totp.now()}, format="json"
    )
    assert response.status_code == 404


def test_wrong_code_does_not_step_up():
    deal = start_deal()
    _with_authenticator(deal.created_by)
    client = _client_for(deal.created_by)
    response = client.post("/api/auth/step-up/verify/", {"deal_id": str(deal.id), "code": "000000"}, format="json")
    assert response.status_code == 400
    assert not step_up.has_recent_step_up(session=client.session, deal_id=deal.id)


def test_step_up_needs_exactly_one_method():
    deal = start_deal()
    client = _client_for(deal.created_by)
    response = client.post("/api/auth/step-up/verify/", {"deal_id": str(deal.id)}, format="json")
    assert response.status_code == 400


# --- The session record itself ---


def test_step_up_is_per_deal():
    session: dict = {}
    step_up.record_step_up(session=session, deal_id="deal-a")
    assert step_up.has_recent_step_up(session=session, deal_id="deal-a")
    assert not step_up.has_recent_step_up(session=session, deal_id="deal-b")
    with pytest.raises(step_up.StepUpRequired):
        step_up.require_step_up(session=session, deal_id="deal-b")


def test_step_up_expires_after_five_minutes():
    session = {"step_up_by_deal": {"deal-a": (timezone.now() - timedelta(minutes=5, seconds=1)).isoformat()}}
    assert not step_up.has_recent_step_up(session=session, deal_id="deal-a")
    session = {"step_up_by_deal": {"deal-a": (timezone.now() - timedelta(minutes=4, seconds=59)).isoformat()}}
    assert step_up.has_recent_step_up(session=session, deal_id="deal-a")


def test_a_garbled_step_up_record_counts_as_none():
    assert not step_up.has_recent_step_up(session={"step_up_by_deal": {"d": "not a date"}}, deal_id="d")
