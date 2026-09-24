# Application-level encryption for the sensitive data we do keep
# (CLAUDE.md section 8): names, addresses, phone numbers, dates of birth,
# and every stored document's bytes. Encrypting in the application,
# rather than relying only on the storage provider's at-rest encryption,
# means a leaked database dump or a misconfigured (public) bucket still
# only exposes ciphertext.
#
# Uses Fernet (AES-128-CBC plus HMAC-SHA256, from the `cryptography`
# package), which is authenticated: tampered ciphertext fails to decrypt
# instead of silently producing garbage.
#
# FIELD_ENCRYPTION_KEY can be any high-entropy secret string. The actual
# Fernet key is derived from it with HKDF, so the env var doesn't need to
# be in Fernet's exact base64 format. Generate one with:
#   python -c "import secrets; print(secrets.token_urlsafe(32))"
#
# Fernet output is non-deterministic (a random IV every time), so an
# encrypted field can never be filtered or looked up by value in a query.
# That is the price of real encryption, and is fine for everything we
# encrypt today (we never search deals by a person's name).
import base64
import json
from functools import lru_cache
from typing import Any

from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.db import models

__all__ = [
    "DecryptionError",
    "EncryptedJSONField",
    "EncryptedTextField",
    "decrypt_bytes",
    "decrypt_str",
    "encrypt_bytes",
    "encrypt_str",
]

# Changing this value makes every existing ciphertext undecryptable. It
# exists so a future key-rotation scheme can derive a different key from
# the same secret, never edit it casually.
_HKDF_INFO = b"rightcar-field-encryption-v1"


class DecryptionError(Exception):
    """Ciphertext was tampered with, truncated, or encrypted under a
    different FIELD_ENCRYPTION_KEY."""


@lru_cache(maxsize=4)
def _fernet_for(secret: str) -> Fernet:
    """Derives a Fernet key from the configured secret. Cached per secret
    value (not globally) so a test overriding FIELD_ENCRYPTION_KEY gets a
    matching key instead of a stale one."""
    derived = HKDF(algorithm=hashes.SHA256(), length=32, salt=None, info=_HKDF_INFO).derive(
        secret.encode()
    )
    return Fernet(base64.urlsafe_b64encode(derived))


def _fernet() -> Fernet:
    secret = settings.FIELD_ENCRYPTION_KEY
    if not secret:
        raise ImproperlyConfigured(
            "FIELD_ENCRYPTION_KEY is empty. Sensitive fields and documents cannot be stored "
            "without it, see apps/core/encryption.py for how to generate one."
        )
    return _fernet_for(secret)


def encrypt_bytes(data: bytes) -> bytes:
    return _fernet().encrypt(data)


def decrypt_bytes(token: bytes) -> bytes:
    try:
        return _fernet().decrypt(token)
    except InvalidToken as exc:
        raise DecryptionError("Could not decrypt: wrong key or tampered data.") from exc


def encrypt_str(value: str) -> str:
    return encrypt_bytes(value.encode()).decode()


def decrypt_str(token: str) -> str:
    return decrypt_bytes(token.encode()).decode()


class EncryptedTextField(models.TextField):
    """A TextField whose value is encrypted in the database and plain in
    Python. Empty strings are stored as-is (nothing sensitive to hide,
    and it keeps blank=True fields simple). Cannot be used in filters,
    see the module docstring."""

    def from_db_value(self, value, expression, connection):
        if value is None or value == "":
            return value
        return decrypt_str(value)

    def get_prep_value(self, value):
        value = super().get_prep_value(value)
        if value is None or value == "":
            return value
        return encrypt_str(value)


class EncryptedJSONField(models.TextField):
    """A JSON-serializable dict/list stored as encrypted text. Used for
    data snapshots that contain names (for example a document's rendered
    field values). Stored as TEXT, not jsonb, since ciphertext isn't
    JSON, so it can't be queried by key either."""

    # Tells django-stubs (mypy) the Python-side type. Without these it
    # infers str from TextField, which is only true in the database.
    _pyi_private_set_type: Any
    _pyi_private_get_type: Any

    def from_db_value(self, value, expression, connection) -> Any:
        if value is None or value == "":
            return None
        return json.loads(decrypt_str(value))

    def to_python(self, value) -> Any:
        # Admin forms and deserialization may hand us a JSON string.
        if isinstance(value, str):
            return json.loads(value) if value else None
        return value

    def get_prep_value(self, value):
        if value is None:
            return None
        return encrypt_str(json.dumps(value, sort_keys=True))

    def value_to_string(self, obj) -> str:
        return json.dumps(self.value_from_object(obj))
