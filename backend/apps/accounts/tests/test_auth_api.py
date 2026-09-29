# The /api/auth/ endpoints: registering, passkeys, authenticator codes,
# signing in and out, and CSRF on the signed-out endpoints. The actual
# WebAuthn cryptography is py_webauthn's job and has its own tests, so
# here its two verify functions are patched: what's tested is our side,
# the challenge bookkeeping, who gets signed in, and what gets stored.
from types import SimpleNamespace
from unittest.mock import patch

import pyotp
import pytest
from rest_framework.test import APIClient
from webauthn.helpers import bytes_to_base64url
from webauthn.helpers.exceptions import InvalidAuthenticationResponse

from apps.accounts import passkeys
from apps.accounts.models import PasskeyCredential, TOTPDevice, User
from apps.deals.tests.factories import UserFactory

pytestmark = pytest.mark.django_db

CRED_ID = b"test-credential-id"


def _registered(credential_id=CRED_ID, sign_count=0):
    return SimpleNamespace(credential_id=credential_id, credential_public_key=b"public-key", sign_count=sign_count)


def _assertion(credential_id=CRED_ID):
    """The shape @simplewebauthn/browser sends back from a sign-in."""
    encoded = bytes_to_base64url(credential_id)
    return {"id": encoded, "rawId": encoded, "type": "public-key", "response": {}}


def _add_passkey(user, credential_id=CRED_ID):
    return PasskeyCredential.objects.create(user=user, credential_id=credential_id, public_key=b"public-key")


def _add_authenticator(user) -> str:
    secret = pyotp.random_base32()
    TOTPDevice.objects.create(user=user, secret=secret, confirmed_at="2026-01-01T00:00:00Z")
    return secret


def _me(client):
    return client.get("/api/auth/me/").json()


# --- Register ---


def test_register_creates_a_passwordless_account_and_signs_it_in():
    client = APIClient()
    response = client.post("/api/auth/register/", {"email": "Pat@Example.com", "full_name": "Pat Doe"}, format="json")
    assert response.status_code == 201
    user = User.objects.get()
    assert user.email == "pat@example.com"
    assert user.full_name == "Pat Doe"
    assert not user.has_usable_password()
    me = _me(client)
    assert me["user"]["email"] == "pat@example.com"
    assert me["user"]["has_passkey"] is False
    assert me["is_demo_mode"] is True


def test_register_refuses_an_email_that_finished_setup():
    user = UserFactory(email="taken@example.com")
    _add_passkey(user)
    response = APIClient().post(
        "/api/auth/register/", {"email": "taken@example.com", "full_name": "Someone Else"}, format="json"
    )
    assert response.status_code == 400
    assert response.json()["code"] == "email_taken"


def test_register_again_takes_over_an_abandoned_account():
    """Closed the tab before adding a passkey: registering again works,
    instead of locking the person out of their own email."""
    UserFactory(email="halfway@example.com", full_name="Old Name")
    response = APIClient().post(
        "/api/auth/register/", {"email": "halfway@example.com", "full_name": "New Name"}, format="json"
    )
    assert response.status_code == 201
    assert User.objects.get(email="halfway@example.com").full_name == "New Name"


def test_register_does_not_take_over_an_account_on_a_deal():
    from apps.deals.tests.builders import start_deal

    deal = start_deal()
    response = APIClient().post(
        "/api/auth/register/", {"email": deal.created_by.email, "full_name": "Impostor"}, format="json"
    )
    assert response.status_code == 400


def test_signed_out_endpoints_enforce_csrf():
    """Login CSRF: without a token, a hostile page can't sign a visitor
    into someone else's account."""
    client = APIClient(enforce_csrf_checks=True)
    response = client.post("/api/auth/register/", {"email": "a@example.com", "full_name": "A"}, format="json")
    assert response.status_code == 403

    client.get("/api/auth/csrf/")
    token = client.cookies["csrftoken"].value
    response = client.post(
        "/api/auth/register/",
        {"email": "a@example.com", "full_name": "A"},
        format="json",
        HTTP_X_CSRFTOKEN=token,
    )
    assert response.status_code == 201


