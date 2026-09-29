# Authenticator app codes (TOTP), the fallback for anyone whose device
# can't make a passkey (CLAUDE.md D8). Uses pyotp: the app and the server
# share a secret, and each derives the same 6-digit code from it for
# every 30-second window.
#
# Setup is two steps. setup() creates a secret and shows it as a QR code,
# then confirm() accepts the first code the app produces, which proves
# the person actually scanned it. Until then the device can't be used to
# sign in.
import hmac

import pyotp
from django.db import transaction
from django.utils import timezone

from .models import TOTPDevice, User

ISSUER = "RightCar"
# Accept the code for the current window and one either side, to allow
# for a phone clock that is a little off.
VALID_WINDOW = 1


class TOTPError(Exception):
    """The code was wrong, reused, or there's no confirmed app to check it
    against. The message is safe to show the person."""


def setup(*, user: User) -> tuple[str, str]:
    """Starts (or restarts) authenticator setup. Returns the secret, for
    manual entry, and the otpauth:// URI the frontend turns into a QR
    code. Refuses to replace an app that is already confirmed, the
    person has to remove it first, so a stolen session can't silently
    swap in the attacker's app.

    While setup is still unconfirmed, calling this again returns the same
    pending secret instead of making a new one. The setup screen can fire
    twice (React runs effects twice in development, and people double tap
    or reload), and a fresh secret each time would leave the phone holding
    a QR code for a secret the server already threw away."""
    with transaction.atomic():
        # Locking the user row serializes two setup calls that arrive at
        # the same moment, so both see the same pending device.
        User.objects.select_for_update().get(pk=user.pk)
        device = TOTPDevice.objects.filter(user=user).first()
        if device and device.confirmed_at:
            raise TOTPError("An authenticator app is already set up. Remove it first to set up a new one.")
        if device is None:
            device = TOTPDevice.objects.create(user=user, secret=pyotp.random_base32())
    uri = pyotp.TOTP(device.secret).provisioning_uri(name=user.email, issuer_name=ISSUER)
    return device.secret, uri


def confirm(*, user: User, code: str) -> TOTPDevice:
    """Confirms setup with the first code from the app."""
    device = TOTPDevice.objects.filter(user=user, confirmed_at__isnull=True).first()
    if device is None:
        raise TOTPError("Start authenticator setup first.")
    _check(device, code)
    device.confirmed_at = timezone.now()
    device.save(update_fields=["confirmed_at", "updated_at"])
    return device


def verify(*, user: User, code: str) -> TOTPDevice:
    """Checks a code from a confirmed app, for login or step-up."""
    device = TOTPDevice.objects.filter(user=user, confirmed_at__isnull=False).first()
    if device is None:
        raise TOTPError("That code isn't right. Check your authenticator app and try again.")
    _check(device, code)
    return device


def remove(*, user: User) -> None:
    TOTPDevice.objects.filter(user=user).delete()


def _check(device: TOTPDevice, code: str) -> None:
    """Finds which time step the code belongs to, and only accepts it if
    that step is later than the last one used. Row-locked so two requests
    racing with the same code can't both win."""
    code = "".join(ch for ch in code if ch.isdigit())
    totp = pyotp.TOTP(device.secret)
    now = timezone.now()
    current_step = totp.timecode(now)
    with transaction.atomic():
        locked = TOTPDevice.objects.select_for_update().get(pk=device.pk)
        for offset in range(-VALID_WINDOW, VALID_WINDOW + 1):
            step = current_step + offset
            if len(code) == totp.digits and hmac.compare_digest(totp.generate_otp(step), code):
                if locked.last_used_step is not None and step <= locked.last_used_step:
                    raise TOTPError("That code was already used. Wait for the next one.")
                locked.last_used_step = step
                locked.save(update_fields=["last_used_step", "updated_at"])
                device.last_used_step = step
                return
    raise TOTPError("That code isn't right. Check your authenticator app and try again.")
