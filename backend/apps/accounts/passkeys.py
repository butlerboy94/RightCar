# Passkey (WebAuthn) registration and authentication, using py_webauthn
# (CLAUDE.md section 4, D8). A passkey is Face ID, a fingerprint, or a
# device PIN standing in for a password: the phone keeps a private key,
# we keep the matching public key, and each login is the phone signing a
# fresh random challenge we issued.
#
# Every ceremony is two requests. "Options" issues a one-time challenge
# and remembers it in the session. "Verify" checks the browser's signed
# response against that exact challenge, our relying party ID
# (WEBAUTHN_RP_ID, the bare domain) and the frontend origin
# (FRONTEND_ORIGIN), then forgets the challenge so it can't be reused.
import json
from typing import Any

from django.conf import settings
from django.utils import timezone
from webauthn import (
    generate_authentication_options,
    generate_registration_options,
    options_to_json,
    verify_authentication_response,
    verify_registration_response,
)
from webauthn.helpers import base64url_to_bytes, bytes_to_base64url

# WebAuthnException is the base of every py_webauthn error (a bad
# signature, malformed JSON, an unsupported algorithm), all of which mean
# the same thing to the person: that passkey didn't work.
from webauthn.helpers.exceptions import WebAuthnException
from webauthn.helpers.structs import (
    AuthenticatorSelectionCriteria,
    AuthenticatorTransport,
    PublicKeyCredentialDescriptor,
    ResidentKeyRequirement,
    UserVerificationRequirement,
)

from .models import PasskeyCredential, User

# Session keys. The authentication challenge also records what it is
# for ("login", or "step_up:<deal id>"), so a challenge issued for a
# login can't be spent as a step-up for a money action, or the reverse.
_REGISTRATION_CHALLENGE = "webauthn_registration_challenge"
_AUTHENTICATION_CHALLENGE = "webauthn_authentication_challenge"
_AUTHENTICATION_PURPOSE = "webauthn_authentication_purpose"


class PasskeyError(Exception):
    """The passkey response didn't verify, or there was no challenge to
    verify it against. The message is safe to show the person."""


def _expected_origins() -> list[str]:
    return [settings.FRONTEND_ORIGIN]


def _transports(values: list[str]) -> list[AuthenticatorTransport]:
    """Converts stored transport hints back to py_webauthn's enum,
    dropping any value a newer browser sent that this version of the
    library doesn't know."""
    known = {t.value for t in AuthenticatorTransport}
    return [AuthenticatorTransport(v) for v in values if v in known]


# --- Registration: adding a passkey to an account ---


def registration_options(*, session, user: User) -> dict[str, Any]:
    """Options for the browser's navigator.credentials.create(). Requires
    a discoverable credential (resident key) so the person can later sign
    in without typing their email, and excludes passkeys this account
    already has so the same device isn't registered twice."""
    options = generate_registration_options(
        rp_id=settings.WEBAUTHN_RP_ID,
        rp_name=settings.WEBAUTHN_RP_NAME,
        user_id=user.id.bytes,
        user_name=user.email,
        user_display_name=user.full_name or user.email,
        exclude_credentials=[
            PublicKeyCredentialDescriptor(id=bytes(p.credential_id), transports=_transports(p.transports))
            for p in user.passkeys.all()
        ],
        authenticator_selection=AuthenticatorSelectionCriteria(
            resident_key=ResidentKeyRequirement.REQUIRED,
            user_verification=UserVerificationRequirement.REQUIRED,
        ),
    )
    session[_REGISTRATION_CHALLENGE] = bytes_to_base64url(options.challenge)
    return json.loads(options_to_json(options))


def verify_registration(*, session, user: User, credential: dict, name: str = "") -> PasskeyCredential:
    """Checks the browser's response to registration_options() and stores
    the new passkey's public key."""
    challenge = session.pop(_REGISTRATION_CHALLENGE, None)
    if not challenge:
        raise PasskeyError("That passkey request expired. Please try again.")
    try:
        verified = verify_registration_response(
            credential=credential,
            expected_challenge=base64url_to_bytes(challenge),
            expected_rp_id=settings.WEBAUTHN_RP_ID,
            expected_origin=_expected_origins(),
            require_user_verification=True,
        )
    except WebAuthnException as exc:
        raise PasskeyError("We couldn't verify that passkey. Please try again.") from exc

    transports = credential.get("response", {}).get("transports") or []
    return PasskeyCredential.objects.create(
        user=user,
        credential_id=verified.credential_id,
        public_key=verified.credential_public_key,
        sign_count=verified.sign_count,
        transports=[t for t in transports if isinstance(t, str)],
        name=name[:100],
    )


# --- Authentication: signing in, and step-up for money actions ---


def authentication_options(*, session, purpose: str, user: User | None = None) -> dict[str, Any]:
    """Options for navigator.credentials.get(). With no user (login), any
    discoverable passkey for this site may answer. With a user (step-up),
    only that user's own passkeys are allowed."""
    allow = []
    if user is not None:
        allow = [
            PublicKeyCredentialDescriptor(id=bytes(p.credential_id), transports=_transports(p.transports))
            for p in user.passkeys.all()
        ]
    options = generate_authentication_options(
        rp_id=settings.WEBAUTHN_RP_ID,
        allow_credentials=allow,
        user_verification=UserVerificationRequirement.REQUIRED,
    )
    session[_AUTHENTICATION_CHALLENGE] = bytes_to_base64url(options.challenge)
    session[_AUTHENTICATION_PURPOSE] = purpose
    return json.loads(options_to_json(options))


def verify_authentication(*, session, credential: dict, purpose: str) -> PasskeyCredential:
    """Checks the browser's response to authentication_options() and
    returns the passkey that signed it (its user is who just proved
    themselves). Updates the signature counter, which py_webauthn has
    already checked went forward."""
    challenge = session.pop(_AUTHENTICATION_CHALLENGE, None)
    issued_for = session.pop(_AUTHENTICATION_PURPOSE, None)
    if not challenge or issued_for != purpose:
        raise PasskeyError("That passkey request expired. Please try again.")

    raw_id = credential.get("rawId") or credential.get("id") or ""
    try:
        credential_id = base64url_to_bytes(raw_id)
    except Exception as exc:  # malformed base64url from the client
        raise PasskeyError("We couldn't read that passkey response.") from exc
    passkey = PasskeyCredential.objects.select_related("user").filter(credential_id=credential_id).first()
    if passkey is None or not passkey.user.is_active:
        raise PasskeyError("We don't recognize that passkey.")

    try:
        verified = verify_authentication_response(
            credential=credential,
            expected_challenge=base64url_to_bytes(challenge),
            expected_rp_id=settings.WEBAUTHN_RP_ID,
            expected_origin=_expected_origins(),
            credential_public_key=bytes(passkey.public_key),
            credential_current_sign_count=passkey.sign_count,
            require_user_verification=True,
        )
    except WebAuthnException as exc:
        raise PasskeyError("We couldn't verify that passkey. Please try again.") from exc

    passkey.sign_count = verified.new_sign_count
    passkey.last_used_at = timezone.now()
    passkey.save(update_fields=["sign_count", "last_used_at", "updated_at"])
    return passkey