def test_me_when_signed_out():
    assert _me(APIClient()) == {"user": None, "is_demo_mode": True}


def test_logout():
    client = APIClient()
    client.force_login(UserFactory())
    assert client.post("/api/auth/logout/").status_code == 204
    assert _me(client)["user"] is None


# --- Passkeys ---


def test_passkey_registration_stores_the_public_key():
    user = UserFactory()
    client = APIClient()
    client.force_login(user)

    options = client.post("/api/auth/passkeys/register/options/").json()["options"]
    assert options["rp"]["id"] == "localhost"
    assert options["authenticatorSelection"]["residentKey"] == "required"

    with patch.object(passkeys, "verify_registration_response", return_value=_registered()) as verify:
        response = client.post(
            "/api/auth/passkeys/register/verify/",
            {"credential": {"id": "x", "response": {"transports": ["internal", "hybrid"]}}, "name": "My phone"},
            format="json",
        )
    assert response.status_code == 201
    passkey = PasskeyCredential.objects.get(user=user)
    assert bytes(passkey.credential_id) == CRED_ID
    assert passkey.transports == ["internal", "hybrid"]
    assert passkey.name == "My phone"
    # The challenge verified against is the one the options call issued.
    assert bytes_to_base64url(verify.call_args.kwargs["expected_challenge"]) == options["challenge"]
    assert verify.call_args.kwargs["expected_origin"] == ["http://localhost:3000"]


def test_passkey_registration_challenge_is_single_use():
    client = APIClient()
    client.force_login(UserFactory())
    client.post("/api/auth/passkeys/register/options/")
    with patch.object(passkeys, "verify_registration_response", return_value=_registered()):
        assert client.post("/api/auth/passkeys/register/verify/", {"credential": {}}, format="json").status_code == 201
        second = client.post("/api/auth/passkeys/register/verify/", {"credential": {}}, format="json")
    assert second.status_code == 400
    assert second.json()["code"] == "passkey_failed"


def test_passkey_login_signs_in_the_passkeys_owner():
    user = UserFactory()
    _add_passkey(user)
    client = APIClient()
    client.post("/api/auth/passkeys/login/options/")
    verified = SimpleNamespace(new_sign_count=5)
    with patch.object(passkeys, "verify_authentication_response", return_value=verified):
        response = client.post("/api/auth/passkeys/login/verify/", {"credential": _assertion()}, format="json")
    assert response.status_code == 200
    assert response.json()["user"]["email"] == user.email
    passkey = PasskeyCredential.objects.get()
    assert passkey.sign_count == 5
    assert passkey.last_used_at is not None


def test_passkey_login_rejects_an_unknown_passkey():
    client = APIClient()
    client.post("/api/auth/passkeys/login/options/")
    response = client.post("/api/auth/passkeys/login/verify/", {"credential": _assertion(b"nope")}, format="json")
    assert response.status_code == 400
    assert _me(client)["user"] is None


def test_passkey_login_rejects_a_bad_signature():
    _add_passkey(UserFactory())
    client = APIClient()
    client.post("/api/auth/passkeys/login/options/")
    with patch.object(passkeys, "verify_authentication_response", side_effect=InvalidAuthenticationResponse("bad")):
        response = client.post("/api/auth/passkeys/login/verify/", {"credential": _assertion()}, format="json")
    assert response.status_code == 400
    assert _me(client)["user"] is None


def test_passkey_login_needs_a_login_challenge_not_a_step_up_one():
    """A challenge issued for a step-up can't be spent on a login."""
    user = UserFactory()
    _add_passkey(user)
    client = APIClient()
    session = client.session
    passkeys.authentication_options(session=session, purpose="step_up:abc")
    session.save()
    with patch.object(passkeys, "verify_authentication_response", return_value=SimpleNamespace(new_sign_count=1)):
        response = client.post("/api/auth/passkeys/login/verify/", {"credential": _assertion()}, format="json")
    assert response.status_code == 400


