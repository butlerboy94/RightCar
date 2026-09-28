# Auth endpoints under /api/auth/. Session cookies, not tokens: the
# browser only talks to one origin (the frontend, which proxies /api to
# Django, CLAUDE.md D15), so a same-site HttpOnly session cookie plus
# Django's CSRF protection is both the simplest and the safest option.
#
# Customers never have a password (D8, D16). They register with a name
# and email, then immediately add a passkey (or an authenticator app if
# their device can't make one). Signing in is a passkey, or email plus
# an authenticator code.
from django.contrib.auth import login, logout
from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import ensure_csrf_cookie
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.authentication import SessionAuthentication
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.demo import is_demo_mode

from .. import passkeys, step_up, totp
from ..models import PasskeyCredential, User
from . import serializers as s


class CSRFEnforcedMixin:
    """DRF only checks CSRF for requests that are already signed in. The
    sign-in and register endpoints are called while signed out, and
    without this a hostile page could sign a visitor into an account the
    attacker controls (login CSRF). So these endpoints always check it."""

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)  # type: ignore[misc]
        SessionAuthentication().enforce_csrf(request)


def _session_payload(request) -> dict:
    user = request.user if request.user.is_authenticated else None
    return {"user": s.UserSerializer(user).data if user else None, "is_demo_mode": is_demo_mode()}


def _totp_confirmed(user: User) -> bool:
    """True once the person finished authenticator setup."""
    return hasattr(user, "totp_device") and user.totp_device.confirmed_at is not None


@method_decorator(ensure_csrf_cookie, name="dispatch")
class CSRFView(APIView):
    """Sets the csrftoken cookie. The frontend calls this once on load,
    then echoes the cookie back in the X-CSRFToken header on every POST."""

    permission_classes = [AllowAny]

    @extend_schema(responses={204: None})
    def get(self, request):
        return Response(status=status.HTTP_204_NO_CONTENT)


class MeView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(responses=s.SessionSerializer)
    def get(self, request):
        return Response(_session_payload(request))


class RegisterView(CSRFEnforcedMixin, APIView):
    """Creates an account and signs it in. The frontend then goes straight
    to adding a passkey.

    If an account with this email exists but never finished setup (no
    passkey, no authenticator, not on any deal), registering again takes
    it over, so someone who closed the tab halfway isn't locked out of
    their own email address forever. An account that finished setup is
    never touched. TODO(verify) before launch: email ownership isn't
    checked yet (CLAUDE.md section 18), which is acceptable for the demo
    because deals are joined by signed invite link, not by email match."""

    permission_classes = [AllowAny]
    throttle_scope = "auth"

    @extend_schema(request=s.RegisterSerializer, responses=s.SessionSerializer)
    def post(self, request):
        data = s.RegisterSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        email = data.validated_data["email"].lower()
        full_name = data.validated_data["full_name"].strip()

        with transaction.atomic():
            existing = User.objects.select_for_update().filter(email=email).first()
            if existing is None:
                user = User.objects.create_user(email=email, full_name=full_name)
            elif (
                not existing.passkeys.exists()
                and not _totp_confirmed(existing)
                and not existing.deal_parties.exists()
                and not existing.is_staff
            ):
                existing.full_name = full_name
                existing.save(update_fields=["full_name", "updated_at"])
                user = existing
            else:
                return Response(
                    {"detail": "An account with that email already exists. Sign in instead.", "code": "email_taken"},
                    status=status.HTTP_400_BAD_REQUEST,
                )
        login(request, user)
        return Response(_session_payload(request), status=status.HTTP_201_CREATED)


class LogoutView(APIView):
    @extend_schema(request=None, responses={204: None})
    def post(self, request):
        logout(request)
        return Response(status=status.HTTP_204_NO_CONTENT)


# --- Passkeys ---


class PasskeyRegisterOptionsView(APIView):
    @extend_schema(request=None, responses=s.WebAuthnOptionsSerializer)
    def post(self, request):
        options = passkeys.registration_options(session=request.session, user=request.user)
        return Response({"options": options})


class PasskeyRegisterVerifyView(APIView):
    throttle_scope = "auth"

    @extend_schema(request=s.PasskeyRegisterSerializer, responses={201: s.PasskeySerializer})
    def post(self, request):
        data = s.PasskeyRegisterSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        passkey = passkeys.verify_registration(
            session=request.session,
            user=request.user,
            credential=data.validated_data["credential"],
            name=data.validated_data["name"],
        )
        return Response(s.PasskeySerializer(passkey).data, status=status.HTTP_201_CREATED)


class PasskeyLoginOptionsView(CSRFEnforcedMixin, APIView):
    permission_classes = [AllowAny]
    throttle_scope = "auth"

    @extend_schema(request=None, responses=s.WebAuthnOptionsSerializer)
    def post(self, request):
        options = passkeys.authentication_options(session=request.session, purpose="login")
        return Response({"options": options})


