# Users and the credentials they sign in with. RightCar customers are
# passwordless (CLAUDE.md D8): a passkey is the primary credential, an
# authenticator app (TOTP) is the fallback. Only staff accounts that need
# Django admin get a password, through createsuperuser.
#
# Roles: v1 has exactly two kinds of person, customers and ops. Ops staff
# are is_staff accounts, with finer permissions through Django's own
# groups once the ops tools exist (build step 9), so there is no separate
# Role model to keep in sync (CLAUDE.md D16).
import uuid

from django.contrib.auth.models import AbstractBaseUser, BaseUserManager, PermissionsMixin
from django.db import models

from apps.core.encryption import EncryptedTextField
from apps.core.models import BaseModel


class UserManager(BaseUserManager["User"]):
    """Creates users by email. There is no username anywhere."""

    use_in_migrations = True

    def get_by_natural_key(self, username: str | None) -> "User":
        """Finds a user by email, whatever its capitalization. Emails are
        stored lowercase (below), so a lookup must lowercase too. Django
        uses this for the admin login and for createsuperuser's "already
        taken" check, which otherwise missed an existing account typed
        with a capital letter and crashed on the duplicate instead."""
        return self.get(email=(username or "").lower())

    def create_user(self, email: str, full_name: str = "", **extra_fields) -> "User":
        """A customer account. The password is deliberately unusable: the
        only ways in are a passkey or an authenticator app code."""
        if not email:
            raise ValueError("An email address is required.")
        user = self.model(email=self.normalize_email(email).lower(), full_name=full_name, **extra_fields)
        user.set_unusable_password()
        user.save(using=self._db)
        return user

    def create_superuser(self, email: str, password: str | None = None, **extra_fields) -> "User":
        """A staff account for Django admin, the only kind with a password."""
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        user = self.model(email=self.normalize_email(email).lower(), **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user


class User(AbstractBaseUser, PermissionsMixin):
    """A RightCar account. Uses the same UUID primary key and timestamps as
    apps.core.models.BaseModel (copied rather than inherited, since
    AbstractBaseUser brings its own model machinery)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    email = models.EmailField(unique=True)
    # A person's name is sensitive (CLAUDE.md section 8), so it is
    # encrypted in the database. The price: it can't be searched or sorted.
    full_name = EncryptedTextField(blank=True)
    is_staff = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)

    objects = UserManager()

    USERNAME_FIELD = "email"
    EMAIL_FIELD = "email"
    REQUIRED_FIELDS = []

    def get_full_name(self) -> str:
        return self.full_name

    def get_short_name(self) -> str:
        return self.full_name.split(" ")[0] if self.full_name else self.email

    def __str__(self) -> str:
        return self.email


class PasskeyCredential(BaseModel):
    """One passkey (WebAuthn credential) a user registered, for example
    Face ID on their phone. We store only the public key: the private key
    never leaves the person's device."""

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="passkeys")
    credential_id = models.BinaryField(unique=True)
    public_key = models.BinaryField()
    # The authenticator's signature counter. A counter that goes backwards
    # can mean a cloned credential, py_webauthn checks it on every login.
    sign_count = models.PositiveBigIntegerField(default=0)
    transports = models.JSONField(default=list, blank=True)
    # A label the person can recognize in their security settings.
    name = models.CharField(max_length=100, blank=True)
    last_used_at = models.DateTimeField(null=True, blank=True)

    def __str__(self) -> str:
        return f"Passkey {self.name or self.id} for {self.user_id}"


class TOTPDevice(BaseModel):
    """An authenticator app (Google Authenticator, 1Password, and so on).
    One per user. Unconfirmed until the person types back a first code,
    which proves the app was actually set up."""

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="totp_device")
    secret = EncryptedTextField()
    confirmed_at = models.DateTimeField(null=True, blank=True)
    # The last 30-second time step a code was accepted for. A code is only
    # accepted for a later step, so a code seen over someone's shoulder
    # can't be replayed within its window.
    last_used_step = models.BigIntegerField(null=True, blank=True)

    def __str__(self) -> str:
        return f"Authenticator app for {self.user_id}"