def test_cannot_remove_the_last_way_to_sign_in():
    user = UserFactory()
    passkey = _add_passkey(user)
    client = APIClient()
    client.force_login(user)
    assert client.delete(f"/api/auth/passkeys/{passkey.id}/").status_code == 409

    _add_authenticator(user)
    assert client.delete(f"/api/auth/passkeys/{passkey.id}/").status_code == 204


def test_cannot_remove_someone_elses_passkey():
    passkey = _add_passkey(UserFactory())
    client = APIClient()
    client.force_login(UserFactory())
    assert client.delete(f"/api/auth/passkeys/{passkey.id}/").status_code == 404


# --- Authenticator app ---


def test_authenticator_setup_confirm_and_login():
    user = UserFactory()
    client = APIClient()
    client.force_login(user)

    setup = client.post("/api/auth/totp/setup/").json()
    assert setup["otpauth_uri"].startswith("otpauth://totp/RightCar:")
    # Not usable for sign-in until confirmed.
    assert _me(client)["user"]["has_authenticator"] is False

    code = pyotp.TOTP(setup["secret"]).now()
    assert client.post("/api/auth/totp/confirm/", {"code": code}, format="json").status_code == 200
    assert _me(client)["user"]["has_authenticator"] is True

    # A fresh device signs in with email plus a later code. The code used
    # for confirming can't be replayed, so move to the next time step.
    totp = pyotp.TOTP(setup["secret"])
    device = TOTPDevice.objects.get(user=user)
    next_code = totp.generate_otp(device.last_used_step + 1)
    other = APIClient()
    response = other.post("/api/auth/totp/login/", {"email": user.email, "code": next_code}, format="json")
    assert response.status_code == 200
    assert response.json()["user"]["email"] == user.email


def test_repeated_authenticator_setup_keeps_the_same_secret():
    # Regression (found in the 2026-09-29 phone test): React runs the setup
    # screen's effect twice in development, so setup was called twice. Each
    # call made a new secret, the QR code shown didn't match the one saved,
    # and no code from the app ever worked.
    user = UserFactory()
    client = APIClient()
    client.force_login(user)
    first = client.post("/api/auth/totp/setup/").json()
    second = client.post("/api/auth/totp/setup/").json()
    assert first["secret"] == second["secret"]
    code = pyotp.TOTP(first["secret"]).now()
    assert client.post("/api/auth/totp/confirm/", {"code": code}, format="json").status_code == 200


def test_authenticator_code_cannot_be_replayed():
    user = UserFactory()
    secret = _add_authenticator(user)
    code = pyotp.TOTP(secret).now()
    first = APIClient().post("/api/auth/totp/login/", {"email": user.email, "code": code}, format="json")
    second = APIClient().post("/api/auth/totp/login/", {"email": user.email, "code": code}, format="json")
    assert first.status_code == 200
    assert second.status_code == 400
    assert "already used" in second.json()["detail"]


def test_wrong_code_and_unknown_email_look_the_same():
    user = UserFactory()
    _add_authenticator(user)
    wrong_code = APIClient().post("/api/auth/totp/login/", {"email": user.email, "code": "000000"}, format="json")
    no_account = APIClient().post(
        "/api/auth/totp/login/", {"email": "nobody@example.com", "code": "000000"}, format="json"
    )
    assert wrong_code.status_code == no_account.status_code == 400
    assert wrong_code.json() == no_account.json()


def test_cannot_replace_a_confirmed_authenticator_without_removing_it():
    user = UserFactory()
    _add_authenticator(user)
    _add_passkey(user)
    client = APIClient()
    client.force_login(user)
    assert client.post("/api/auth/totp/setup/").status_code == 400
    assert client.delete("/api/auth/totp/").status_code == 204
    assert client.post("/api/auth/totp/setup/").status_code == 200


def test_authenticator_secret_is_encrypted_at_rest():
    from django.db import connection

    user = UserFactory()
    secret = _add_authenticator(user)
    with connection.cursor() as cursor:
        cursor.execute("SELECT secret FROM accounts_totpdevice WHERE user_id = %s", [user.id])
        assert secret not in cursor.fetchone()[0]