class PasskeyLoginVerifyView(CSRFEnforcedMixin, APIView):
    permission_classes = [AllowAny]
    throttle_scope = "auth"

    @extend_schema(request=s.PasskeyAssertionSerializer, responses=s.SessionSerializer)
    def post(self, request):
        data = s.PasskeyAssertionSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        passkey = passkeys.verify_authentication(
            session=request.session, credential=data.validated_data["credential"], purpose="login"
        )
        login(request, passkey.user)
        return Response(_session_payload(request))


class PasskeyListView(APIView):
    @extend_schema(responses=s.PasskeySerializer(many=True))
    def get(self, request):
        return Response(s.PasskeySerializer(request.user.passkeys.order_by("created_at"), many=True).data)


class PasskeyDetailView(APIView):
    @extend_schema(responses={204: None})
    def delete(self, request, passkey_id):
        """Removes a passkey, unless it's the last way to sign in."""
        passkey = get_object_or_404(PasskeyCredential, pk=passkey_id, user=request.user)
        if request.user.passkeys.count() == 1 and not _totp_confirmed(request.user):
            return Response(
                {
                    "detail": "This is your only way to sign in. Add another passkey or an authenticator app first.",
                    "code": "last_credential",
                },
                status=status.HTTP_409_CONFLICT,
            )
        passkey.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


# --- Authenticator app (TOTP) ---


class TOTPSetupView(APIView):
    @extend_schema(request=None, responses=s.TOTPSetupSerializer)
    def post(self, request):
        secret, uri = totp.setup(user=request.user)
        return Response({"secret": secret, "otpauth_uri": uri})


class TOTPConfirmView(APIView):
    throttle_scope = "auth"

    @extend_schema(request=s.TOTPCodeSerializer, responses=s.SessionSerializer)
    def post(self, request):
        data = s.TOTPCodeSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        totp.confirm(user=request.user, code=data.validated_data["code"])
        return Response(_session_payload(request))


class TOTPRemoveView(APIView):
    @extend_schema(responses={204: None})
    def delete(self, request):
        if not request.user.passkeys.exists() and _totp_confirmed(request.user):
            return Response(
                {
                    "detail": "Your authenticator app is your only way to sign in. Add a passkey first.",
                    "code": "last_credential",
                },
                status=status.HTTP_409_CONFLICT,
            )
        totp.remove(user=request.user)
        return Response(status=status.HTTP_204_NO_CONTENT)


class TOTPLoginView(CSRFEnforcedMixin, APIView):
    """Email plus a current authenticator code. A wrong email and a wrong
    code give the same answer, so this can't be used to find out who has
    an account."""

    permission_classes = [AllowAny]
    throttle_scope = "auth"

    @extend_schema(request=s.TOTPLoginSerializer, responses=s.SessionSerializer)
    def post(self, request):
        data = s.TOTPLoginSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        user = User.objects.filter(email=data.validated_data["email"].lower(), is_active=True).first()
        if user is None:
            raise totp.TOTPError("That code isn't right. Check your authenticator app and try again.")
        totp.verify(user=user, code=data.validated_data["code"])
        login(request, user)
        return Response(_session_payload(request))


# --- Step-up for money actions (CLAUDE.md section 8) ---


def _get_own_deal(request, deal_id):
    """Step-up is only ever for a deal the caller is a party to. Anyone
    else gets a 404, the same as if the deal didn't exist."""
    from apps.deals.models import Deal

    return get_object_or_404(Deal, pk=deal_id, parties__user=request.user)


class StepUpOptionsView(APIView):
    @extend_schema(request=s.StepUpOptionsRequestSerializer, responses=s.StepUpOptionsSerializer)
    def post(self, request):
        data = s.StepUpOptionsRequestSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        deal = _get_own_deal(request, data.validated_data["deal_id"])

        methods = []
        passkey_options = None
        if request.user.passkeys.exists():
            methods.append("passkey")
            passkey_options = passkeys.authentication_options(
                session=request.session, purpose=f"step_up:{deal.id}", user=request.user
            )
        if _totp_confirmed(request.user):
            methods.append("authenticator")
        return Response({"methods": methods, "passkey_options": passkey_options})


class StepUpVerifyView(APIView):
    throttle_scope = "auth"

    @extend_schema(request=s.StepUpVerifySerializer, responses=s.StepUpResultSerializer)
    def post(self, request):
        data = s.StepUpVerifySerializer(data=request.data)
        data.is_valid(raise_exception=True)
        deal = _get_own_deal(request, data.validated_data["deal_id"])

        if data.validated_data.get("credential"):
            passkey = passkeys.verify_authentication(
                session=request.session,
                credential=data.validated_data["credential"],
                purpose=f"step_up:{deal.id}",
            )
            # A valid passkey, but someone else's (say, a second account
            # on the same phone), proves nothing about this person.
            if passkey.user_id != request.user.pk:
                raise passkeys.PasskeyError("That passkey belongs to a different account.")
        else:
            totp.verify(user=request.user, code=data.validated_data["code"])

        step_up.record_step_up(session=request.session, deal_id=deal.id)
        return Response({"valid_until": timezone.now() + step_up.STEP_UP_VALID_FOR})
