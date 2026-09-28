# Request and response shapes for the auth endpoints. These also drive
# the OpenAPI schema, which `make types` turns into the frontend's
# TypeScript types (CLAUDE.md section 5.8), so every endpoint declares
# its shapes here, even the tiny ones.
from rest_framework import serializers

from ..models import PasskeyCredential, User


class UserSerializer(serializers.ModelSerializer):
    """The signed-in person, as the frontend sees them. has_passkey and
    has_authenticator tell it whether sign-in setup is finished: an
    account with neither has no way back in once the session ends."""

    has_passkey = serializers.SerializerMethodField()
    has_authenticator = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = ["id", "email", "full_name", "is_staff", "has_passkey", "has_authenticator"]
        read_only_fields = fields

    def get_has_passkey(self, user: User) -> bool:
        return user.passkeys.exists()

    def get_has_authenticator(self, user: User) -> bool:
        return hasattr(user, "totp_device") and user.totp_device.confirmed_at is not None


class SessionSerializer(serializers.Serializer):
    """GET /api/auth/me/. user is null when nobody is signed in, so the
    frontend can ask "who am I" without handling a 401."""

    user = UserSerializer(allow_null=True)
    # True while any identity, title, or escrow adapter is a mock, so the
    # frontend can show its demo banner (CLAUDE.md section 17 rule 14).
    is_demo_mode = serializers.BooleanField()


class RegisterSerializer(serializers.Serializer):
    email = serializers.EmailField()
    full_name = serializers.CharField(max_length=200)


class WebAuthnOptionsSerializer(serializers.Serializer):
    """Options for navigator.credentials.create() or .get(), passed
    straight to @simplewebauthn/browser. Their shape is defined by the
    WebAuthn spec, not by us, so it's typed as an open object."""

    options = serializers.JSONField()


class PasskeyRegisterSerializer(serializers.Serializer):
    credential = serializers.JSONField()
    name = serializers.CharField(max_length=100, required=False, allow_blank=True, default="")


class PasskeyAssertionSerializer(serializers.Serializer):
    credential = serializers.JSONField()


class PasskeySerializer(serializers.ModelSerializer):
    class Meta:
        model = PasskeyCredential
        fields = ["id", "name", "created_at", "last_used_at"]
        read_only_fields = fields


class TOTPSetupSerializer(serializers.Serializer):
    secret = serializers.CharField()
    otpauth_uri = serializers.CharField()


class TOTPCodeSerializer(serializers.Serializer):
    code = serializers.CharField(max_length=12)


class TOTPLoginSerializer(serializers.Serializer):
    email = serializers.EmailField()
    code = serializers.CharField(max_length=12)


class StepUpOptionsRequestSerializer(serializers.Serializer):
    deal_id = serializers.UUIDField()


class StepUpOptionsSerializer(serializers.Serializer):
    """Which step-up methods this person can use, plus passkey options
    when they have one."""

    methods = serializers.ListField(child=serializers.ChoiceField(choices=["passkey", "authenticator"]))
    passkey_options = serializers.JSONField(allow_null=True)


class StepUpVerifySerializer(serializers.Serializer):
    """Exactly one of credential (a passkey assertion) or code (from an
    authenticator app)."""

    deal_id = serializers.UUIDField()
    credential = serializers.JSONField(required=False)
    code = serializers.CharField(max_length=12, required=False)

    def validate(self, attrs):
        if bool(attrs.get("credential")) == bool(attrs.get("code")):
            raise serializers.ValidationError("Send either a passkey response or a code.")
        return attrs


class StepUpResultSerializer(serializers.Serializer):
    valid_until = serializers.DateTimeField()
